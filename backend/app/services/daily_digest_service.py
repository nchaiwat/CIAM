import asyncio
import html as html_lib
import json
import logging
import re
import smtplib
import time
from datetime import datetime, timezone, timedelta
from email.header import Header
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import parseaddr, formataddr
from typing import Dict, Any, List, Optional, Tuple

from sqlalchemy.orm import Session
from sqlalchemy import desc, text, func, or_
from sqlalchemy.orm.attributes import flag_modified

from app.core.config import settings
from app.models.setting import SystemSetting
from app.models.application import ConnectedApplication
from app.models.identity import MasterIdentity
from app.models.mapping import AppAccountMapping
from app.models.user import AdminUser
from app.models.audit import IamAuditLog
from app.services.reconciliation import find_account_discrepancies
from app.connectors.ad_proxy import probe_ad_gateway_cluster
from app.schemas.application import CURRENT_SPOKE_FRAMEWORK_VERSION

logger = logging.getLogger("ciam.daily_digest")

BANGKOK_TZ = timezone(timedelta(hours=7))

EMAIL_REGEX = re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+")

DIRECT_INFRA_CODES = {"ad", "m365", "pfsense_ho", "pfsense_fac", "sap_b1", "wa_rdt2"}
DIRECT_INFRA_CONNECTORS = {"AD_PROXY", "SAP_B1", "M365", "PFSENSE", "RDP"}


def _normalize_framework_version(raw: Optional[str]) -> str:
    """Strip whitespace and leading 'v' from a Spoke framework version string."""
    if not raw:
        return ""
    return str(raw).strip().lstrip("vV").strip()


def _is_framework_version_latest(reported: str, latest: str) -> bool:
    """Compare normalized reported version against latest framework version."""
    if not reported or not latest:
        return False
    return (
        reported == latest
        or re.sub(r"\.0$", "", reported) == re.sub(r"\.0$", "", latest)
    )

ADMIN_NOTIFICATION_ROLES = {"SUPER_ADMIN", "ADMIN", "IT_HELPDESK", "AUDITOR"}
NON_ROUTABLE_EMAIL_SUFFIXES = (
    ".local",
    ".localhost",
    ".internal",
    ".invalid",
    ".test",
    ".example",
    ".localdomain",
    ".lan",
    ".home",
    ".corp",
)
NON_ROUTABLE_EMAIL_DOMAINS = {
    "localhost",
    "ciam.local",
    "wa.local",
    "localdomain",
    "example.com",
    "example.org",
    "example.net",
}


def sanitize_email_address(raw: Optional[str]) -> Optional[str]:
    """
    Extract a valid, pure ASCII email address, discarding leading/trailing
    stray non-ASCII keystrokes (such as Thai vowels/karant like \u0e4c, zero-width spaces, punctuation).
    """
    if not raw:
        return None
    match = EMAIL_REGEX.search(str(raw))
    if match:
        clean = match.group(0).rstrip(".")
        try:
            clean.encode("ascii")
            return clean.lower()
        except UnicodeEncodeError:
            return None
    return None


def is_deliverable_email_domain(raw: Optional[str]) -> bool:
    """
    Return True only if raw contains a valid ASCII email address whose domain
    is publicly/corporately routable (blocks non-existent/local domains like .local / ciam.local).
    """
    clean = sanitize_email_address(raw)
    if not clean or "@" not in clean:
        return False
    domain = clean.rsplit("@", 1)[-1].lower().strip(".")
    if not domain or "." not in domain or ".." in domain:
        return False
    if len(domain.rsplit(".", 1)[-1]) < 2:
        return False
    if domain in NON_ROUTABLE_EMAIL_DOMAINS:
        return False
    if any(domain.endswith(sfx) for sfx in NON_ROUTABLE_EMAIL_SUFFIXES):
        return False
    return True


def _clean_recipient_list(raw_list: Any) -> List[str]:
    """Extract and sanitize list of unique deliverable email addresses."""
    if isinstance(raw_list, str):
        raw_items = raw_list.replace(";", ",").split(",")
    elif isinstance(raw_list, list):
        raw_items = raw_list
    else:
        raw_items = []
    clean_list: List[str] = []
    for item in raw_items:
        c = sanitize_email_address(item)
        if c and is_deliverable_email_domain(c) and c not in clean_list:
            clean_list.append(c)
    return clean_list


def is_identity_effectively_active(db: Session, identity: MasterIdentity) -> Tuple[bool, Optional[str]]:
    """
    Determine whether a MasterIdentity is currently active.
    Returns (False, reason) if disabled in CIAM AdminUser, M365, AD (for AD users),
    or all linked Spoke apps (for approved non-AD accounts).
    """
    uname_clean = (identity.username or "").strip().lower()
    if uname_clean:
        linked_admin = (
            db.query(AdminUser)
            .filter(func.lower(AdminUser.username) == uname_clean)
            .first()
        )
        if linked_admin and not linked_admin.is_active:
            return False, f"บัญชี '{identity.username}' ถูกปิดใช้งานใน CIAM"

    mappings = (
        db.query(AppAccountMapping, ConnectedApplication)
        .join(ConnectedApplication, AppAccountMapping.application_id == ConnectedApplication.id)
        .filter(AppAccountMapping.identity_id == identity.id)
        .all()
    )
    for m, app in mappings:
        if app and (app.app_code or "").strip().lower() == "m365" and not m.is_active_in_app:
            return False, f"บัญชีอีเมล M365 ของ '{identity.username}' ถูกปิดใช้งาน"

    is_approved_non_ad = bool(
        identity.is_approved_exception
        and (identity.exception_type or "").upper()
        in {"LOCAL_ACCOUNT", "SERVICE_ACCOUNT", "SHARED_MAILBOX", "SYSTEM_ACCOUNT"}
    )
    if not is_approved_non_ad:
        if not identity.is_active_in_ad:
            return False, f"บัญชี '{identity.username}' ถูกปิดใช้งานใน Active Directory"
    else:
        if mappings and not any(m.is_active_in_app for m, _ in mappings):
            return False, f"บัญชี '{identity.username}' ถูกปิดใช้งานทุกระบบลูก"

    return True, None


def is_email_account_disabled(db: Session, email: Optional[str]) -> Tuple[bool, Optional[str]]:
    """
    Check if an email address belongs to a disabled account or uses a non-routable domain.
    Shared distribution lists with no matching AdminUser or MasterIdentity return (False, None).
    """
    clean_em = sanitize_email_address(email)
    if not clean_em or not is_deliverable_email_domain(clean_em):
        return True, "โดเมนอีเมลไม่สามารถส่งได้จริง (Non-routable domain)"

    matched_admins = (
        db.query(AdminUser)
        .filter(func.lower(func.trim(AdminUser.email)) == clean_em)
        .all()
    )
    matched_identities = (
        db.query(MasterIdentity)
        .filter(func.lower(func.trim(MasterIdentity.email)) == clean_em)
        .all()
    )

    if not matched_admins and not matched_identities:
        return False, None

    if matched_admins and all(not a.is_active for a in matched_admins):
        usernames = ", ".join(a.username for a in matched_admins)
        return True, f"บัญชีผู้ดูแล/ผู้ใช้ ({usernames}) ถูกปิดการใช้งาน"

    non_builtin_admins = [
        a for a in matched_admins
        if (a.username or "").strip().lower() not in {"admin", "superadmin"}
    ]
    if non_builtin_admins:
        if all(not a.is_active for a in non_builtin_admins):
            return True, "บัญชีผู้ใช้ที่ผูกกับอีเมลนี้ถูกปิดการใช้งาน"
        non_builtin_statuses = []
        for a in non_builtin_admins:
            if not a.is_active:
                non_builtin_statuses.append((False, f"บัญชี '{a.username}' ถูกปิดการใช้งาน"))
                continue
            linked_ident = (
                db.query(MasterIdentity)
                .filter(func.lower(MasterIdentity.username) == (a.username or "").strip().lower())
                .first()
            )
            if linked_ident:
                non_builtin_statuses.append(is_identity_effectively_active(db, linked_ident))
            else:
                non_builtin_statuses.append((True, None))
        if non_builtin_statuses and not any(ok for ok, _ in non_builtin_statuses):
            return True, non_builtin_statuses[0][1] or "บัญชีผู้ใช้ที่ผูกกับอีเมลนี้ถูกปิดการใช้งาน"

    if matched_identities:
        statuses = [is_identity_effectively_active(db, ident) for ident in matched_identities]
        if not any(ok for ok, _ in statuses):
            return True, statuses[0][1] or "บัญชีที่ผูกกับอีเมลนี้ถูกปิดการใช้งาน"

    return False, None


def filter_deliverable_active_recipients(
    db: Session, raw_candidates: Any
) -> Tuple[List[str], List[Dict[str, str]]]:
    """Filter candidate recipient emails to only deliverable, non-disabled accounts."""
    if isinstance(raw_candidates, str):
        raw_items = raw_candidates.replace(";", ",").split(",")
    elif isinstance(raw_candidates, list):
        raw_items = raw_candidates
    else:
        raw_items = []

    eligible: List[str] = []
    skipped: List[Dict[str, str]] = []
    seen_skipped: set = set()

    for item in raw_items:
        raw_str = str(item or "").strip()
        if not raw_str:
            continue
        clean_em = sanitize_email_address(raw_str)
        if not clean_em:
            if raw_str.lower() not in seen_skipped:
                seen_skipped.add(raw_str.lower())
                skipped.append({"email": raw_str, "reason": "รูปแบบอีเมลไม่ถูกต้อง"})
            continue
        if not is_deliverable_email_domain(clean_em):
            if clean_em not in seen_skipped:
                seen_skipped.add(clean_em)
                skipped.append({"email": clean_em, "reason": "โดเมนอีเมลไม่สามารถส่งได้จริง (Non-routable domain)"})
            continue
        disabled, reason = is_email_account_disabled(db, clean_em)
        if disabled:
            if clean_em not in seen_skipped:
                seen_skipped.add(clean_em)
                skipped.append({"email": clean_em, "reason": reason or "บัญชีถูกปิดการใช้งาน"})
            continue
        if clean_em not in eligible:
            eligible.append(clean_em)

    return eligible, skipped

DEFAULT_DIGEST_CONFIG: Dict[str, Any] = {
    "enabled": False,
    "send_time": "07:00",
    "smtp_host": "smtp.office365.com",
    "smtp_port": 587,
    "smtp_user": "",
    "smtp_password": "",
    "use_tls": True,
    "from_email": "Window Asia Central IAM <ciam-alert@windowasia.com>",
    "recipients": [],
    "notify_admins_enabled": True,
    "last_run_at": None,
    "last_scheduled_date": None,
    "last_status": "IDLE",
    "last_summary": None,
    "last_error": None,
}


def get_bangkok_now() -> datetime:
    return datetime.now(timezone.utc).astimezone(BANGKOK_TZ)


def calculate_next_digest_run(send_time_str: str, now_bkk: datetime) -> Optional[str]:
    """Calculate next run time based on send_time (e.g. 07:00)."""
    try:
        parts = send_time_str.split(":")
        target_h = int(parts[0])
        target_m = int(parts[1]) if len(parts) > 1 else 0

        next_run = now_bkk.replace(hour=target_h, minute=target_m, second=0, microsecond=0)
        if next_run <= now_bkk:
            next_run += timedelta(days=1)
        return next_run.isoformat()
    except Exception as e:
        logger.warning("Error calculating next digest run: %s", e)
        return None


def get_daily_digest_config(db: Session, mask_password: bool = True) -> Dict[str, Any]:
    """Retrieve Daily Email Digest configuration from SystemSetting."""
    setting = db.query(SystemSetting).filter_by(setting_key="daily_email_digest_schedule").first()
    if not setting:
        config = DEFAULT_DIGEST_CONFIG.copy()
    else:
        config = {**DEFAULT_DIGEST_CONFIG, **setting.setting_value}

    now_bkk = get_bangkok_now()
    config["next_run_at"] = calculate_next_digest_run(config.get("send_time", "07:00"), now_bkk)

    raw_password = config.get("smtp_password", "") or ""
    config["has_password"] = bool(raw_password)

    if mask_password:
        if raw_password:
            config["smtp_password_masked"] = "******"
        else:
            config["smtp_password_masked"] = ""
        # Do not expose plain password when masked
        config["smtp_password"] = config["smtp_password_masked"]

    return config


def save_daily_digest_config(db: Session, update_data: Dict[str, Any]) -> Dict[str, Any]:
    """Update Daily Email Digest configuration in SystemSetting."""
    setting = db.query(SystemSetting).filter_by(setting_key="daily_email_digest_schedule").first()
    current_val = dict(setting.setting_value) if (setting and setting.setting_value) else DEFAULT_DIGEST_CONFIG.copy()

    if "enabled" in update_data and update_data["enabled"] is not None:
        current_val["enabled"] = bool(update_data["enabled"])

    if "send_time" in update_data and update_data["send_time"]:
        parts = str(update_data["send_time"]).strip().split(":")
        if len(parts) >= 2 and 0 <= int(parts[0]) <= 23 and 0 <= int(parts[1]) <= 59:
            current_val["send_time"] = f"{int(parts[0]):02d}:{int(parts[1]):02d}"

    if "smtp_host" in update_data and update_data["smtp_host"] is not None:
        current_val["smtp_host"] = str(update_data["smtp_host"]).strip()

    if "smtp_port" in update_data and update_data["smtp_port"] is not None:
        try:
            current_val["smtp_port"] = int(update_data["smtp_port"])
        except (ValueError, TypeError):
            pass

    if "smtp_user" in update_data and update_data["smtp_user"] is not None:
        current_val["smtp_user"] = str(update_data["smtp_user"]).strip()

    # Password preservation if masked or blank
    if "smtp_password" in update_data:
        pwd = str(update_data["smtp_password"]).strip()
        if pwd and not pwd.startswith("***"):
            current_val["smtp_password"] = pwd

    if "use_tls" in update_data and update_data["use_tls"] is not None:
        current_val["use_tls"] = bool(update_data["use_tls"])

    if "from_email" in update_data and update_data["from_email"] is not None:
        current_val["from_email"] = str(update_data["from_email"]).strip()

    if "recipients" in update_data and update_data["recipients"] is not None:
        current_val["recipients"] = _clean_recipient_list(update_data["recipients"])

    if "notify_admins_enabled" in update_data and update_data["notify_admins_enabled"] is not None:
        current_val["notify_admins_enabled"] = bool(update_data["notify_admins_enabled"])

    if not setting:
        setting = SystemSetting(
            setting_key="daily_email_digest_schedule",
            setting_value=dict(current_val),
            description="Daily Security and Identity Digest Email Notification schedule and SMTP configuration"
        )
        db.add(setting)
    else:
        setting.setting_value = dict(current_val)
        flag_modified(setting, "setting_value")

    db.commit()
    db.refresh(setting)
    return get_daily_digest_config(db, mask_password=True)


async def collect_daily_digest_metrics(db: Session) -> Dict[str, Any]:
    """
    Collect comprehensive security, identity, and spoke health metrics
    from the Central IAM database for the daily executive digest.
    """
    now_bkk = get_bangkok_now()
    now_utc = datetime.now(timezone.utc)
    since_24h = now_utc - timedelta(hours=24)

    # 1. Identity & Directory KPI
    total_identities = db.query(MasterIdentity).count()
    active_ad = db.query(MasterIdentity).filter(MasterIdentity.is_active_in_ad == True).count()
    inactive_ad = total_identities - active_ad

    # Local accounts count
    local_accounts_count = db.query(MasterIdentity).filter(
        MasterIdentity.exception_type == "LOCAL_ACCOUNT"
    ).count()

    # 2. Ghost Accounts / Discrepancies (separated into AD-Ghost vs HR-Ghost)
    discrepancies = find_account_discrepancies(db)
    ghost_accounts_data = []
    hr_ghost_accounts_data = []
    ad_ghost_accounts_data = []
    for d in discrepancies[:30]:  # limit to top 30 for email
        u_name = getattr(d, "username", None) or (d.get("username") if isinstance(d, dict) else "-")
        f_name = getattr(d, "full_name", None) or (d.get("full_name") if isinstance(d, dict) else "-")
        dept = getattr(d, "department", None) or (d.get("department") if isinstance(d, dict) else "-")
        app_n = getattr(d, "app_name", None) or (d.get("app_name") if isinstance(d, dict) else "ยังค้างในระบบลูก")
        g_type = getattr(d, "ghost_type", None) or (d.get("ghost_type") if isinstance(d, dict) else "AD_GHOST") or "AD_GHOST"
        reason_txt = getattr(d, "reason", None) or (d.get("reason") if isinstance(d, dict) else "")
        item = {
            "username": u_name,
            "full_name": f_name,
            "department": dept or "-",
            "ad_status": "🟡 AD ยังเปิด (HR ลาออกแล้ว)" if g_type == "HR_GHOST" else "🔴 ปิดใช้งานใน AD",
            "active_spokes": [app_n],
            "spokes_text": app_n,
            "ghost_type": g_type,
            "reason": reason_txt,
        }
        ghost_accounts_data.append(item)
        if g_type == "HR_GHOST":
            hr_ghost_accounts_data.append(item)
        else:
            ad_ghost_accounts_data.append(item)

    # 3. Connected Spoke Applications
    apps = (
        db.query(ConnectedApplication)
        .filter(ConnectedApplication.is_active == True)
        .order_by(ConnectedApplication.id.asc())
        .all()
    )
    apps_data = []
    online_count = 0
    offline_count = 0
    break_glass_count = 0
    latest_fw = _normalize_framework_version(CURRENT_SPOKE_FRAMEWORK_VERSION)
    sso_spokes_total = 0
    framework_latest_count = 0
    framework_outdated_count = 0
    framework_unknown_count = 0

    for a in apps:
        is_online = (a.health_status == "ONLINE")
        if is_online:
            online_count += 1
        else:
            offline_count += 1

        is_break_glass = (a.spoke_sso_status in ("BREAK_GLASS", "DISABLED"))
        if is_break_glass:
            break_glass_count += 1

        is_direct_infra = (
            ((a.app_code or "").strip().lower() in DIRECT_INFRA_CODES)
            or ((a.connector_type or "").strip().upper() in DIRECT_INFRA_CONNECTORS)
        )
        raw_fw = _normalize_framework_version(getattr(a, "spoke_framework_version", None))
        if is_direct_infra:
            framework_status = "DIRECT_INFRA"
            reported_fw: Optional[str] = None
            is_fw_latest = False
        else:
            sso_spokes_total += 1
            if not raw_fw:
                framework_status = "UNKNOWN"
                reported_fw = None
                is_fw_latest = False
                framework_unknown_count += 1
            elif _is_framework_version_latest(raw_fw, latest_fw):
                framework_status = "LATEST"
                reported_fw = raw_fw
                is_fw_latest = True
                framework_latest_count += 1
            else:
                framework_status = "OUTDATED"
                reported_fw = raw_fw
                is_fw_latest = False
                framework_outdated_count += 1

        apps_data.append({
            "app_code": a.app_code,
            "app_name": a.app_name,
            "connector_type": a.connector_type,
            "health_status": a.health_status or "UNKNOWN",
            "spoke_sso_status": a.spoke_sso_status or "ACTIVE",
            "latency_ms": getattr(a, "last_latency_ms", None) or 0,
            "is_online": is_online,
            "is_break_glass": is_break_glass,
            "spoke_framework_version": reported_fw,
            "latest_framework_version": latest_fw,
            "is_direct_infra": is_direct_infra,
            "framework_status": framework_status,
            "is_framework_latest": is_fw_latest,
        })

    # 4. AD Sync Agent Multi-VPN Cluster Health Check
    ad_cluster = await probe_ad_gateway_cluster(db)
    active_ad_node = ad_cluster["active_node"]

    # 5. Daily Sync Schedule Result (from 04:00 AM)
    sync_setting = db.query(SystemSetting).filter_by(setting_key="sync_schedule").first()
    sync_summary = "ไม่มีประวัติการซิงก์"
    sync_status = "IDLE"
    sync_last_run = None
    if sync_setting and sync_setting.setting_value:
        sv = sync_setting.setting_value
        sync_summary = sv.get("last_summary") or "การซิงก์รอบอัตโนมัติสำเร็จ"
        sync_status = sv.get("last_status", "IDLE")
        sync_last_run = sv.get("last_run_at")

    # 6. Past 24-Hour Security & Account Change Audit Events (Yesterday + overnight 04:00 sync)
    created_action_types = {
        "PROVISION_USER",
        "CREATE_USER",
        "CREATE_LOCAL_PORTAL_ACCOUNT",
        "ASSIGN_SPOKE_ACCESS",
        "AD_ACCOUNT_DISCOVERED",
        "SPOKE_ACCOUNT_DISCOVERED",
        "AGENT_CMD_PROVISION_USER",
    }
    disabled_action_types = {
        "OFFBOARD_USER",
        "DEPROVISION_USER",
        "DISPATCH_DEPROVISION",
        "HR_AUTO_BLOCK_RESIGNED",
        "DISABLE_SPOKE_ACCESS",
        "AD_ACCOUNT_DISABLED",
        "AGENT_CMD_DISABLE_USER",
    }
    enabled_action_types = {
        "ENABLE_USER",
        "ENABLE_SPOKE_ACCESS",
        "AD_ACCOUNT_ENABLED",
        "AGENT_CMD_ENABLE_USER",
    }
    governance_action_types = {
        "CREATE_APP",
        "DELETE_APP",
        "USER_ROLE_UPDATED",
        "LINK_APP_ACCOUNT",
        "MERGE_IDENTITY",
        "APPROVE_EXCEPTION",
        "REVOKE_EXCEPTION",
        "SPOKE_OVERRIDE_REJECTED",
        "LOCK_SPOKE_ACCESS",
        "UNLOCK_SPOKE_ACCESS",
        "ADMIN_LOCK_STATUS",
        "ADMIN_UNLOCK_STATUS",
        "HR_MASS_BLOCK_GUARD_TRIGGERED",
        "AD_SYNC_MASS_DISABLE_BLOCKED",
        "HR_BLOCK_CLEARED",
        "HR_RESIGNATION_SCHEDULED",
        "HR_IDENTITY_LINKED",
    }
    all_relevant_types = (
        created_action_types
        | disabled_action_types
        | enabled_action_types
        | governance_action_types
        | {"SPOKE_STATUS_CHANGED"}
    )

    recent_logs = (
        db.query(IamAuditLog)
        .filter(
            IamAuditLog.action_type.in_(list(all_relevant_types)),
            IamAuditLog.created_at >= since_24h,
            or_(IamAuditLog.source_app_code.is_(None), IamAuditLog.source_app_code == "CIAM"),
        )
        .order_by(desc(IamAuditLog.created_at))
        .all()
    )

    created_accounts: List[Dict[str, Any]] = []
    disabled_accounts: List[Dict[str, Any]] = []
    enabled_accounts: List[Dict[str, Any]] = []
    governance_events: List[Dict[str, Any]] = []
    all_changes: List[Dict[str, Any]] = []
    offboardings_data: List[Dict[str, Any]] = []

    def _fmt_bkk(dt: Optional[datetime]) -> str:
        if not dt:
            return "-"
        aware = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        return aware.astimezone(BANGKOK_TZ).strftime("%d/%m %H:%M")

    for log in recent_logs:
        act = (log.action_type or "").upper()
        new_st = (log.new_status or "").upper()
        if act in {"SPOKE_ACCOUNT_DISCOVERED", "AD_ACCOUNT_DISCOVERED"} and new_st == "DISABLED":
            continue

        if act in created_action_types:
            cat = "CREATED"
            cat_label = "🟢 สร้างบัญชีใหม่"
            cat_color = "#15803d"
            cat_bg = "#dcfce7"
        elif act in disabled_action_types or (act == "SPOKE_STATUS_CHANGED" and new_st == "DISABLED"):
            cat = "DISABLED"
            cat_label = "🔴 ปิดใช้งาน / ลาออก"
            cat_color = "#b91c1c"
            cat_bg = "#fee2e2"
        elif act in enabled_action_types or (act == "SPOKE_STATUS_CHANGED" and new_st == "ACTIVE"):
            cat = "ENABLED"
            cat_label = "🔵 เปิดใช้งานคืน"
            cat_color = "#1d4ed8"
            cat_bg = "#dbeafe"
        else:
            cat = "GOVERNANCE"
            cat_label = "🟠 ควบคุมสิทธิ์"
            cat_color = "#b45309"
            cat_bg = "#fef3c7"

        item = {
            "category": cat,
            "category_label": cat_label,
            "category_color": cat_color,
            "category_bg": cat_bg,
            "action_type": act,
            "target_username": log.target_username or "-",
            "affected_app_code": (log.affected_app_code or "-").upper(),
            "actor": log.actor_username or "System",
            "reason": log.reason or "-",
            "status": log.status or "SUCCESS",
            "timestamp": _fmt_bkk(log.created_at),
        }
        all_changes.append(item)
        if cat == "CREATED":
            created_accounts.append(item)
        elif cat == "DISABLED":
            disabled_accounts.append(item)
            if act in {"OFFBOARD_USER", "DEPROVISION_USER", "DISPATCH_DEPROVISION", "HR_AUTO_BLOCK_RESIGNED"}:
                offboardings_data.append(item)
        elif cat == "ENABLED":
            enabled_accounts.append(item)
        else:
            governance_events.append(item)

    # Recent Admin Setting modifications
    admin_actions_count = (
        db.query(IamAuditLog)
        .filter(
            IamAuditLog.created_at >= since_24h,
            or_(IamAuditLog.source_app_code.is_(None), IamAuditLog.source_app_code == "CIAM"),
            (IamAuditLog.action_type.like("%ADMIN%") | IamAuditLog.action_type.like("%SETTING%"))
        )
        .count()
    )

    # 6B. Security Threats & Suspicious Patterns (Last 24h across CIAM + ALL Spokes)
    from app.services.threat_detection_service import collect_24h_threat_summary, load_threat_config

    threat_cfg = load_threat_config(db, use_cache=False)
    threat_summary = collect_24h_threat_summary(db, hours=24)
    include_threats_in_digest = bool(threat_cfg.get("include_in_daily_digest", True))

    # 6C. HumanSoft Open API Shadow Sync Summary (only when enabled)
    humansoft_summary = None
    try:
        from app.services.humansoft_sync_service import get_humansoft_digest_summary
        humansoft_summary = get_humansoft_digest_summary(db)
    except Exception as hs_dig_err:
        logger.debug("HumanSoft digest summary skipped: %s", hs_dig_err)

    # 6D. File Share Access Governance Summary (\\wa-files, read-only 2-level monitor)
    file_share_summary = None
    try:
        from app.services.file_share_service import get_file_share_digest_summary
        file_share_summary = get_file_share_digest_summary(db, hours=24)
    except Exception as fs_dig_err:
        logger.debug("File Share digest summary skipped: %s", fs_dig_err)

    # 7. Risk Level Determination
    if (
        len(discrepancies) > 0
        or break_glass_count > 0
        or not ad_cluster["any_online"]
        or (include_threats_in_digest and threat_summary.get("critical_count", 0) > 0)
    ):
        risk_level = "HIGH"
        risk_label = "🔴 ระดับความเสี่ยงสูง (HIGH RISK / ATTENTION REQUIRED)"
        risk_color = "#dc2626"
    elif (
        offline_count > 0
        or sync_status in ("PARTIAL_ERROR", "FAILED")
        or not ad_cluster["all_online"]
        or (include_threats_in_digest and threat_summary.get("high_count", 0) > 0)
    ):
        risk_level = "MEDIUM"
        risk_label = "🟡 ควรตรวจสอบ (MEDIUM RISK / ATTENTION NEEDED)"
        risk_color = "#d97706"
    else:
        risk_level = "LOW"
        risk_label = "🟢 ทุกระบบปลอดภัยและสมบูรณ์ (LOW RISK / ALL CLEAR)"
        risk_color = "#16a34a"

    return {
        "report_date_thai": now_bkk.strftime("%d/%m/%Y"),
        "report_time_thai": now_bkk.strftime("%H:%M น."),
        "timestamp_bkk": now_bkk.strftime("%Y-%m-%d %H:%M:%S"),
        "risk_level": risk_level,
        "risk_label": risk_label,
        "risk_color": risk_color,
        "latest_framework_version": latest_fw,
        "kpi": {
            "total_identities": total_identities,
            "active_ad": active_ad,
            "inactive_ad": inactive_ad,
            "local_accounts": local_accounts_count,
            "ghost_accounts_count": len(discrepancies),
            "hr_ghost_accounts_count": len([d for d in discrepancies if getattr(d, "ghost_type", "AD_GHOST") == "HR_GHOST"]),
            "connected_apps_total": len(apps),
            "connected_apps_online": online_count,
            "connected_apps_offline": offline_count,
            "break_glass_count": break_glass_count,
            "sso_spokes_total": sso_spokes_total,
            "framework_latest_count": framework_latest_count,
            "framework_outdated_count": framework_outdated_count,
            "framework_unknown_count": framework_unknown_count,
            "threat_alerts_24h": threat_summary.get("total_alerts", 0),
            "threat_critical_24h": threat_summary.get("critical_count", 0),
            "failed_logins_24h": threat_summary.get("failed_logins_24h", 0),
        },
        "security_threats": threat_summary,
        "humansoft_sync": humansoft_summary,
        "file_share_sync": file_share_summary,
        "ad_gateway": {
            "is_online": bool(ad_cluster["any_online"]),
            "all_online": bool(ad_cluster["all_online"]),
            "cluster_status": ad_cluster["cluster_status"],
            "online_count": int(ad_cluster["online_count"]),
            "total_count": int(ad_cluster["total_count"]),
            "latency_ms": int(active_ad_node.get("latency_ms") or 0),
            "message": ad_cluster["summary_message"],
            "servers": ad_cluster["servers"],
        },
        "ghost_accounts": ghost_accounts_data,
        "hr_ghost_accounts": hr_ghost_accounts_data,
        "ad_ghost_accounts": ad_ghost_accounts_data,
        "connected_apps": apps_data,
        "daily_sync": {
            "status": sync_status,
            "summary": sync_summary,
            "last_run": sync_last_run,
        },
        "past_24h_activity": {
            "offboardings_count": len(offboardings_data),
            "offboardings": offboardings_data,
            "admin_actions_count": admin_actions_count,
            "total_changes_count": len(all_changes),
            "created_count": len(created_accounts),
            "created_accounts": created_accounts,
            "disabled_count": len(disabled_accounts),
            "disabled_accounts": disabled_accounts,
            "enabled_count": len(enabled_accounts),
            "enabled_accounts": enabled_accounts,
            "governance_count": len(governance_events),
            "governance_events": governance_events,
            "all_changes": all_changes,
        }
    }


def render_daily_digest_html(metrics: Dict[str, Any]) -> str:
    """
    Render clean, responsive HTML email in Window Asia Corporate Deep Navy theme
    with KPI tiles, risk alerts, and clear tables.
    """
    kpi = metrics["kpi"]
    ghosts = metrics["ghost_accounts"]
    apps = metrics["connected_apps"]
    daily_sync = metrics["daily_sync"]
    past_24h = metrics["past_24h_activity"]
    ad_gw = metrics["ad_gateway"]

    # Ghost accounts rows
    ghost_rows = ""
    if ghosts:
        for g in ghosts:
            is_hr_g = g.get("ghost_type") == "HR_GHOST"
            badge_bg = "#fef3c7" if is_hr_g else "#fee2e2"
            badge_fg = "#b45309" if is_hr_g else "#b91c1c"
            badge_label = f"HR-Ghost: {g['spokes_text']}" if is_hr_g else g['spokes_text']
            ghost_rows += f"""
            <tr style="border-bottom: 1px solid #f1f5f9;">
              <td style="padding: 10px 12px; font-weight: 600; color: #1e293b;">{html_lib.escape(str(g['username']))}</td>
              <td style="padding: 10px 12px; color: #475569;">{html_lib.escape(str(g['full_name']))}</td>
              <td style="padding: 10px 12px; color: #475569;">{html_lib.escape(str(g['department']))}</td>
              <td style="padding: 10px 12px;">
                <span style="display: inline-block; background-color: {badge_bg}; color: {badge_fg}; font-size: 11px; font-weight: 700; padding: 3px 8px; border-radius: 9999px;">
                  {html_lib.escape(str(badge_label))}
                </span>
              </td>
            </tr>
            """
    else:
        ghost_rows = """
        <tr>
          <td colspan="4" style="padding: 16px; text-align: center; color: #16a34a; font-weight: 600; background-color: #f0fdf4;">
            ✓ ยอดเยี่ยม: ไม่พบบัญชีผีตกค้างในระบบลูก (Zero Ghost Accounts)
          </td>
        </tr>
        """

    # Spoke apps rows & Framework compliance summary
    latest_fw = _normalize_framework_version(
        metrics.get("latest_framework_version") or CURRENT_SPOKE_FRAMEWORK_VERSION
    )
    sso_spokes_total = kpi.get(
        "sso_spokes_total",
        sum(1 for a in apps if not a.get("is_direct_infra")),
    )
    fw_latest_cnt = kpi.get(
        "framework_latest_count",
        sum(1 for a in apps if a.get("framework_status") == "LATEST"),
    )
    fw_outdated_cnt = kpi.get(
        "framework_outdated_count",
        sum(1 for a in apps if a.get("framework_status") == "OUTDATED"),
    )
    fw_unknown_cnt = kpi.get(
        "framework_unknown_count",
        sum(1 for a in apps if a.get("framework_status") == "UNKNOWN"),
    )

    fw_summary_parts = [
        f'มาตรฐาน Spoke Framework ล่าสุด: <strong>v{html_lib.escape(latest_fw)}</strong>'
    ]
    if sso_spokes_total > 0:
        latest_color = "#15803d" if fw_latest_cnt == sso_spokes_total else "#475569"
        fw_summary_parts.append(
            f'<span style="color: {latest_color}; font-weight: 600;">อัปเดตล่าสุด {fw_latest_cnt}/{sso_spokes_total} ระบบ</span>'
        )
        if fw_outdated_cnt > 0:
            fw_summary_parts.append(
                f'<span style="color: #b91c1c; font-weight: 600;">• ล้าสมัย {fw_outdated_cnt}</span>'
            )
        if fw_unknown_cnt > 0:
            fw_summary_parts.append(
                f'<span style="color: #64748b;">• ยังไม่ระบุ {fw_unknown_cnt}</span>'
            )
    fw_summary_html = " | ".join(fw_summary_parts[:2]) + (
        f" {' '.join(fw_summary_parts[2:])}" if len(fw_summary_parts) > 2 else ""
    )

    spoke_rows = ""
    for a in apps:
        status_badge = (
            '<span style="background-color: #dcfce7; color: #15803d; font-size: 11px; font-weight: 700; padding: 2px 8px; border-radius: 9999px; white-space: nowrap;">🟢 ONLINE</span>'
            if a['is_online'] else
            '<span style="background-color: #fee2e2; color: #b91c1c; font-size: 11px; font-weight: 700; padding: 2px 8px; border-radius: 9999px; white-space: nowrap;">🔴 OFFLINE</span>'
        )
        sso_badge = (
            '<span style="color: #64748b; font-size: 11px; white-space: nowrap;">ปกติ</span>'
            if not a['is_break_glass'] else
            '<span style="background-color: #fef3c7; color: #b45309; font-size: 11px; font-weight: 700; padding: 2px 8px; border-radius: 9999px; white-space: nowrap;">⚠️ BREAK-GLASS</span>'
        )
        fw_status = a.get("framework_status")
        if not fw_status:
            if a.get("is_direct_infra"):
                fw_status = "DIRECT_INFRA"
            elif _normalize_framework_version(a.get("spoke_framework_version")):
                norm_ver = _normalize_framework_version(a.get("spoke_framework_version"))
                fw_status = "LATEST" if _is_framework_version_latest(norm_ver, latest_fw) else "OUTDATED"
            else:
                fw_status = "UNKNOWN"

        fw_ver_str = _normalize_framework_version(a.get("spoke_framework_version"))
        if fw_status == "DIRECT_INFRA":
            fw_badge = '<span style="display: inline-block; background-color: #f1f5f9; color: #475569; font-size: 10px; font-weight: 700; padding: 2px 7px; border-radius: 9999px; white-space: nowrap;">🛠️ Native Infra</span>'
        elif fw_status == "LATEST" and fw_ver_str:
            fw_badge = f'<span style="display: inline-block; background-color: #dcfce7; color: #15803d; font-size: 11px; font-weight: 700; padding: 2px 8px; border-radius: 9999px; white-space: nowrap;">✓ v{html_lib.escape(fw_ver_str)}</span>'
        elif fw_status == "OUTDATED" and fw_ver_str:
            fw_badge = f'<span style="display: inline-block; background-color: #fee2e2; color: #b91c1c; font-size: 11px; font-weight: 700; padding: 2px 8px; border-radius: 9999px; white-space: nowrap;">⚠️ v{html_lib.escape(fw_ver_str)}</span>'
        else:
            fw_badge = '<span style="display: inline-block; background-color: #f1f5f9; color: #64748b; font-size: 11px; font-weight: 600; padding: 2px 8px; border-radius: 9999px; white-space: nowrap;">ยังไม่ระบุ</span>'

        spoke_rows += f"""
        <tr style="border-bottom: 1px solid #f1f5f9;">
          <td style="padding: 8px 10px; font-weight: 600; color: #1e293b;">{html_lib.escape(str(a['app_name']))} <span style="font-size: 11px; color: #64748b; font-weight: normal;">({html_lib.escape(str(a['app_code']))})</span></td>
          <td style="padding: 8px 10px; color: #64748b; font-size: 11px;">{html_lib.escape(str(a['connector_type']))}</td>
          <td style="padding: 8px 10px;">{fw_badge}</td>
          <td style="padding: 8px 10px;">{status_badge}</td>
          <td style="padding: 8px 10px;">{sso_badge}</td>
        </tr>
        """

    # Past 24 hours account changes summary (Created / Disabled / Enabled / Governance)
    created_cnt = past_24h.get("created_count", 0)
    disabled_cnt = past_24h.get("disabled_count", 0)
    enabled_cnt = past_24h.get("enabled_count", 0)
    gov_cnt = past_24h.get("governance_count", 0)
    all_changes = past_24h.get("all_changes") or []
    total_changes_cnt = past_24h.get("total_changes_count", len(all_changes))

    changes_rows = ""
    if all_changes:
        for ch in all_changes[:40]:
            changes_rows += f"""
            <tr style="border-bottom: 1px solid #f1f5f9;">
              <td style="padding: 8px 10px;">
                <span style="display: inline-block; background-color: {ch['category_bg']}; color: {ch['category_color']}; font-size: 10px; font-weight: 700; padding: 2px 7px; border-radius: 9999px; white-space: nowrap;">
                  {html_lib.escape(str(ch['category_label']))}
                </span>
              </td>
              <td style="padding: 8px 10px; font-weight: 600; color: #1e293b;">{html_lib.escape(str(ch['target_username']))}</td>
              <td style="padding: 8px 10px; color: #475569; font-size: 11px;">{html_lib.escape(str(ch['affected_app_code']))}</td>
              <td style="padding: 8px 10px; color: #475569; font-size: 11px;">{html_lib.escape(str(ch['actor']))}</td>
              <td style="padding: 8px 10px; color: #64748b; font-size: 11px;">{html_lib.escape(str(ch['reason'])[:90])}</td>
              <td style="padding: 8px 10px; color: #64748b; font-size: 11px; white-space: nowrap;">{html_lib.escape(str(ch['timestamp']))}</td>
            </tr>
            """
        if len(all_changes) > 40:
            changes_rows += f"""
            <tr>
              <td colspan="6" style="padding: 8px 12px; text-align: center; color: #64748b; font-size: 11px; background-color: #f8fafc;">
                …และรายการเพิ่มเติมอีก {len(all_changes) - 40} รายการ (ดูทั้งหมดได้ที่หน้า Audit Trail)
              </td>
            </tr>
            """
    else:
        changes_rows = """
        <tr>
          <td colspan="6" style="padding: 14px; text-align: center; color: #64748b; font-size: 12px;">
            ไม่มีรายการสร้าง ปิด หรือเปลี่ยนแปลงสถานะบัญชีในรอบ 24 ชั่วโมงที่ผ่านมา
          </td>
        </tr>
        """

    offboard_text = f"""
      <table width="100%" cellpadding="0" cellspacing="0" style="margin-bottom: 10px;">
        <tr>
          <td width="25%" style="padding-right: 4px;">
            <div style="background-color: #dcfce7; border: 1px solid #86efac; border-radius: 6px; padding: 8px; text-align: center;">
              <div style="font-size: 16px; font-weight: 800; color: #15803d;">+{created_cnt}</div>
              <div style="font-size: 10px; font-weight: 700; color: #166534;">สร้างบัญชีใหม่</div>
            </div>
          </td>
          <td width="25%" style="padding: 0 2px;">
            <div style="background-color: #fee2e2; border: 1px solid #fca5a5; border-radius: 6px; padding: 8px; text-align: center;">
              <div style="font-size: 16px; font-weight: 800; color: #b91c1c;">{disabled_cnt}</div>
              <div style="font-size: 10px; font-weight: 700; color: #991b1b;">ปิดใช้งาน / ลาออก</div>
            </div>
          </td>
          <td width="25%" style="padding: 0 2px;">
            <div style="background-color: #dbeafe; border: 1px solid #93c5fd; border-radius: 6px; padding: 8px; text-align: center;">
              <div style="font-size: 16px; font-weight: 800; color: #1d4ed8;">{enabled_cnt}</div>
              <div style="font-size: 10px; font-weight: 700; color: #1e40af;">เปิดใช้งานคืน</div>
            </div>
          </td>
          <td width="25%" style="padding-left: 4px;">
            <div style="background-color: #fef3c7; border: 1px solid #fcd34d; border-radius: 6px; padding: 8px; text-align: center;">
              <div style="font-size: 16px; font-weight: 800; color: #b45309;">{gov_cnt}</div>
              <div style="font-size: 10px; font-weight: 700; color: #92400e;">ควบคุมสิทธิ์</div>
            </div>
          </td>
        </tr>
      </table>
      <div style="font-size: 12px; color: #475569; margin-bottom: 8px;">
        รวมความเคลื่อนไหวทั้งหมด <strong>{total_changes_cnt}</strong> รายการ (ครอบคลุมตั้งแต่เมื่อวานจนถึงรอบซิงก์ 04:00 น.):
      </div>
      <div style="border: 1px solid #e2e8f0; border-radius: 6px; overflow: hidden; background-color: #ffffff;">
        <table width="100%" cellpadding="0" cellspacing="0" style="font-size: 11px; text-align: left; border-collapse: collapse;">
          <thead>
            <tr style="background-color: #f1f5f9; color: #475569; border-bottom: 1px solid #e2e8f0;">
              <th style="padding: 7px 10px; font-weight: 700;">ประเภท</th>
              <th style="padding: 7px 10px; font-weight: 700;">บัญชีผู้ใช้</th>
              <th style="padding: 7px 10px; font-weight: 700;">ระบบ</th>
              <th style="padding: 7px 10px; font-weight: 700;">ผู้ดำเนินการ</th>
              <th style="padding: 7px 10px; font-weight: 700;">รายละเอียด</th>
              <th style="padding: 7px 10px; font-weight: 700;">เวลา</th>
            </tr>
          </thead>
          <tbody>
            {changes_rows}
          </tbody>
        </table>
      </div>
    """

    # Security Threats & Suspicious Patterns HTML block (CIAM + Spokes)
    threats = metrics.get("security_threats") or {}
    hs_sync = metrics.get("humansoft_sync")
    humansoft_section_html = ""
    if hs_sync and hs_sync.get("enabled"):
        hs_counts = hs_sync.get("counts") or {}
        hs_rows = ""
        for p_item in (hs_sync.get("top_pending_disable") or [])[:5]:
            hs_rows += (
                f"<tr>"
                f"<td style='padding:4px 8px;border-bottom:1px solid #e2e8f0;font-size:11px;font-family:monospace;'>{html_lib.escape(str(p_item.get('employee_code') or '-'))}</td>"
                f"<td style='padding:4px 8px;border-bottom:1px solid #e2e8f0;font-size:11px;'>{html_lib.escape(str(p_item.get('full_name_th') or '-'))}</td>"
                f"<td style='padding:4px 8px;border-bottom:1px solid #e2e8f0;font-size:11px;font-family:monospace;'>{html_lib.escape(str(p_item.get('matched_username') or '-'))}</td>"
                f"<td style='padding:4px 8px;border-bottom:1px solid #e2e8f0;font-size:11px;'>{html_lib.escape(str(p_item.get('signout_dt') or 'ยังไม่ระบุ'))}</td>"
                f"</tr>"
            )
        hs_table = ""
        if hs_rows:
            hs_table = (
                "<table width='100%' cellpadding='0' cellspacing='0' style='margin-top:8px;border-collapse:collapse;background:#ffffff;border:1px solid #e2e8f0;border-radius:6px;'>"
                "<thead><tr style='background:#f1f5f9;'>"
                "<th align='left' style='padding:5px 8px;font-size:10px;color:#475569;'>รหัส พนง.</th>"
                "<th align='left' style='padding:5px 8px;font-size:10px;color:#475569;'>ชื่อ-สกุล</th>"
                "<th align='left' style='padding:5px 8px;font-size:10px;color:#475569;'>บัญชี IT</th>"
                "<th align='left' style='padding:5px 8px;font-size:10px;color:#475569;'>วันลาออก</th>"
                "</tr></thead><tbody>" + hs_rows + "</tbody></table>"
            )
        humansoft_section_html = f"""
              <!-- SECTION: HUMANSOFT SHADOW SYNC -->
              <tr>
                <td style="padding: 4px 28px 20px 28px;">
                  <h3 style="margin: 0 0 10px 0; font-size: 14px; font-weight: 700; color: #0f172a; text-transform: uppercase; letter-spacing: 0.5px;">
                    👥 สรุปการเทียบข้อมูล HumanSoft (Shadow Sync - Read-Only)
                  </h3>
                  <div style="background-color: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px;">
                    <div style="font-size: 12px; color: #1e293b;">
                      สถานะล่าสุด: <strong>{html_lib.escape(str(hs_sync.get('last_run_status') or 'IDLE'))}</strong> ({html_lib.escape(str(hs_sync.get('environment') or 'PROD'))})
                      &nbsp;|&nbsp; รอตรวจปิดสิทธิ์: <strong style="color:#dc2626;">{hs_counts.get('pending_disable', 0)}</strong>
                      &nbsp;|&nbsp; พนักงานใหม่: <strong style="color:#0284c7;">{hs_counts.get('new_hire', 0)}</strong>
                      &nbsp;|&nbsp; Re-hire: <strong style="color:#d97706;">{hs_counts.get('rehire_conflict', 0)}</strong>
                    </div>
                    {hs_table}
                  </div>
                </td>
              </tr>"""

    fs_sync = metrics.get("file_share_sync")
    file_share_section_html = ""
    if fs_sync:
        fs_items = fs_sync.get("items") or []
        fs_rows = ""
        for item in fs_items[:15]:
            ctype = str(item.get("change_type") or "")
            if ctype == "REVOKED":
                c_bg, c_fg = "#fee2e2", "#b91c1c"
            elif ctype == "GRANTED":
                c_bg, c_fg = "#dcfce7", "#15803d"
            elif ctype == "LEVEL_CHANGED":
                c_bg, c_fg = "#fef3c7", "#b45309"
            else:
                c_bg, c_fg = "#e0f2fe", "#0369a1"
            fs_rows += (
                f"<tr style='border-bottom:1px solid #f1f5f9;'>"
                f"<td style='padding:6px 8px;'><span style='display:inline-block;background:{c_bg};color:{c_fg};font-size:10px;font-weight:700;padding:2px 6px;border-radius:9999px;white-space:nowrap;'>{html_lib.escape(str(item.get('change_label') or ctype))}</span></td>"
                f"<td style='padding:6px 8px;font-size:11px;font-family:monospace;color:#0f172a;'>{html_lib.escape(str(item.get('username') or '-'))}</td>"
                f"<td style='padding:6px 8px;font-size:11px;color:#334155;'>{html_lib.escape(str(item.get('folder_path') or item.get('root_folder_name') or '-'))}</td>"
                f"<td style='padding:6px 8px;font-size:11px;color:#475569;'>{html_lib.escape(str(item.get('summary_th') or '-'))[:95]}</td>"
                f"<td style='padding:6px 8px;font-size:10px;color:#64748b;white-space:nowrap;'>{html_lib.escape(str(item.get('timestamp') or '-'))}</td>"
                f"</tr>"
            )
        if fs_rows:
            fs_table = (
                "<div style='border:1px solid #e2e8f0;border-radius:6px;overflow:hidden;background:#ffffff;margin-top:10px;'>"
                "<table width='100%' cellpadding='0' cellspacing='0' style='border-collapse:collapse;text-align:left;'>"
                "<thead><tr style='background:#f1f5f9;color:#475569;border-bottom:1px solid #e2e8f0;'>"
                "<th style='padding:6px 8px;font-size:10px;font-weight:700;'>ประเภท</th>"
                "<th style='padding:6px 8px;font-size:10px;font-weight:700;'>ผู้ใช้ / Principal</th>"
                "<th style='padding:6px 8px;font-size:10px;font-weight:700;'>โฟลเดอร์</th>"
                "<th style='padding:6px 8px;font-size:10px;font-weight:700;'>รายละเอียด</th>"
                "<th style='padding:6px 8px;font-size:10px;font-weight:700;'>เวลา</th>"
                "</tr></thead><tbody>" + fs_rows + "</tbody></table></div>"
            )
        else:
            fs_table = (
                "<div style='background:#f0fdf4;border:1px solid #bbf7d0;color:#166534;padding:9px 12px;border-radius:6px;font-size:11px;font-weight:600;margin-top:10px;'>"
                "✅ ไม่มีการเพิ่ม ถอดถอน หรือเปลี่ยนระดับสิทธิ์บน File Share ในรอบ 24 ชม. ที่ผ่านมา"
                "</div>"
            )
        fs_root_label = html_lib.escape(str(fs_sync.get("root_path") or r"\\wa-files"))
        file_share_section_html = f"""
              <!-- SECTION: FILE SHARE ACCESS GOVERNANCE -->
              <tr>
                <td style="padding: 4px 28px 20px 28px;">
                  <h3 style="margin: 0 0 10px 0; font-size: 14px; font-weight: 700; color: #0f172a; text-transform: uppercase; letter-spacing: 0.5px;">
                    📂 สรุปการเปลี่ยนแปลงสิทธิ์ File Share ({fs_root_label}) รอบ 24 ชม.
                  </h3>
                  <div style="background-color: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px;">
                    <table width="100%" cellpadding="0" cellspacing="0" style="border-collapse: collapse;">
                      <tr>
                        <td width="25%" style="padding: 3px;">
                          <div style="background:#dcfce7;border:1px solid #86efac;border-radius:6px;padding:7px;text-align:center;">
                            <div style="font-size:16px;font-weight:800;color:#15803d;">+{fs_sync.get('granted_24h', 0)}</div>
                            <div style="font-size:10px;font-weight:700;color:#166534;">เพิ่มสิทธิ์ใหม่</div>
                          </div>
                        </td>
                        <td width="25%" style="padding: 3px;">
                          <div style="background:#fee2e2;border:1px solid #fca5a5;border-radius:6px;padding:7px;text-align:center;">
                            <div style="font-size:16px;font-weight:800;color:#b91c1c;">{fs_sync.get('revoked_24h', 0)}</div>
                            <div style="font-size:10px;font-weight:700;color:#991b1b;">ถอดถอน/ยกเลิกสิทธิ์</div>
                          </div>
                        </td>
                        <td width="25%" style="padding: 3px;">
                          <div style="background:#fef3c7;border:1px solid #fcd34d;border-radius:6px;padding:7px;text-align:center;">
                            <div style="font-size:16px;font-weight:800;color:#b45309;">{fs_sync.get('level_changed_24h', 0)}</div>
                            <div style="font-size:10px;font-weight:700;color:#92400e;">เปลี่ยนระดับสิทธิ์</div>
                          </div>
                        </td>
                        <td width="25%" style="padding: 3px;">
                          <div style="background:#f1f5f9;border:1px solid #cbd5e1;border-radius:6px;padding:7px;text-align:center;">
                            <div style="font-size:16px;font-weight:800;color:#dc2626;">{fs_sync.get('stale_risk_count', 0)}</div>
                            <div style="font-size:10px;font-weight:700;color:#475569;">สิทธิ์ค้างเสี่ยง</div>
                          </div>
                        </td>
                      </tr>
                    </table>
                    <div style="font-size: 11px; color: #475569; margin-top: 8px;">
                      ติดตามทั้งหมด <strong>{fs_sync.get('total_folders', 0)}</strong> โฟลเดอร์ | ผู้ใช้ <strong>{fs_sync.get('total_unique_users', 0)}</strong> คน |
                      ลาออก/AD ปิด: <strong style="color:#dc2626;">{fs_sync.get('resigned_or_disabled_count', 0)}</strong> |
                      Orphan SID: <strong>{fs_sync.get('orphan_sid_count', 0)}</strong> |
                      ซิงก์ล่าสุด: {html_lib.escape(str(fs_sync.get('last_sync_at') or '-'))}
                    </div>
                    {fs_table}
                  </div>
                </td>
              </tr>"""
    t_crit = int(threats.get("critical_count") or 0)
    t_high = int(threats.get("high_count") or 0)
    t_fail = int(threats.get("failed_logins_24h") or 0)
    t_lock = int(threats.get("lockouts_bot_24h") or 0)
    t_patterns = threats.get("detected_patterns") or []
    t_ips = threats.get("top_suspicious_ips") or []

    if t_patterns:
        pattern_rows_html = ""
        for pat in t_patterns[:10]:
            p_sev = str(pat.get("severity") or "MEDIUM").upper()
            if p_sev == "CRITICAL":
                p_bg, p_fg = "#dc2626", "#ffffff"
            elif p_sev == "HIGH":
                p_bg, p_fg = "#fee2e2", "#991b1b"
            else:
                p_bg, p_fg = "#fef3c7", "#92400e"
            pattern_rows_html += (
                f'<tr style="border-bottom: 1px solid #e2e8f0;">'
                f'<td style="padding: 7px 8px; white-space: nowrap;"><span style="background:{p_bg}; color:{p_fg}; font-size:10px; font-weight:700; padding:2px 6px; border-radius:4px;">{html_lib.escape(p_sev)}</span></td>'
                f'<td style="padding: 7px 8px; font-weight:700; color:#0f172a;">{html_lib.escape(str(pat.get("title_th") or "-"))}'
                f'<div style="font-weight:400; color:#475569; font-size:10px; margin-top:2px;">{html_lib.escape(str(pat.get("summary_th") or ""))}</div></td>'
                f'<td style="padding: 7px 8px; font-family:monospace; color:#1e40af; font-size:10px;">{html_lib.escape(str(pat.get("source_app_code") or "CIAM"))}</td>'
                f'<td style="padding: 7px 8px; font-family:monospace; color:#334155; font-size:10px;">{html_lib.escape(str(pat.get("ip_address") or "-"))}</td>'
                f'<td style="padding: 7px 8px; color:#64748b; font-size:10px; white-space:nowrap;">{html_lib.escape(str(pat.get("timestamp") or "-"))}</td>'
                f'</tr>'
            )
        threat_detail_html = f"""
        <div style="border: 1px solid #fecaca; border-radius: 6px; overflow: hidden; background-color: #ffffff; margin-top: 10px;">
          <table width="100%" cellpadding="0" cellspacing="0" style="font-size: 11px; text-align: left; border-collapse: collapse;">
            <thead>
              <tr style="background-color: #fef2f2; color: #7f1d1d; border-bottom: 1px solid #fecaca;">
                <th style="padding: 6px 8px; font-weight: 700;">ระดับ</th>
                <th style="padding: 6px 8px; font-weight: 700;">พฤติกรรมต้องสงสัย</th>
                <th style="padding: 6px 8px; font-weight: 700;">ระบบ</th>
                <th style="padding: 6px 8px; font-weight: 700;">IP</th>
                <th style="padding: 6px 8px; font-weight: 700;">เวลา</th>
              </tr>
            </thead>
            <tbody>{pattern_rows_html}</tbody>
          </table>
        </div>
        """
    else:
        threat_detail_html = (
            '<div style="background-color:#f0fdf4; border:1px solid #bbf7d0; color:#166534; '
            'padding:10px 12px; border-radius:6px; font-size:12px; font-weight:600; margin-top:10px;">'
            '✅ ไม่พบพฤติกรรมต้องสงสัยหรือรูปแบบการโจมตีในรอบ 24 ชม. ที่ผ่านมา'
            '</div>'
        )

    top_ip_html = ""
    if t_ips:
        ip_badges = " ".join(
            f'<span style="display:inline-block; background:#fff; border:1px solid #cbd5e1; border-radius:4px; padding:2px 6px; margin:2px 4px 2px 0; font-family:monospace; font-size:10px; color:#0f172a;">'
            f'{html_lib.escape(str(item.get("ip")))} <strong>({item.get("failed_count")}x)</strong></span>'
            for item in t_ips[:5]
        )
        top_ip_html = f'<div style="margin-top:8px; font-size:11px; color:#475569;"><strong>Top Suspicious IPs:</strong> {ip_badges}</div>'

    threat_section_html = f"""
      <table width="100%" cellpadding="0" cellspacing="0" style="border-collapse: collapse;">
        <tr>
          <td width="25%" style="padding: 3px;">
            <div style="background-color: #fef2f2; border: 1px solid #fecaca; border-radius: 6px; padding: 8px; text-align: center;">
              <div style="font-size: 16px; font-weight: 800; color: #dc2626;">{t_crit}</div>
              <div style="font-size: 10px; font-weight: 700; color: #991b1b;">CRITICAL</div>
            </div>
          </td>
          <td width="25%" style="padding: 3px;">
            <div style="background-color: #fff7ed; border: 1px solid #fed7aa; border-radius: 6px; padding: 8px; text-align: center;">
              <div style="font-size: 16px; font-weight: 800; color: #c2410c;">{t_high}</div>
              <div style="font-size: 10px; font-weight: 700; color: #9a3412;">HIGH</div>
            </div>
          </td>
          <td width="25%" style="padding: 3px;">
            <div style="background-color: #fefce8; border: 1px solid #fef08a; border-radius: 6px; padding: 8px; text-align: center;">
              <div style="font-size: 16px; font-weight: 800; color: #a16207;">{t_fail}</div>
              <div style="font-size: 10px; font-weight: 700; color: #854d0e;">Login พลาด (4625)</div>
            </div>
          </td>
          <td width="25%" style="padding: 3px;">
            <div style="background-color: #f1f5f9; border: 1px solid #cbd5e1; border-radius: 6px; padding: 8px; text-align: center;">
              <div style="font-size: 16px; font-weight: 800; color: #334155;">{t_lock}</div>
              <div style="font-size: 10px; font-weight: 700; color: #475569;">ล็อก/บอท (4740)</div>
            </div>
          </td>
        </tr>
      </table>
      {top_ip_html}
      {threat_detail_html}
    """

    html = f"""
    <!DOCTYPE html>
    <html lang="th">
    <head>
      <meta charset="utf-8">
      <meta name="viewport" content="width=device-width, initial-scale=1.0">
      <title>Central IAM Daily Security Digest</title>
    </head>
    <body style="margin: 0; padding: 0; background-color: #f8fafc; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; color: #1e293b;">
      <table width="100%" cellpadding="0" cellspacing="0" style="background-color: #f8fafc; padding: 24px 0;">
        <tr>
          <td align="center">
            <table width="640" cellpadding="0" cellspacing="0" style="background-color: #ffffff; border-radius: 12px; overflow: hidden; box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05), 0 2px 4px -1px rgba(0, 0, 0, 0.03); max-width: 640px; border: 1px solid #e2e8f0;">
              
              <!-- HEADER -->
              <tr>
                <td style="background: linear-gradient(135deg, #0b1329 0%, #1e293b 100%); padding: 24px 28px; text-align: left;">
                  <table width="100%" cellpadding="0" cellspacing="0">
                    <tr>
                      <td>
                        <span style="font-size: 11px; font-weight: 700; color: #38bdf8; text-transform: uppercase; letter-spacing: 1.5px; display: block; margin-bottom: 4px;">
                          WINDOW ASIA PUBLIC COMPANY LIMITED
                        </span>
                        <h1 style="margin: 0; font-size: 20px; font-weight: 800; color: #ffffff; letter-spacing: -0.5px;">
                          Central IAM • Daily Security & Identity Digest
                        </h1>
                        <p style="margin: 4px 0 0 0; font-size: 13px; color: #94a3b8;">
                          รายงานสรุปสถานะความมั่นคงปลอดภัยประจำวันที่ {metrics['report_date_thai']} เวลา {metrics['report_time_thai']}
                        </p>
                      </td>
                    </tr>
                  </table>
                </td>
              </tr>

              <!-- OVERALL STATUS BANNER -->
              <tr>
                <td style="padding: 20px 28px 12px 28px;">
                  <div style="background-color: {metrics['risk_color']}15; border-left: 4px solid {metrics['risk_color']}; padding: 14px 18px; border-radius: 6px;">
                    <span style="font-size: 14px; font-weight: 800; color: {metrics['risk_color']}; display: block;">
                      {metrics['risk_label']}
                    </span>
                    <span style="font-size: 12px; color: #475569; display: block; margin-top: 4px;">
                      สรุปผลการทำงานของระบบพิสูจน์ตัวตนกลาง สิทธิ์ของพนักงาน และระบบลูกข่ายทั้งหมด
                    </span>
                  </div>
                </td>
              </tr>

              <!-- KPI TILES (4 CARDS) -->
              <tr>
                <td style="padding: 8px 28px 16px 28px;">
                  <table width="100%" cellpadding="0" cellspacing="0">
                    <tr>
                      <td width="25%" style="padding-right: 6px;">
                        <div style="background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 12px; text-align: center;">
                          <div style="font-size: 22px; font-weight: 800; color: #0284c7;">{kpi['total_identities']}</div>
                          <div style="font-size: 11px; color: #64748b; font-weight: 600; margin-top: 2px;">ตัวตนทั้งหมด</div>
                        </div>
                      </td>
                      <td width="25%" style="padding: 0 3px;">
                        <div style="background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 12px; text-align: center;">
                          <div style="font-size: 22px; font-weight: 800; color: #16a34a;">{kpi['active_ad']}</div>
                          <div style="font-size: 11px; color: #64748b; font-weight: 600; margin-top: 2px;">Active ใน AD</div>
                        </div>
                      </td>
                      <td width="25%" style="padding: 0 3px;">
                        <div style="background-color: {'#fee2e2' if kpi['ghost_accounts_count'] > 0 else '#f8fafc'}; border: 1px solid {'#fca5a5' if kpi['ghost_accounts_count'] > 0 else '#e2e8f0'}; border-radius: 8px; padding: 12px; text-align: center;">
                          <div style="font-size: 22px; font-weight: 800; color: {'#dc2626' if kpi['ghost_accounts_count'] > 0 else '#64748b'};">{kpi['ghost_accounts_count']}</div>
                          <div style="font-size: 11px; color: {'#991b1b' if kpi['ghost_accounts_count'] > 0 else '#64748b'}; font-weight: 600; margin-top: 2px;">บัญชีผีตกค้าง</div>
                        </div>
                      </td>
                      <td width="25%" style="padding-left: 6px;">
                        <div style="background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 12px; text-align: center;">
                          <div style="font-size: 22px; font-weight: 800; color: #475569;">{kpi['connected_apps_online']}/{kpi['connected_apps_total']}</div>
                          <div style="font-size: 11px; color: #64748b; font-weight: 600; margin-top: 2px;">ระบบลูกออนไลน์</div>
                        </div>
                      </td>
                    </tr>
                  </table>
                </td>
              </tr>

              <!-- SECTION: GHOST ACCOUNTS ALERT -->
              <tr>
                <td style="padding: 12px 28px;">
                  <h3 style="margin: 0 0 10px 0; font-size: 14px; font-weight: 700; color: #0f172a; text-transform: uppercase; letter-spacing: 0.5px;">
                    ⚠️ การตรวจสอบบัญชีผีตกค้าง (Ghost Accounts / Discrepancies)
                  </h3>
                  <div style="border: 1px solid #e2e8f0; border-radius: 8px; overflow: hidden;">
                    <table width="100%" cellpadding="0" cellspacing="0" style="font-size: 12px; text-align: left; border-collapse: collapse;">
                      <thead>
                        <tr style="background-color: #f1f5f9; color: #475569; border-bottom: 1px solid #e2e8f0;">
                          <th style="padding: 8px 12px; font-weight: 700;">Username</th>
                          <th style="padding: 8px 12px; font-weight: 700;">ชื่อ-นามสกุล</th>
                          <th style="padding: 8px 12px; font-weight: 700;">แผนก</th>
                          <th style="padding: 8px 12px; font-weight: 700;">ระบบที่ยังค้างสิทธิ์</th>
                        </tr>
                      </thead>
                      <tbody>
                        {ghost_rows}
                      </tbody>
                    </table>
                  </div>
                </td>
              </tr>

              <!-- SECTION: SPOKE APPS & SYNC SUMMARY -->
              <tr>
                <td style="padding: 12px 28px;">
                  <h3 style="margin: 0 0 10px 0; font-size: 14px; font-weight: 700; color: #0f172a; text-transform: uppercase; letter-spacing: 0.5px;">
                    🏢 ความพร้อมระบบลูกข่าย & สรุปการซิงก์รอบ 04:00 น.
                  </h3>
                  <div style="background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 12px; margin-bottom: 12px; font-size: 12px;">
                    <div style="color: #1e293b; font-weight: 600;">ผลการซิงก์รอบ 04:00 น.: <span style="font-weight: normal; color: #475569;">{daily_sync['summary']}</span></div>
                    <div style="color: #64748b; margin-top: 4px;">
                      Active Directory Gateway Cluster:
                      <span style="font-weight: 700; color: {'#16a34a' if ad_gw.get('all_online', ad_gw['is_online']) else ('#d97706' if ad_gw['is_online'] else '#dc2626')};">
                        {html_lib.escape(str(ad_gw.get('cluster_status') or ('ONLINE' if ad_gw['is_online'] else 'OFFLINE')))}
                        ({ad_gw.get('online_count', 1 if ad_gw['is_online'] else 0)}/{ad_gw.get('total_count', 1)})
                      </span>
                      ({ad_gw['latency_ms']} ms)
                    </div>
                    {"".join(
                        f'<div style="color: #475569; margin-top: 2px; font-size: 11px; padding-left: 8px;">'
                        f'{"🟢 ONLINE" if s.get("is_online") else "🔴 OFFLINE"} '
                        f'<strong>{html_lib.escape(str(s.get("short_label") or f"AD{i+1}"))}</strong> '
                        f'({html_lib.escape(str(s.get("role_label") or ("PRIMARY" if i == 0 else f"FAILOVER #{i}")))}): '
                        f'<code style="background:#e2e8f0; padding:1px 4px; border-radius:3px;">{html_lib.escape(str(s.get("url") or "-"))}</code> '
                        f'({s.get("latency_ms", 0)} ms)'
                        f'</div>'
                        for i, s in enumerate(ad_gw.get("servers") or [])
                    )}
                    <div style="color: #475569; margin-top: 4px;">{fw_summary_html}</div>
                  </div>
                  <div style="border: 1px solid #e2e8f0; border-radius: 8px; overflow: hidden;">
                    <table width="100%" cellpadding="0" cellspacing="0" style="font-size: 12px; text-align: left; border-collapse: collapse;">
                      <thead>
                        <tr style="background-color: #f1f5f9; color: #475569; border-bottom: 1px solid #e2e8f0;">
                          <th style="padding: 8px 10px; font-weight: 700;">ระบบงาน (Spoke)</th>
                          <th style="padding: 8px 10px; font-weight: 700;">รูปแบบ</th>
                          <th style="padding: 8px 10px; font-weight: 700;">Framework</th>
                          <th style="padding: 8px 10px; font-weight: 700;">สถานะ</th>
                          <th style="padding: 8px 10px; font-weight: 700;">SSO Status</th>
                        </tr>
                      </thead>
                      <tbody>
                        {spoke_rows}
                      </tbody>
                    </table>
                  </div>
                </td>
              </tr>

              <!-- SECTION: PAST 24 HOURS SECURITY AUDIT -->
              <tr>
                <td style="padding: 12px 28px 16px 28px;">
                  <h3 style="margin: 0 0 10px 0; font-size: 14px; font-weight: 700; color: #0f172a; text-transform: uppercase; letter-spacing: 0.5px;">
                    📋 การตัดสิทธิ์พนักงาน & ความเคลื่อนไหว 24 ชม.
                  </h3>
                  <div style="background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 14px;">
                    {offboard_text}
                  </div>
                </td>
              </tr>

              <!-- SECTION: SUSPICIOUS LOG PATTERNS & THREAT SUMMARY -->
              <tr>
                <td style="padding: 4px 28px 20px 28px;">
                  <h3 style="margin: 0 0 10px 0; font-size: 14px; font-weight: 700; color: #0f172a; text-transform: uppercase; letter-spacing: 0.5px;">
                    🛡️ เหตุการณ์ความมั่นคงปลอดภัย &amp; พฤติกรรมต้องสงสัย (CIAM + Spokes)
                  </h3>
                  <div style="background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 14px;">
                    {threat_section_html}
                  </div>
                </td>
              </tr>

              {humansoft_section_html}

              {file_share_section_html}

              <!-- CALL TO ACTION BUTTON -->
              <tr>
                <td style="padding: 10px 28px 28px 28px; text-align: center;">
                  <a href="https://ciam.windowasia.com" target="_blank" style="display: inline-block; background-color: #0284c7; color: #ffffff; text-decoration: none; font-weight: 700; font-size: 13px; padding: 12px 28px; border-radius: 8px; box-shadow: 0 2px 4px rgba(2, 132, 199, 0.25);">
                    🛡️ เปิดเข้าสู่ Central IAM Console
                  </a>
                </td>
              </tr>

              <!-- FOOTER -->
              <tr>
                <td style="background-color: #f8fafc; border-top: 1px solid #e2e8f0; padding: 20px 28px; text-align: center; font-size: 11px; color: #94a3b8; line-height: 1.6;">
                  ระบบรายงานนี้ถูกสร้างขึ้นโดยอัตโนมัติจากเซิร์ฟเวอร์ Window Asia Central IAM<br>
                  เพื่อให้สอดคล้องกับมาตรฐานความมั่นคงปลอดภัย ISO 27001 และนโยบายการควบคุมสิทธิ์พนักงาน<br>
                  © 2026 Window Asia Public Company Limited. All rights reserved.
                </td>
              </tr>

            </table>
          </td>
        </tr>
      </table>
    </body>
    </html>
    """
    return html


def _send_smtp_sync(
    smtp_host: str,
    smtp_port: int,
    smtp_user: str,
    smtp_password: str,
    use_tls: bool,
    from_email: str,
    recipients: List[str],
    subject: str,
    html_content: str,
    text_content: str
) -> Tuple[bool, str]:
    """Synchronous SMTP worker function intended to be run in asyncio.to_thread."""
    server = None
    try:
        # Sanitize and extract envelope return-path sender (RFC 5321)
        realname, parsed_addr = parseaddr(from_email)
        clean_from_addr = sanitize_email_address(parsed_addr)
        if clean_from_addr and not is_deliverable_email_domain(clean_from_addr):
            return False, f"Invalid or non-routable sender email domain: {clean_from_addr}"
        clean_user = sanitize_email_address(smtp_user)
        if clean_user and not is_deliverable_email_domain(clean_user):
            clean_user = None
        envelope_from = clean_from_addr or clean_user or "ciam-alert@windowasia.com"

        # Sanitize recipient email addresses strictly to pure ASCII & deliverable domains
        clean_recipients: List[str] = []
        for r in recipients:
            c = sanitize_email_address(r)
            if c and is_deliverable_email_domain(c) and c not in clean_recipients:
                clean_recipients.append(c)

        if not clean_recipients:
            return False, "No valid recipient email address found"

        # Sanitize Gmail 16-character app passwords that might have spaces
        if "gmail.com" in smtp_host.lower() and len(smtp_password.replace(" ", "")) == 16:
            smtp_password = smtp_password.replace(" ", "")

        msg = MIMEMultipart("alternative")
        msg["Subject"] = Header(subject, "utf-8")
        if realname:
            msg["From"] = formataddr((str(Header(realname, "utf-8")), envelope_from))
        else:
            msg["From"] = envelope_from
        msg["To"] = ", ".join(clean_recipients)

        part_text = MIMEText(text_content, "plain", "utf-8")
        part_html = MIMEText(html_content, "html", "utf-8")
        msg.attach(part_text)
        msg.attach(part_html)

        if smtp_port == 465:
            server = smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=20)
        else:
            server = smtplib.SMTP(smtp_host, smtp_port, timeout=20)
            server.ehlo()
            if use_tls:
                server.starttls()
                server.ehlo()

        if smtp_user and smtp_password:
            server.login(smtp_user, smtp_password)

        # Send as bytes to avoid smtplib ascii encoding pitfalls with unicode strings
        server.sendmail(envelope_from, clean_recipients, msg.as_bytes())
        return True, "Email sent successfully"
    except Exception as exc:
        err_msg = str(exc)
        logger.error("SMTP transmission error: %s", err_msg)
        return False, err_msg
    finally:
        if server:
            try:
                server.quit()
            except Exception:
                try:
                    server.close()
                except Exception:
                    pass


def _record_digest_audit_and_setting(
    db: Session,
    actor: str,
    target: str,
    success: bool,
    summary: str,
    details: Dict[str, Any],
    now_iso: str,
    now_bkk: datetime,
    error_msg: Optional[str] = None
) -> None:
    """Safely commit audit log and update schedule settings with rollback resilience."""
    try:
        # Slices to ensure VARCHAR bounds are never violated in PostgreSQL
        safe_actor = (actor or "SYSTEM")[:95]
        safe_target = (target or "GENERAL")[:95]
        safe_reason = summary[:450] if summary else ""

        # 1. Audit Log
        audit_entry = IamAuditLog(
            actor_username=safe_actor,
            action_type="DAILY_EMAIL_DIGEST",
            target_username=safe_target,
            affected_app_code="CIAM_MAILER",
            execution_mode="SCHEDULED_OR_MANUAL",
            ip_address="127.0.0.1 (SYSTEM)",
            reason=safe_reason,
            details=json.dumps(details, ensure_ascii=False),
            status="SUCCESS" if success else "FAILED"
        )
        db.add(audit_entry)

        # 2. SystemSetting
        is_scheduled_run = (actor or "").startswith("AUTO_SCHEDULED") or "Auto-Scheduler" in (actor or "")
        setting = db.query(SystemSetting).filter_by(setting_key="daily_email_digest_schedule").first()
        if not setting:
            val = DEFAULT_DIGEST_CONFIG.copy()
            val["last_run_at"] = now_iso
            val["last_status"] = "SUCCESS" if success else "FAILED"
            val["last_summary"] = safe_reason
            val["last_error"] = error_msg
            val["last_run_date"] = now_bkk.strftime("%Y-%m-%d")
            if is_scheduled_run:
                val["last_scheduled_date"] = now_bkk.strftime("%Y-%m-%d")
            setting = SystemSetting(
                setting_key="daily_email_digest_schedule",
                setting_value=val,
                description="Daily Security and Identity Digest Email Notification schedule and SMTP configuration"
            )
            db.add(setting)
        else:
            val = dict(setting.setting_value) if setting.setting_value else {}
            val["last_run_at"] = now_iso
            val["last_status"] = "SUCCESS" if success else "FAILED"
            val["last_summary"] = safe_reason
            val["last_error"] = error_msg
            val["last_run_date"] = now_bkk.strftime("%Y-%m-%d")
            if is_scheduled_run:
                val["last_scheduled_date"] = now_bkk.strftime("%Y-%m-%d")
            setting.setting_value = val
            flag_modified(setting, "setting_value")

        db.commit()
    except Exception as exc:
        db.rollback()
        logger.error("Failed to persist digest audit log or settings: %s", exc)
        raise


async def send_daily_digest_email(
    db: Session,
    triggered_by: str = "MANUAL_TEST",
    custom_recipients: Optional[List[str]] = None,
    include_admins: Optional[bool] = None
) -> Dict[str, Any]:
    """
    Collect metrics, compose HTML email, and transmit via configured SMTP.
    Records comprehensive audit logs in IamAuditLog and updates SystemSetting status.
    """
    now_bkk = get_bangkok_now()
    now_iso = now_bkk.isoformat()
    clean_actor = str(triggered_by)[:95]

    try:
        config = get_daily_digest_config(db, mask_password=False)
        smtp_host = config.get("smtp_host", "smtp.office365.com").strip()
        smtp_port = int(config.get("smtp_port", 587))
        smtp_user = config.get("smtp_user", "").strip()
        smtp_password = config.get("smtp_password", "").strip()
        use_tls = bool(config.get("use_tls", True))
        from_email = config.get("from_email", "Window Asia Central IAM <ciam-alert@windowasia.com>").strip()

        # Validate sender emails against non-routable domains and disabled accounts
        parsed_from_addr = sanitize_email_address(parseaddr(from_email)[1])
        parsed_smtp_user = sanitize_email_address(smtp_user)
        for sender_label, sender_addr in (("อีเมลผู้ส่ง (From)", parsed_from_addr), ("บัญชี SMTP User", parsed_smtp_user)):
            if sender_addr:
                if not is_deliverable_email_domain(sender_addr):
                    err_msg = f"ไม่สามารถส่งอีเมลได้ เนื่องจาก{sender_label} ({sender_addr}) ใช้โดเมนที่ไม่มีอยู่จริง"
                    try:
                        _record_digest_audit_and_setting(
                            db=db,
                            actor=clean_actor,
                            target="INVALID_SENDER",
                            success=False,
                            summary=err_msg,
                            details={"error": err_msg, "sender": sender_addr, "triggered_by": clean_actor},
                            now_iso=now_iso,
                            now_bkk=now_bkk,
                            error_msg=err_msg
                        )
                    except Exception:
                        pass
                    return {
                        "success": False,
                        "error": err_msg,
                        "recipients_count": 0,
                        "recipients": [],
                        "skipped_recipients": [],
                        "timestamp": now_iso
                    }
                sender_disabled, sender_reason = is_email_account_disabled(db, sender_addr)
                if sender_disabled:
                    err_msg = f"ไม่สามารถส่งอีเมลได้ เนื่องจาก{sender_label} ({sender_addr}) ถูกปิดการใช้งาน: {sender_reason}"
                    try:
                        _record_digest_audit_and_setting(
                            db=db,
                            actor=clean_actor,
                            target="DISABLED_SENDER",
                            success=False,
                            summary=err_msg[:400],
                            details={"error": err_msg, "sender": sender_addr, "reason": sender_reason, "triggered_by": clean_actor},
                            now_iso=now_iso,
                            now_bkk=now_bkk,
                            error_msg=err_msg
                        )
                    except Exception:
                        pass
                    return {
                        "success": False,
                        "error": err_msg,
                        "recipients_count": 0,
                        "recipients": [],
                        "skipped_recipients": [],
                        "timestamp": now_iso
                    }

        # Build candidate recipients list
        raw_list = custom_recipients if custom_recipients is not None else config.get("recipients", [])
        if isinstance(raw_list, str):
            candidate_items: List[str] = [x.strip() for x in raw_list.replace(";", ",").split(",") if x.strip()]
        elif isinstance(raw_list, list):
            candidate_items = [str(x).strip() for x in raw_list if str(x or "").strip()]
        else:
            candidate_items = []

        skipped_admins: List[Dict[str, str]] = []
        seen_skipped_admin_emails: set = set()

        # Add AdminUsers with email if enabled (strictly real admin roles + active identity)
        # When custom_recipients is provided (e.g. manual test send), default to sending ONLY to custom_recipients
        should_include_admins = (
            include_admins if include_admins is not None
            else (config.get("notify_admins_enabled", True) if custom_recipients is None else False)
        )
        if should_include_admins:
            admins = (
                db.query(AdminUser)
                .filter(
                    AdminUser.is_active == True,
                    AdminUser.role.in_(list(ADMIN_NOTIFICATION_ROLES)),
                    AdminUser.email != None,
                )
                .all()
            )
            for a in admins:
                clean_admin_em = sanitize_email_address(a.email)
                if not clean_admin_em:
                    continue
                if (a.username or "").strip().lower() not in {"admin", "superadmin"}:
                    linked_ident = (
                        db.query(MasterIdentity)
                        .filter(func.lower(MasterIdentity.username) == (a.username or "").strip().lower())
                        .first()
                    )
                    if linked_ident:
                        ident_active, ident_reason = is_identity_effectively_active(db, linked_ident)
                        if not ident_active:
                            if clean_admin_em not in seen_skipped_admin_emails:
                                seen_skipped_admin_emails.add(clean_admin_em)
                                skipped_admins.append({
                                    "email": clean_admin_em,
                                    "reason": ident_reason or f"บัญชี '{a.username}' ถูกปิดใช้งาน",
                                })
                            continue
                candidate_items.append(clean_admin_em)

        recipients, filtered_skipped = filter_deliverable_active_recipients(db, candidate_items)
        skipped_recipients: List[Dict[str, str]] = list(skipped_admins)
        seen_all_skipped = {item["email"] for item in skipped_recipients}
        for s_item in filtered_skipped:
            if s_item["email"] not in seen_all_skipped:
                seen_all_skipped.add(s_item["email"])
                skipped_recipients.append(s_item)

        if skipped_recipients:
            logger.info("Daily Digest excluded %d disabled/non-routable recipient(s): %s", len(skipped_recipients), skipped_recipients)

        # Prepare target_username display string (STRICTLY <= 95 chars for PostgreSQL VARCHAR(100))
        if not recipients:
            target_display = "NO_RECIPIENT"
        elif len(recipients) == 1:
            target_display = recipients[0][:95]
        else:
            extra = len(recipients) - 1
            target_display = f"{recipients[0]} (+{extra} recipients)"
            if len(target_display) > 95:
                target_display = target_display[:92] + "..."

        # Pre-validation
        if not smtp_host:
            err_msg = "SMTP Host ยังไม่ได้กำหนด โปรดระบุในหน้าตั้งค่า"
            try:
                _record_digest_audit_and_setting(
                    db=db,
                    actor=clean_actor,
                    target=target_display,
                    success=False,
                    summary=err_msg,
                    details={"error": err_msg, "recipients": recipients, "skipped_recipients": skipped_recipients, "triggered_by": clean_actor},
                    now_iso=now_iso,
                    now_bkk=now_bkk,
                    error_msg=err_msg
                )
            except Exception:
                pass
            return {
                "success": False,
                "error": err_msg,
                "recipients_count": len(recipients),
                "recipients": recipients,
                "skipped_recipients": skipped_recipients,
                "timestamp": now_iso
            }

        if not recipients:
            if skipped_recipients:
                err_msg = f"ไม่พบอีเมลผู้รับที่ใช้งานได้ (คัดออก {len(skipped_recipients)} รายการเนื่องจากบัญชีถูกปิดใช้งานหรือโดเมนไม่ถูกต้อง)"
            else:
                err_msg = "ไม่พบอีเมลผู้รับ โปรดระบุอีเมลผู้รับอย่างน้อย 1 รายการ"
            try:
                _record_digest_audit_and_setting(
                    db=db,
                    actor=clean_actor,
                    target=target_display,
                    success=False,
                    summary=err_msg[:400],
                    details={"error": err_msg, "recipients": [], "skipped_recipients": skipped_recipients, "triggered_by": clean_actor},
                    now_iso=now_iso,
                    now_bkk=now_bkk,
                    error_msg=err_msg
                )
            except Exception:
                pass
            return {
                "success": False,
                "error": err_msg,
                "recipients_count": 0,
                "recipients": [],
                "skipped_recipients": skipped_recipients,
                "timestamp": now_iso
            }

        # Collect metrics & render HTML
        metrics = await collect_daily_digest_metrics(db)
        html_content = render_daily_digest_html(metrics)

        risk_label = metrics["risk_level"]
        ghost_count = metrics["kpi"]["ghost_accounts_count"]
        subject = f"[{risk_label}] Central IAM Daily Security Digest • {metrics['report_date_thai']} (พบ {ghost_count} บัญชีผี)"

        # Dispatch hybrid PWA Web Push summary for Admins (best-effort)
        try:
            from app.services.web_push_service import dispatch_admin_web_push

            wp_url = "/directory?ghostOnly=true" if ghost_count > 0 else "/"
            wp_title = (
                f"⚠️ Daily Security Digest: พบ {ghost_count} บัญชีผีตกค้าง"
                if ghost_count > 0
                else "✅ Daily Security Digest: ไม่พบบัญชีผีตกค้าง"
            )
            wp_body = (
                f"ตัวตนทั้งหมด {metrics['kpi']['total_identities']} | "
                f"Active AD {metrics['kpi']['active_ad']} | "
                f"ระบบลูกออนไลน์ {metrics['kpi']['connected_apps_online']}/{metrics['kpi']['connected_apps_total']}"
            )
            await dispatch_admin_web_push(
                db=db,
                title=wp_title,
                body=wp_body,
                url=wp_url,
                category="GHOST_DIGEST",
                severity="warning" if ghost_count > 0 else "info",
                urgency="high",
                persist_inbox=True,
                event_flag="notify_on_daily_digest",
            )
        except Exception as wp_err:
            logger.debug("Web Push daily digest dispatch skipped: %s", wp_err)

        p24 = metrics.get("past_24h_activity", {})
        fw_lines = []
        for app_item in metrics.get("connected_apps", []):
            if app_item.get("framework_status") == "DIRECT_INFRA" or app_item.get("is_direct_infra"):
                fw_txt = "Native Infra"
            elif app_item.get("spoke_framework_version"):
                fw_txt = f"v{app_item['spoke_framework_version']}"
            else:
                fw_txt = "ยังไม่ระบุ"
            fw_lines.append(
                f"  - {app_item.get('app_name')} ({app_item.get('app_code')}): {fw_txt} [{app_item.get('health_status', 'UNKNOWN')}]"
            )
        fw_section = "\n".join(fw_lines) if fw_lines else "  (ไม่มีระบบเชื่อมต่อ)"
        ad_gw_m = metrics.get("ad_gateway", {})
        ad_gw_servers = ad_gw_m.get("servers") or []
        ad_gw_lines = [
            f"  - {s.get('short_label', f'AD{i+1}')} ({s.get('role_label', 'NODE')}): "
            f"{'ONLINE' if s.get('is_online') else 'OFFLINE'} | {s.get('url', '-')} ({s.get('latency_ms', 0)} ms)"
            for i, s in enumerate(ad_gw_servers)
        ]
        ad_gw_section = "\n".join(ad_gw_lines) if ad_gw_lines else f"  - AD Gateway: {'ONLINE' if ad_gw_m.get('is_online') else 'OFFLINE'} ({ad_gw_m.get('latency_ms', 0)} ms)"
        threats_m = metrics.get("security_threats") or {}
        t_ip_lines = ", ".join(
            f"{item.get('ip')} ({item.get('failed_count')}x)"
            for item in (threats_m.get("top_suspicious_ips") or [])[:5]
        ) or "-"
        hs_m = metrics.get("humansoft_sync")
        hs_text_line = ""
        if hs_m and hs_m.get("enabled"):
            hc = hs_m.get("counts") or {}
            hs_text_line = (
                f"HumanSoft Shadow Sync ({hs_m.get('last_run_status', 'IDLE')}): "
                f"รอตรวจปิดสิทธิ์={hc.get('pending_disable', 0)} | พนักงานใหม่={hc.get('new_hire', 0)} | Re-hire={hc.get('rehire_conflict', 0)}\n"
            )
        fs_m = metrics.get("file_share_sync")
        fs_text_line = ""
        if fs_m:
            fs_m_root = fs_m.get("root_path", r"\\wa-files")
            fs_text_line = (
                f"File Share ({fs_m_root}) 24 ชม.: "
                f"เพิ่ม +{fs_m.get('granted_24h', 0)} | ถอดถอน {fs_m.get('revoked_24h', 0)} | "
                f"เปลี่ยนระดับ {fs_m.get('level_changed_24h', 0)} | สิทธิ์ค้างเสี่ยง {fs_m.get('stale_risk_count', 0)}\n"
            )
        text_fallback = (
            f"Central IAM Daily Security Digest - {metrics['report_date_thai']}\n"
            f"สถานะ: {metrics['risk_label']}\n"
            f"ตัวตนทั้งหมด: {metrics['kpi']['total_identities']} | Active AD: {metrics['kpi']['active_ad']} | บัญชีผี: {ghost_count} (HR-Ghost: {metrics['kpi'].get('hr_ghost_accounts_count', 0)})\n"
            f"ความเคลื่อนไหว 24 ชม.: สร้างใหม่ {p24.get('created_count', 0)} | ปิดใช้งาน/ลาออก {p24.get('disabled_count', 0)} | เปิดใช้งานคืน {p24.get('enabled_count', 0)} | ควบคุมสิทธิ์ {p24.get('governance_count', 0)}\n"
            f"ภัยคุกคาม/พฤติกรรมต้องสงสัย 24 ชม.: CRITICAL={threats_m.get('critical_count', 0)} | HIGH={threats_m.get('high_count', 0)} | Login พลาด (4625)={threats_m.get('failed_logins_24h', 0)} | ล็อก/บอท (4740)={threats_m.get('lockouts_bot_24h', 0)}\n"
            f"Top Suspicious IPs: {t_ip_lines}\n"
            f"{hs_text_line}"
            f"{fs_text_line}"
            f"AD Gateway Cluster ({ad_gw_m.get('online_count', 1 if ad_gw_m.get('is_online') else 0)}/{ad_gw_m.get('total_count', 1)}):\n"
            f"{ad_gw_section}\n"
            f"ระบบลูกออนไลน์: {metrics['kpi']['connected_apps_online']}/{metrics['kpi']['connected_apps_total']}\n"
            f"มาตรฐาน Spoke Framework ล่าสุด: v{metrics.get('latest_framework_version', CURRENT_SPOKE_FRAMEWORK_VERSION)}\n"
            f"{fw_section}\n"
            f"เข้าใช้งานคอนโซล: https://ciam.windowasia.com\n"
        )

        # Transmit via thread pool
        success, message = await asyncio.to_thread(
            _send_smtp_sync,
            smtp_host=smtp_host,
            smtp_port=smtp_port,
            smtp_user=smtp_user,
            smtp_password=smtp_password,
            use_tls=use_tls,
            from_email=from_email,
            recipients=recipients,
            subject=subject,
            html_content=html_content,
            text_content=text_fallback
        )

        summary_text = (
            f"ส่ง Daily Digest ไปยัง {len(recipients)} ผู้รับสำเร็จ"
            if success else
            f"ส่ง Daily Digest ล้มเหลว: {message}"
        )
        if len(summary_text) > 400:
            summary_text = summary_text[:395] + "..."

        _record_digest_audit_and_setting(
            db=db,
            actor=clean_actor,
            target=target_display,
            success=success,
            summary=summary_text,
            details={
                "success": success,
                "recipients_count": len(recipients),
                "recipients": recipients,
                "skipped_recipients": skipped_recipients,
                "smtp_host": smtp_host,
                "risk_level": metrics["risk_level"],
                "ghost_count": ghost_count,
                "message": message,
                "triggered_by": clean_actor
            },
            now_iso=now_iso,
            now_bkk=now_bkk,
            error_msg=None if success else message
        )

        return {
            "success": success,
            "message": summary_text,
            "recipients_count": len(recipients),
            "recipients": recipients,
            "skipped_recipients": skipped_recipients,
            "risk_level": metrics["risk_level"],
            "ghost_accounts_count": ghost_count,
            "timestamp": now_iso,
            "error": None if success else message
        }

    except Exception as exc:
        logger.exception("Unexpected error in send_daily_digest_email: %s", exc)
        err_msg = f"เกิดข้อผิดพลาดในการประมวลผล Daily Digest: {str(exc)}"
        try:
            db.rollback()
            _record_digest_audit_and_setting(
                db=db,
                actor=clean_actor,
                target="SYSTEM_ERROR",
                success=False,
                summary=err_msg[:400],
                details={"error": str(exc), "trace": "unexpected_exception"},
                now_iso=now_iso,
                now_bkk=now_bkk,
                error_msg=str(exc)
            )
        except Exception as inner_e:
            logger.error("Failed to write fallback audit log: %s", inner_e)
            try:
                db.rollback()
            except Exception:
                pass

        return {
            "success": False,
            "error": str(exc),
            "message": err_msg,
            "recipients_count": 0,
            "recipients": [],
            "timestamp": now_iso
        }
