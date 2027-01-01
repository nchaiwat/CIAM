import asyncio
import json
import logging
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from app.core.database import SessionLocal
from app.models.setting import SystemSetting
from app.models.application import ConnectedApplication
from app.models.identity import MasterIdentity
from app.models.mapping import AppAccountMapping
from app.models.audit import IamAuditLog
from app.models.user import AdminUser
from app.connectors.factory import get_connector_for_app

logger = logging.getLogger("ciam.scheduler")

# Bangkok timezone offset (UTC+7)
BANGKOK_TZ = timezone(timedelta(hours=7))

DEFAULT_SCHEDULE = {
    "enabled": True,
    "time": "04:00",
    "timezone": "Asia/Bangkok",
    "last_run_at": None,
    "last_status": "IDLE",
    "last_summary": None,
    "last_run_date": None,
}

def get_current_bangkok_time() -> datetime:
    return datetime.now(timezone.utc).astimezone(BANGKOK_TZ)


def _is_within_schedule_window(now_bkk: datetime, target_hm: str, grace_minutes: int = 15) -> bool:
    """Return True if now_bkk is within [target_hm, target_hm + grace_minutes) on the same Bangkok day."""
    try:
        parts = str(target_hm or "").strip().split(":")
        if len(parts) < 2:
            return False
        target_h = int(parts[0])
        target_m = int(parts[1])
        if not (0 <= target_h <= 23 and 0 <= target_m <= 59):
            return False
        target_dt = now_bkk.replace(hour=target_h, minute=target_m, second=0, microsecond=0)
        elapsed = (now_bkk - target_dt).total_seconds()
        return 0 <= elapsed < (grace_minutes * 60)
    except (ValueError, TypeError):
        return False

def get_sync_schedule(db: Session) -> Dict[str, Any]:
    setting = db.query(SystemSetting).filter_by(setting_key="sync_schedule").first()
    if not setting:
        schedule = DEFAULT_SCHEDULE.copy()
    else:
        schedule = {**DEFAULT_SCHEDULE, **setting.setting_value}

    # Calculate next run timestamp
    try:
        now_bkk = get_current_bangkok_time()
        sched_time_parts = schedule.get("time", "04:00").split(":")
        target_h = int(sched_time_parts[0])
        target_m = int(sched_time_parts[1])
        next_run = now_bkk.replace(hour=target_h, minute=target_m, second=0, microsecond=0)
        if next_run <= now_bkk:
            next_run += timedelta(days=1)
        schedule["next_run_at"] = next_run.isoformat()
    except Exception as exc:
        logger.warning("Error calculating next_run_at: %s", exc)
        schedule["next_run_at"] = None

    return schedule

def update_sync_schedule(db: Session, update_data: Dict[str, Any]) -> Dict[str, Any]:
    from sqlalchemy.orm.attributes import flag_modified
    setting = db.query(SystemSetting).filter_by(setting_key="sync_schedule").first()
    current_val = dict(setting.setting_value) if (setting and setting.setting_value) else DEFAULT_SCHEDULE.copy()

    if "enabled" in update_data and update_data["enabled"] is not None:
        current_val["enabled"] = bool(update_data["enabled"])
    if "time" in update_data and update_data["time"]:
        # Validate HH:MM format
        parts = str(update_data["time"]).strip().split(":")
        if len(parts) == 2 and 0 <= int(parts[0]) <= 23 and 0 <= int(parts[1]) <= 59:
            current_val["time"] = f"{int(parts[0]):02d}:{int(parts[1]):02d}"

    if not setting:
        setting = SystemSetting(
            setting_key="sync_schedule",
            setting_value=dict(current_val),
            description="Daily automated synchronization schedule for all connected spoke applications"
        )
        db.add(setting)
    else:
        setting.setting_value = dict(current_val)
        flag_modified(setting, "setting_value")

    db.commit()
    db.refresh(setting)
    return get_sync_schedule(db)

class AdMassDisableBlockedError(RuntimeError):
    """Raised when an AD inventory payload attempts to disable an abnormal share of active AD users."""

    def __init__(self, newly_disabled: int, existing_active: int, ratio: float, message: str):
        super().__init__(message)
        self.newly_disabled = newly_disabled
        self.existing_active = existing_active
        self.ratio = ratio
        self.message = message


def _sync_admin_user_status_from_ad(db: Session, identity: MasterIdentity) -> None:
    """Sync linked non-built-in AdminUser.is_active from Active Directory identity status."""
    uname_clean = (identity.username or "").strip().lower()
    if not uname_clean or uname_clean in {"admin", "superadmin"}:
        return
    if getattr(identity, "exception_type", None) == "LOCAL_ACCOUNT":
        return
    linked_admin = (
        db.query(AdminUser)
        .filter(func.lower(AdminUser.username) == uname_clean)
        .first()
    )
    if not linked_admin:
        return
    if getattr(identity, "hr_status", "ACTIVE") == "RESIGNED":
        if linked_admin.is_active:
            linked_admin.is_active = False
            logger.info("AD Sync: Kept AdminUser '%s' disabled due to HR RESIGNED status", linked_admin.username)
        return
    if identity.is_active_in_ad is False and linked_admin.is_active:
        linked_admin.is_active = False
        logger.info("AD Sync: Deactivated AdminUser '%s' because AD identity is disabled", linked_admin.username)
    elif identity.is_active_in_ad is True and not linked_admin.is_active:
        linked_admin.is_active = True
        logger.info("AD Sync: Restored AdminUser '%s' because AD identity is active", linked_admin.username)


_sync_admin_user_disabled_from_ad = _sync_admin_user_status_from_ad


def _is_shop_username(uname_lower: str) -> bool:
    return (
        uname_lower.startswith("wa-shop")
        or uname_lower.startswith("ws-")
        or "wa_shop" in uname_lower
        or "shop_" in uname_lower
        or (len(uname_lower) > 2 and uname_lower[:2].isdigit() and "-ws" in uname_lower)
    )


def _is_corporate_identity(
    uname: str,
    department: Optional[str] = None,
    email: Optional[str] = None,
    ad_guid: Optional[str] = None,
    employee_id: Optional[str] = None,
    last_login_ad_at: Any = None,
) -> bool:
    u_clean = (uname or "").strip().lower()
    if _is_shop_username(u_clean):
        return False
    dept_low = (department or "").strip().lower()
    corporate_depts = (
        "sale", "sales", "purchasing", "pu", "it", "accounting", "hr",
        "executive", "management", "qa", "warehouse", "m365", "office",
        "general", "administration", "ธุรการ",
    )
    is_corp_dept = any(cd in dept_low for cd in corporate_depts) if dept_low else False
    is_ad_format = len(u_clean.split(".")) == 2 and len(u_clean.split(".")[1]) <= 2 and not u_clean.startswith("test.")
    has_corp_email = bool(email and "@windowasia.com" in email.lower())
    return bool(ad_guid or employee_id or last_login_ad_at or is_corp_dept or is_ad_format or has_corp_email)


def recalculate_all_mapping_discrepancies(db: Session) -> int:
    """
    Recompute last_sync_status across spoke mappings after AD status changes so
    Dashboard ghost KPI and Directory stay 100% consistent regardless of sync order.
    """
    rows = (
        db.query(AppAccountMapping, MasterIdentity, ConnectedApplication)
        .join(MasterIdentity, AppAccountMapping.identity_id == MasterIdentity.id)
        .join(ConnectedApplication, AppAccountMapping.application_id == ConnectedApplication.id)
        .all()
    )
    updated = 0
    for mapping, identity, app in rows:
        if mapping.last_sync_status == "PENDING_PROVISION":
            continue
        is_exception = bool(
            getattr(mapping, "is_approved_exception", False)
            or getattr(identity, "is_approved_exception", False)
        )
        u_clean = (identity.username or "").strip().lower()
        is_shop_acc = _is_shop_username(u_clean)
        is_local = getattr(identity, "exception_type", None) == "LOCAL_ACCOUNT" or u_clean in (
            "pinyada.s", "winmonpan.p", "hermes.n", "test.1"
        )
        is_corp = _is_corporate_identity(
            identity.username,
            department=identity.department,
            email=identity.email,
            ad_guid=identity.ad_guid,
            employee_id=identity.employee_id,
            last_login_ad_at=identity.last_login_ad_at,
        )
        if is_exception:
            target_status = "APPROVED_EXCEPTION"
        elif (
            app.is_active
            and not is_shop_acc
            and not is_local
            and is_corp
            and mapping.is_active_in_app
            and (not identity.is_active_in_ad or getattr(identity, "hr_status", "ACTIVE") == "RESIGNED")
        ):
            target_status = "DISCREPANCY"
        else:
            target_status = "IN_SYNC"

        if mapping.last_sync_status != target_status:
            mapping.last_sync_status = target_status
            updated += 1
    if updated:
        db.flush()
    return updated


def _reconcile_canonical_ad_identities(db: Session) -> None:
    """Consolidate known phonetic AD duplicate pairs and canonical display names."""
    for canon_u, dup_u in [
        ("wachirawoot.b", "wachirawut.b"),
        ("duanghathai.p", "duanghatai.p"),
        ("natcha.s", "nattcha.s"),
    ]:
        canonical_ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == canon_u).first()
        dup_ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == dup_u).first()
        if canonical_ident and dup_ident and canonical_ident.id != dup_ident.id:
            dup_mappings = db.query(AppAccountMapping).filter(AppAccountMapping.identity_id == dup_ident.id).all()
            for dm in dup_mappings:
                dm_low = (dm.app_username or "").strip().lower()
                existing_cm = db.query(AppAccountMapping).filter(
                    AppAccountMapping.identity_id == canonical_ident.id,
                    AppAccountMapping.application_id == dm.application_id,
                    func.lower(AppAccountMapping.app_username) == dm_low,
                ).first()
                if not existing_cm:
                    dm.identity_id = canonical_ident.id
                    dm.last_sync_status = "IN_SYNC" if canonical_ident.is_active_in_ad else "DISCREPANCY"
                else:
                    db.delete(dm)
            db.flush()
            db.delete(dup_ident)
            db.flush()

    natcha_s_i = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == "natcha.s").first()
    if natcha_s_i:
        natcha_s_i.full_name = "Natcha Samrongsap"
        db.flush()
    natcha_r_i = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == "natcha.r").first()
    if natcha_r_i:
        natcha_r_i.full_name = "Natcha Ratsameeruengdet"
        db.flush()


def persist_spoke_inventory(
    app: ConnectedApplication,
    raw_accounts: list,
    db: Session,
    actor_username: str = "System-Scheduler",
    framework_version: Optional[str] = None,
    client_ip: str = "127.0.0.1 (SYSTEM)",
    allow_mass_disable: bool = False,
) -> int:
    """
    Persist account inventory from spoke system into Central IAM database:
    Upserts master identities, app account mappings, and flags discrepancies.
    """
    synced_count = 0
    now = datetime.now(timezone.utc)
    is_ad_item = (app.app_code or "").lower() == "ad"
    had_existing_ad = db.query(MasterIdentity.id).limit(1).count() > 0
    had_existing_app_mappings = (
        db.query(AppAccountMapping.id)
        .filter(AppAccountMapping.application_id == app.id)
        .limit(1)
        .count()
        > 0
    )

    # Deduplicate incoming accounts by username to guard against duplicate entries
    # (e.g. pfSense accounts present in both FreeRADIUS and Local user database)
    seen_batch_usernames = set()
    deduped_accounts = []
    for item in raw_accounts:
        u_raw = (item.get("username") or "").strip()
        if not u_raw:
            continue
        u_lower = u_raw.lower()
        if u_lower in seen_batch_usernames:
            continue
        seen_batch_usernames.add(u_lower)
        deduped_accounts.append(item)

    live_usernames = {
        (item.get("username") or "").strip().lower()
        for item in deduped_accounts
        if (item.get("username") or "").strip()
    }

    # Mass-Disable Safety Circuit Breaker for Active Directory:
    # Prevents a misconfigured AD Agent (e.g. unreadable Enabled/userAccountControl attributes)
    # from wiping is_active_in_ad across the company and spawning hundreds of false ghost accounts.
    if is_ad_item and not allow_mass_disable and deduped_accounts:
        existing_active_ad = {
            (u or "").strip().lower()
            for (u,) in db.query(MasterIdentity.username).filter(MasterIdentity.is_active_in_ad == True).all()
            if (u or "").strip()
        }
        if len(existing_active_ad) >= 15:
            incoming_status_map: Dict[str, Optional[bool]] = {}
            for item in deduped_accounts:
                u_low = (item.get("username") or "").strip().lower()
                if not u_low or _is_shop_username(u_low):
                    continue
                if item.get("status_unknown"):
                    incoming_status_map[u_low] = None
                else:
                    incoming_status_map[u_low] = bool(item.get("is_active", True))

            live_ad_usernames = set(incoming_status_map.keys())
            newly_disabled_users: list = []
            for active_u in existing_active_ad:
                if active_u in incoming_status_map:
                    if incoming_status_map[active_u] is False:
                        newly_disabled_users.append(active_u)
                elif len(live_ad_usernames) >= 5:
                    newly_disabled_users.append(active_u)

            disable_ratio = len(newly_disabled_users) / len(existing_active_ad)
            if len(newly_disabled_users) >= 15 and disable_ratio >= 0.30:
                msg = (
                    f"ระงับการอัปเดตสถานะ AD อัตโนมัติ (Safety Guard): ตรวจพบการเปลี่ยนบัญชี AD เป็นปิดใช้งานพร้อมกันผิดปกติ "
                    f"{len(newly_disabled_users)} จาก {len(existing_active_ad)} บัญชี ({round(disable_ratio * 100, 1)}%) — "
                    f"โปรดตรวจสอบสิทธิ์หรือไฟล์ ciam-extension.js บน AD Gateway ก่อนซิงก์อีกครั้ง"
                )
                logger.error("AD Mass-Disable Circuit Breaker triggered: %s", msg)
                db.add(IamAuditLog(
                    actor_username=actor_username,
                    action_type="AD_SYNC_MASS_DISABLE_BLOCKED",
                    target_username="ACTIVE_DIRECTORY_ALL",
                    affected_app_code="ad",
                    execution_mode="SAFETY_GUARD",
                    ip_address=client_ip,
                    status="FAILED",
                    reason=msg,
                    details=json.dumps({
                        "newly_disabled_count": len(newly_disabled_users),
                        "existing_active_count": len(existing_active_ad),
                        "disable_ratio": round(disable_ratio, 4),
                        "incoming_total": len(deduped_accounts),
                        "sample_users": sorted(newly_disabled_users)[:15],
                    }, ensure_ascii=False),
                ))
                db.commit()
                raise AdMassDisableBlockedError(
                    newly_disabled=len(newly_disabled_users),
                    existing_active=len(existing_active_ad),
                    ratio=disable_ratio,
                    message=msg,
                )

    for item in deduped_accounts:
        uname = (item.get("username") or "").strip()
        if not uname:
            continue

        u_clean = uname.lower()
        is_shop_acc = _is_shop_username(u_clean)

        is_ad_item = app.app_code.lower() == "ad"
        if is_ad_item and is_shop_acc:
            # Branch shop VPN accounts must NEVER be ingested or mapped as Active Directory accounts in Central IAM
            continue

        status_unknown = bool(item.get("status_unknown", False))
        is_active = True if status_unknown else bool(item.get("is_active", True))
        is_corp = _is_corporate_identity(
            uname,
            department=item.get("department"),
            email=item.get("email"),
        )

        # Look for existing identity in AD (Master Identity)
        identity = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == uname.lower()).first()
        if not identity and item.get("email"):
            identity = db.query(MasterIdentity).filter(MasterIdentity.email.ilike(item.get("email").strip())).first()
        if not identity and item.get("full_name") and item.get("full_name").strip() != uname:
            identity = db.query(MasterIdentity).filter(MasterIdentity.full_name.ilike(item.get("full_name").strip())).first()

        # Check phonetic / transliteration aliases for usernames (e.g. wachirawut.b <-> wachirawoot.b, duanghatai.p <-> duanghathai.p)
        if not identity and "." in uname:
            prefix, initial = uname.rsplit(".", 1)
            p_low = prefix.lower()
            alt_prefixes = []
            if "wut" in p_low:
                alt_prefixes.append(p_low.replace("wut", "woot"))
            if "woot" in p_low:
                alt_prefixes.append(p_low.replace("woot", "wut"))
            if "thai" in p_low:
                alt_prefixes.append(p_low.replace("thai", "tai"))
            if "tai" in p_low and "thai" not in p_low:
                alt_prefixes.append(p_low.replace("tai", "thai"))
            if "tt" in p_low:
                alt_prefixes.append(p_low.replace("tt", "t"))
            if "t" in p_low and "tt" not in p_low:
                alt_prefixes.append(p_low.replace("t", "tt"))
            if "ck" in p_low:
                alt_prefixes.append(p_low.replace("ck", "k"))
            if "k" in p_low and "ck" not in p_low:
                alt_prefixes.append(p_low.replace("k", "ck"))
            for ap in alt_prefixes:
                alt_uname = f"{ap}.{initial.lower()}"
                identity = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == alt_uname).first()
                if identity:
                    break

        # Check if this spoke account has already been mapped/merged to an existing MasterIdentity (Preserve Admin Merges)
        if not identity:
            existing_spoke_map = db.query(AppAccountMapping).filter(
                AppAccountMapping.application_id == app.id,
                func.lower(AppAccountMapping.app_username) == uname.lower()
            ).first()
            if existing_spoke_map and existing_spoke_map.identity_id:
                identity = db.query(MasterIdentity).filter_by(id=existing_spoke_map.identity_id).first()

        telegram_val = str(item.get("telegram_id") or item.get("pager") or "").strip() or None

        raw_item_email = (item.get("email") or "").strip() or None
        ad_guid_val = str(
            item.get("ad_guid") or item.get("guid") or item.get("object_guid") or item.get("objectGUID") or ""
        ).strip() or None

        is_m365_item = app.app_code.lower() == "m365"

        if not identity:
            identity = MasterIdentity(
                username=uname,
                full_name=item.get("full_name") or uname,
                email=raw_item_email if is_m365_item else None,
                department=item.get("department") if is_ad_item else None,
                employee_id=item.get("employee_id") if is_ad_item else None,
                ad_guid=ad_guid_val if is_ad_item else None,
                telegram_id=telegram_val,
                is_active_in_ad=is_active if is_ad_item else False,
                created_at=now
            )
            db.add(identity)
            db.flush()
            if is_ad_item and had_existing_ad and is_active:
                db.add(IamAuditLog(
                    actor_username=actor_username,
                    action_type="AD_ACCOUNT_DISCOVERED",
                    target_username=uname,
                    affected_app_code="ad",
                    previous_status="NONE",
                    new_status="ACTIVE" if is_active else "DISABLED",
                    execution_mode=app.connector_type,
                    ip_address=client_ip,
                    reason=f"ตรวจพบบัญชีพนักงานใหม่ใน Active Directory ({item.get('full_name') or uname})",
                    status="SUCCESS",
                ))
        else:
            if is_ad_item:
                if not status_unknown:
                    old_ad_active = bool(identity.is_active_in_ad)
                    identity.is_active_in_ad = is_active
                    _sync_admin_user_status_from_ad(db, identity)
                    if old_ad_active != is_active:
                        db.add(IamAuditLog(
                            actor_username=actor_username,
                            action_type="AD_ACCOUNT_ENABLED" if is_active else "AD_ACCOUNT_DISABLED",
                            target_username=identity.username,
                            affected_app_code="ad",
                            previous_status="ACTIVE" if old_ad_active else "DISABLED",
                            new_status="ACTIVE" if is_active else "DISABLED",
                            execution_mode=app.connector_type,
                            ip_address=client_ip,
                            reason=f"Active Directory Sync ตรวจพบการ{'เปิดใช้งาน' if is_active else 'ปิดใช้งาน'}บัญชี",
                            status="SUCCESS",
                        ))
                else:
                    # Unknown attribute from AD agent: preserve existing status rather than flipping to False
                    is_active = bool(identity.is_active_in_ad)
                if ad_guid_val:
                    identity.ad_guid = ad_guid_val
                if item.get("employee_id"):
                    identity.employee_id = item.get("employee_id")
                # Department comes strictly from Active Directory OU
                if item.get("department"):
                    identity.department = item.get("department")
                if telegram_val:
                    identity.telegram_id = telegram_val
            elif is_shop_acc:
                identity.is_active_in_ad = False
                identity.ad_guid = None
                identity.employee_id = None
                ad_app = db.query(ConnectedApplication).filter(func.lower(ConnectedApplication.app_code) == "ad").first()
                if ad_app:
                    db.query(AppAccountMapping).filter(
                        AppAccountMapping.identity_id == identity.id,
                        AppAccountMapping.application_id == ad_app.id
                    ).delete()

            if telegram_val and not identity.telegram_id:
                identity.telegram_id = telegram_val

            # Email belongs EXCLUSIVELY to Microsoft 365 accounts
            if is_m365_item and raw_item_email:
                identity.email = raw_item_email

            if (not identity.full_name or identity.full_name == identity.username) and item.get("full_name"):
                identity.full_name = item.get("full_name")

        # Check existing mapping strictly by app_username first so multiple live accounts
        # belonging to the same MasterIdentity (e.g. Tanasit.C disabled + Tanasit.Ch active in SAP B1)
        # remain separate rows and never overwrite each other during sync.
        existing_mappings = (
            db.query(AppAccountMapping)
            .filter(
                AppAccountMapping.application_id == app.id,
                func.lower(AppAccountMapping.app_username) == uname.lower(),
            )
            .all()
        )
        if existing_mappings:
            exact_match = next((m for m in existing_mappings if m.app_username == uname), None)
            mapping = exact_match or existing_mappings[0]
            if len(existing_mappings) > 1:
                for dup in existing_mappings:
                    if dup.id != mapping.id:
                        db.delete(dup)
                db.flush()
        else:
            # Fallback to identity_id ONLY for non-live/placeholder mappings not present in this live batch
            identity_mappings = (
                db.query(AppAccountMapping)
                .filter(
                    AppAccountMapping.application_id == app.id,
                    AppAccountMapping.identity_id == identity.id,
                )
                .all()
            )
            reusable_mappings = [
                m for m in identity_mappings
                if (m.app_username or "").strip().lower() not in live_usernames
            ]
            mapping = reusable_mappings[0] if reusable_mappings else None

        is_exception = bool(
            getattr(mapping, "is_approved_exception", False) or getattr(identity, "is_approved_exception", False)
        )
        if is_exception:
            sync_status = "APPROVED_EXCEPTION"
        elif not is_shop_acc and not identity.is_active_in_ad and is_active and is_corp:
            sync_status = "DISCREPANCY"
        else:
            sync_status = "IN_SYNC"

        last_login_dt = None
        raw_last_login = item.get("last_login_at")
        if raw_last_login:
            try:
                last_login_dt = datetime.fromisoformat(str(raw_last_login).replace("Z", "+00:00"))
            except Exception:
                pass

        spoke_updated_dt = None
        raw_spoke_updated = item.get("status_updated_at") or item.get("updated_at")
        if raw_spoke_updated:
            try:
                spoke_updated_dt = datetime.fromisoformat(str(raw_spoke_updated).replace("Z", "+00:00"))
            except Exception:
                pass

        if not mapping:
            act_desc = "เปิดใช้งาน" if is_active else "ระงับสิทธิ์"
            mapping = AppAccountMapping(
                identity_id=identity.id,
                application_id=app.id,
                app_username=uname,
                app_user_id=str(item.get("id")) if item.get("id") is not None else None,
                app_group_name=item.get("group_name") or ("Shop VPN" if is_shop_acc else None),
                is_active_in_app=is_active,
                status_origin="AD_INHERITED" if is_ad_item else "SPOKE_APP",
                status_updated_at=now,
                status_reason=f"ตรวจพบบัญชีครั้งแรกจาก {app.app_name} ({act_desc})",
                is_status_locked=False,
                spoke_status_updated_at=spoke_updated_dt,
                last_sync_status=sync_status,
                last_app_login_at=last_login_dt,
                created_at=now
            )
            db.add(mapping)
            db.flush()
            if not is_ad_item and had_existing_app_mappings and is_active:
                db.add(IamAuditLog(
                    actor_username=f"SYNC:{app.app_code.upper()}",
                    action_type="SPOKE_ACCOUNT_DISCOVERED",
                    target_username=uname,
                    affected_app_code=app.app_code,
                    previous_status="NONE",
                    new_status="ACTIVE" if is_active else "DISABLED",
                    execution_mode=app.connector_type,
                    ip_address=client_ip,
                    reason=f"ตรวจพบบัญชีใหม่ใน {app.app_name} ({act_desc})",
                    status="SUCCESS",
                ))
        else:
            mapping.spoke_status_updated_at = spoke_updated_dt

            # 1. CIAM Authority Lock: If CIAM Admin locked the status, Spoke CANNOT override!
            if getattr(mapping, "is_status_locked", False):
                if mapping.is_active_in_app != is_active:
                    logger.warning(
                        "Spoke Sync: User '%s' in %s has CIAM Authority Lock (%s). Ignoring Spoke's attempt to change to %s.",
                        uname, app.app_code, mapping.is_active_in_app, is_active
                    )
                    db.add(IamAuditLog(
                        actor_username=f"SYNC:{app.app_code.upper()}",
                        action_type="SPOKE_OVERRIDE_REJECTED",
                        target_username=uname,
                        affected_app_code=app.app_code,
                        previous_status="ACTIVE" if mapping.is_active_in_app else "DISABLED",
                        new_status="ACTIVE" if is_active else "DISABLED",
                        execution_mode=app.connector_type,
                        ip_address="127.0.0.1 (SYSTEM)",
                        reason=f"ระบบลูก {app.app_name} พยายามเปลี่ยนสถานะเป็น {'เปิดใช้งาน' if is_active else 'ระงับสิทธิ์'} แต่ถูกปฏิเสธเนื่องจากมีคำสั่ง Lock สิทธิ์โดย CIAM Admin",
                        status="FAILED"
                    ))
            else:
                # 2. Timestamp Comparison (Reconciliation):
                # If Spoke sent status_updated_at and CIAM also has status_updated_at:
                # Only let Spoke change status if Spoke's update is NEWER or equal to CIAM's update
                should_update_status = (mapping.is_active_in_app != is_active)
                if should_update_status and spoke_updated_dt and mapping.status_updated_at:
                    spoke_utc = spoke_updated_dt if spoke_updated_dt.tzinfo else spoke_updated_dt.replace(tzinfo=timezone.utc)
                    ciam_utc = mapping.status_updated_at if mapping.status_updated_at.tzinfo else mapping.status_updated_at.replace(tzinfo=timezone.utc)
                    if ciam_utc > spoke_utc:
                        should_update_status = False
                        logger.info(
                            "Spoke Sync: User '%s' in %s CIAM timestamp (%s) is newer than Spoke (%s); retaining CIAM status",
                            uname, app.app_code, ciam_utc, spoke_utc
                        )

                if should_update_status:
                    old_status = mapping.is_active_in_app
                    mapping.is_active_in_app = is_active
                    mapping.status_origin = "AD_INHERITED" if is_ad_item else "SPOKE_APP"
                    mapping.status_updated_at = now
                    act_str = "เปิดใช้งาน" if is_active else "ระงับสิทธิ์"
                    mapping.status_reason = f"{act_str}โดย {app.app_name} (Inventory Sync)"

                    db.add(IamAuditLog(
                        actor_username=f"SYNC:{app.app_code.upper()}",
                        action_type="SPOKE_STATUS_CHANGED",
                        target_username=uname,
                        affected_app_code=app.app_code,
                        previous_status="ACTIVE" if old_status else "DISABLED",
                        new_status="ACTIVE" if is_active else "DISABLED",
                        execution_mode=app.connector_type,
                        ip_address="127.0.0.1 (SYSTEM)",
                        reason=f"ระบบลูก {app.app_name} ปรับสถานะเป็น {'เปิดใช้งาน' if is_active else 'ระงับสิทธิ์'} ผ่านการซิงก์ข้อมูล",
                        status="SUCCESS"
                    ))

            mapping.identity_id = identity.id
            mapping.app_username = uname
            mapping.app_user_id = str(item.get("id")) if item.get("id") is not None else mapping.app_user_id
            mapping.app_group_name = item.get("group_name") or mapping.app_group_name
            mapping.last_sync_status = sync_status
            if last_login_dt:
                mapping.last_app_login_at = last_login_dt

        synced_count += 1

    # Prune stale/orphaned mappings
    if live_usernames:
        stale_mappings = (
            db.query(AppAccountMapping)
            .filter(
                AppAccountMapping.application_id == app.id,
                ~func.trim(func.lower(AppAccountMapping.app_username)).in_(live_usernames)
            )
            .all()
        )
        DIRECT_INFRA_CODES = {"pfsense_fac", "pfsense_ho", "m365", "sap_b1", "ad", "wa_rdt2"}
        is_direct_infra = (
            app.app_code.lower() in DIRECT_INFRA_CODES or
            app.connector_type in ["RDP", "AD_PROXY"]
        )
        is_provisionable_sso = not is_direct_infra

        for stale in stale_mappings:
            if is_ad_item:
                if stale.identity:
                    was_active = bool(stale.identity.is_active_in_ad)
                    logger.info("AD Sync: User '%s' removed from AD. Setting is_active_in_ad = False", stale.app_username)
                    stale.identity.is_active_in_ad = False
                    _sync_admin_user_disabled_from_ad(db, stale.identity)
                    if was_active:
                        db.add(IamAuditLog(
                            actor_username=actor_username,
                            action_type="AD_ACCOUNT_DISABLED",
                            target_username=stale.identity.username,
                            affected_app_code="ad",
                            previous_status="ACTIVE",
                            new_status="DISABLED",
                            execution_mode=app.connector_type,
                            ip_address=client_ip,
                            reason="ไม่พบบัญชีใน Active Directory ระหว่างการซิงก์ (ปรับสถานะเป็นปิดใช้งาน)",
                            status="SUCCESS",
                        ))
                db.delete(stale)
            elif is_provisionable_sso:
                # 🛡️ Protection against disappearing accounts (ONLY for Provisionable SSO Apps):
                # If an account was assigned or managed from CIAM, retain with PENDING_PROVISION
                if getattr(stale, "status_origin", None) == "CIAM_ADMIN" or stale.is_active_in_app:
                    logger.info("Spoke Sync: User '%s' not present in %s inventory; retaining mapping with PENDING_PROVISION", stale.app_username, app.app_code)
                    stale.last_sync_status = "PENDING_PROVISION"
                    stale.status_reason = f"ยังไม่พบบัญชีใน {app.app_name} (รอการสร้างหรือเข้าใช้งานครั้งแรก)"
                else:
                    db.delete(stale)
            else:
                # 🏢 Direct / Infrastructure Systems (pfSense, M365, SAP B1):
                # CIAM is NOT the provisioner. If not present in live inventory, remove mapping immediately!
                logger.info("Direct Infra Sync: User '%s' not in %s live inventory; removing mapping (No WAIT for Direct Infra)", stale.app_username, app.app_code)
                stale_ident = stale.identity
                db.delete(stale)
                db.flush()
                if stale_ident and not stale_ident.is_active_in_ad and not getattr(stale_ident, "is_approved_exception", False):
                    remaining_cnt = db.query(AppAccountMapping).filter(AppAccountMapping.identity_id == stale_ident.id).count()
                    if remaining_cnt == 0:
                        db.delete(stale_ident)

        db.flush()

        # If syncing Active Directory, any identity that was marked is_active_in_ad=True but is NOT in live AD accounts must be False
        if is_ad_item and len(live_usernames) >= 5:
            missing_ad_identities = (
                db.query(MasterIdentity)
                .filter(
                    MasterIdentity.is_active_in_ad == True,
                    ~func.lower(MasterIdentity.username).in_(live_usernames)
                )
                .all()
            )
            for m_id in missing_ad_identities:
                logger.info("AD Sync: User '%s' is no longer in Active Directory. Setting is_active_in_ad = False", m_id.username)
                m_id.is_active_in_ad = False
                _sync_admin_user_disabled_from_ad(db, m_id)
                db.add(IamAuditLog(
                    actor_username=actor_username,
                    action_type="AD_ACCOUNT_DISABLED",
                    target_username=m_id.username,
                    affected_app_code="ad",
                    previous_status="ACTIVE",
                    new_status="DISABLED",
                    execution_mode=app.connector_type,
                    ip_address=client_ip,
                    reason="ไม่พบบัญชีใน Active Directory ระหว่างการซิงก์ (ปรับสถานะเป็นปิดใช้งาน)",
                    status="SUCCESS",
                ))
            db.flush()

        all_app_mappings = (
            db.query(AppAccountMapping)
            .filter(AppAccountMapping.application_id == app.id)
            .order_by(AppAccountMapping.id.asc())
            .all()
        )
        seen_lower = set()
        for m in all_app_mappings:
            low = (m.app_username or "").strip().lower()
            if low in seen_lower:
                db.delete(m)
            else:
                seen_lower.add(low)
        db.flush()

    if is_ad_item:
        _reconcile_canonical_ad_identities(db)
        recalculate_all_mapping_discrepancies(db)

    app.last_sync_at = now
    app.health_status = "ONLINE"
    app.total_linked_accounts = synced_count
    if framework_version and str(framework_version).strip():
        clean_fw = str(framework_version).strip().lstrip("vV").strip()[:50]
        if clean_fw:
            app.spoke_framework_version = clean_fw

    db.add(IamAuditLog(
        actor_username=actor_username,
        action_type="SYNC",
        target_username=f"INVENTORY_{app.app_code.upper()}",
        affected_app_code=app.app_code,
        execution_mode=app.connector_type,
        ip_address=client_ip,
        reason=f"Account inventory synchronized: {synced_count} accounts from {app.app_name}",
        status="SUCCESS"
    ))

    db.commit()
    return synced_count


def cleanup_orphan_identities(db: Session) -> int:
    """
    Delete orphaned MasterIdentity records that no longer belong to Active Directory
    or any spoke application, unless marked as an approved exception.
    Returns the number of cleaned records.
    """
    from sqlalchemy import exists, or_
    orphans = (
        db.query(MasterIdentity)
        .filter(
            MasterIdentity.is_active_in_ad == False,
            or_(
                MasterIdentity.is_approved_exception == False,
                MasterIdentity.is_approved_exception.is_(None),
            ),
            ~exists().where(AppAccountMapping.identity_id == MasterIdentity.id),
        )
        .all()
    )
    removed = 0
    for orphan in orphans:
        db.delete(orphan)
        removed += 1
    if removed:
        db.flush()
        logger.info("Cleaned up %d zero-system orphan MasterIdentity records", removed)
    return removed


async def push_pending_provisions_to_spoke(
    app: ConnectedApplication,
    raw_accounts: list,
    db: Session,
    actor_username: str = "System-Scheduler"
) -> int:
    """
    Two-way Mode A sync reconciliation:
    Push any active CIAM_ADMIN / PENDING_PROVISION mappings missing from the Spoke's
    live inventory by calling connector.provision_account().
    """
    DIRECT_INFRA_CODES = {"pfsense_fac", "pfsense_ho", "m365", "sap_b1", "ad", "wa_rdt2"}
    if app.connector_type != "REST_API" or (app.app_code or "").lower() in DIRECT_INFRA_CODES:
        return 0

    live_usernames = {
        (item.get("username") or "").strip().lower()
        for item in raw_accounts
        if (item.get("username") or "").strip()
    }

    pending_mappings = (
        db.query(AppAccountMapping, MasterIdentity)
        .join(MasterIdentity, AppAccountMapping.identity_id == MasterIdentity.id)
        .filter(
            AppAccountMapping.application_id == app.id,
            AppAccountMapping.is_active_in_app == True,
            or_(
                AppAccountMapping.status_origin == "CIAM_ADMIN",
                AppAccountMapping.last_sync_status == "PENDING_PROVISION",
            ),
        )
        .all()
    )

    if not pending_mappings:
        return 0

    connector = get_connector_for_app(app)
    pushed_count = 0

    for mapping, ident in pending_mappings:
        uname = (mapping.app_username or ident.username or "").strip()
        if not uname:
            continue
        if uname.lower() in live_usernames:
            if mapping.last_sync_status == "PENDING_PROVISION":
                mapping.last_sync_status = (
                    "APPROVED_EXCEPTION"
                    if (mapping.is_approved_exception or ident.is_approved_exception)
                    else "IN_SYNC"
                )
            continue

        payload = {
            "username": uname,
            "full_name": ident.full_name or uname,
            "email": ident.email,
            "department": ident.department,
            "group_name": mapping.app_group_name or "Standard User",
            "use_ad_auth": bool(ident.is_active_in_ad),
            "created_by": actor_username,
        }
        try:
            conn_res = await connector.provision_account(payload)
            if conn_res.success:
                mapping.last_sync_status = (
                    "APPROVED_EXCEPTION"
                    if (mapping.is_approved_exception or ident.is_approved_exception)
                    else "IN_SYNC"
                )
                mapping.status_reason = f"ซิงก์และสร้างบัญชีไปยัง {app.app_name} สำเร็จ ({actor_username})"
                raw_accounts.append({
                    "username": uname,
                    "full_name": ident.full_name or uname,
                    "email": ident.email,
                    "department": ident.department,
                    "group_name": mapping.app_group_name or "Standard User",
                    "use_ad_auth": bool(ident.is_active_in_ad),
                    "is_active": True,
                })
                live_usernames.add(uname.lower())
                db.add(IamAuditLog(
                    actor_username=actor_username,
                    action_type="PROVISION_USER",
                    target_username=uname,
                    affected_app_code=app.app_code,
                    previous_status="PENDING_PROVISION",
                    new_status="ACTIVE",
                    execution_mode=conn_res.execution_mode,
                    ip_address="127.0.0.1 (SYSTEM)",
                    reason=f"Two-way sync pushed missing account '{uname}' to {app.app_name}",
                    status="SUCCESS",
                ))
                pushed_count += 1
            else:
                mapping.last_sync_status = "PENDING_PROVISION"
                logger.warning(
                    "Pending provision push for %s in %s failed: %s",
                    uname,
                    app.app_code,
                    conn_res.message,
                )
        except Exception as exc:
            mapping.last_sync_status = "PENDING_PROVISION"
            logger.warning("Pending provision push error for %s in %s: %s", uname, app.app_code, exc)

    if pushed_count:
        db.flush()

    return pushed_count


async def retry_pending_provisions(db: Session) -> int:
    """Retry provisioning for any active Mode A (REST_API) apps with PENDING_PROVISION mappings."""
    DIRECT_INFRA_CODES = {"pfsense_fac", "pfsense_ho", "m365", "sap_b1", "ad", "wa_rdt2"}
    pending_app_ids = [
        row[0]
        for row in (
            db.query(AppAccountMapping.application_id)
            .join(ConnectedApplication, AppAccountMapping.application_id == ConnectedApplication.id)
            .filter(
                ConnectedApplication.is_active == True,
                ConnectedApplication.connector_type == "REST_API",
                AppAccountMapping.is_active_in_app == True,
                AppAccountMapping.last_sync_status == "PENDING_PROVISION",
            )
            .distinct()
            .all()
        )
    ]
    if not pending_app_ids:
        return 0

    total_pushed = 0
    for app_id in pending_app_ids:
        app = db.query(ConnectedApplication).filter(ConnectedApplication.id == app_id).first()
        if not app or (app.app_code or "").lower() in DIRECT_INFRA_CODES:
            continue
        connector = get_connector_for_app(app)
        raw_accounts: list = []
        try:
            inv = await connector.sync_inventory()
            raw_accounts = list(inv.get("accounts", []))
        except Exception:
            raw_accounts = []
        pushed = await push_pending_provisions_to_spoke(
            app, raw_accounts, db, actor_username="Auto-Retry-2m"
        )
        if pushed > 0:
            total_pushed += pushed
            db.commit()

    return total_pushed


async def _notify_mass_disable_blocked(db: Session, message: str) -> None:
    """Best-effort Admin Web Push alert when AD Mass-Disable Circuit Breaker triggers."""
    try:
        from app.services.web_push_service import dispatch_admin_web_push
        await dispatch_admin_web_push(
            db,
            category="ad_sync_guard",
            severity="critical",
            title="🚨 AD Sync ถูกระงับอัตโนมัติ (Mass-Disable Guard)",
            body=message[:240],
            url="/audit-logs",
            event_flag="notify_on_ad_alert",
        )
    except Exception as push_err:
        logger.debug("Best-effort AD mass-disable alert skipped: %s", push_err)


async def sync_single_application(
    app: ConnectedApplication,
    db: Session,
    actor_username: str = "System-Scheduler",
    client_ip: str = "127.0.0.1 (SYSTEM)",
    allow_mass_disable: bool = False,
) -> Dict[str, Any]:
    """
    Unified synchronization pipeline shared by:
    - Daily 04:00 AM automated sync (execute_sync_all)
    - Manual Sync All (/api/v1/applications/sync-all)
    - Manual single-app sync (/api/v1/applications/{id}/sync)
    - Manual Direct AD sync (/api/v1/directory/sync-ad)
    """
    now = datetime.now(timezone.utc)

    if app.connector_type == "SSO_ONLY":
        import secrets
        from app.models.application import SpokePendingCommand

        current_mapped_count = (
            db.query(AppAccountMapping)
            .filter(AppAccountMapping.application_id == app.id)
            .count()
        )
        app.total_linked_accounts = current_mapped_count
        app.last_sync_at = now

        existing_pending = (
            db.query(SpokePendingCommand)
            .filter(
                SpokePendingCommand.app_code == app.app_code,
                SpokePendingCommand.action == "REQUEST_FULL_SYNC",
                SpokePendingCommand.status == "PENDING",
            )
            .first()
        )
        if existing_pending:
            cmd_id = existing_pending.command_id
        else:
            cmd_id = f"cmd_{secrets.token_hex(6)}"
            db.add(
                SpokePendingCommand(
                    command_id=cmd_id,
                    app_code=app.app_code,
                    action="REQUEST_FULL_SYNC",
                    username="ALL_ACCOUNTS",
                    reason=f"'{actor_username}' triggered Full Directory Sync via Central IAM",
                    status="PENDING",
                    issued_by=actor_username,
                )
            )

        db.add(
            IamAuditLog(
                actor_username=actor_username,
                action_type="SYNC",
                target_username=f"INVENTORY_{app.app_code.upper()}",
                affected_app_code=app.app_code,
                execution_mode="SSO_ONLY",
                ip_address=client_ip,
                reason=f"ตรวจสอบบัญชีปัจจุบัน ({current_mapped_count} บัญชี) และส่งคำสั่ง REQUEST_FULL_SYNC ({cmd_id}) ไปยัง Outbound Agent",
                status="SUCCESS",
            )
        )
        db.commit()
        return {
            "success": True,
            "app_code": app.app_code,
            "app_name": app.app_name,
            "total_accounts_fetched": current_mapped_count,
            "synced_count": current_mapped_count,
            "accounts_synced": current_mapped_count,
            "spoke_framework_version": getattr(app, "spoke_framework_version", None),
            "is_agent_mode": True,
            "command_id": cmd_id,
            "synced_at": now.isoformat(),
            "message": (
                f"ยืนยันบัญชีปัจจุบันของ {app.app_name} จำนวน {current_mapped_count} บัญชี "
                f"และส่งคำสั่งขอ Full Directory Sync (REQUEST_FULL_SYNC) ไปยัง Agent เรียบร้อยแล้ว "
                f"(จะอัปเดตเมื่อ Agent ส่ง Heartbeat ถัดไป)"
            ),
        }

    connector = get_connector_for_app(app)
    inv = await connector.sync_inventory()
    raw_accounts = list(inv.get("accounts", []))
    fw_ver = inv.get("framework_version") or inv.get("spec_version") or inv.get("ciam_framework_version")

    if (app.app_code or "").lower() == "ad" and not raw_accounts:
        raise RuntimeError(inv.get("notice") or "ไม่พบข้อมูลบัญชีผู้ใช้จาก AD Agent")

    await push_pending_provisions_to_spoke(app, raw_accounts, db, actor_username=actor_username)
    try:
        synced_count = persist_spoke_inventory(
            app,
            raw_accounts,
            db,
            actor_username=actor_username,
            framework_version=fw_ver,
            client_ip=client_ip,
            allow_mass_disable=allow_mass_disable,
        )
    except AdMassDisableBlockedError as guard_err:
        await _notify_mass_disable_blocked(db, guard_err.message)
        raise

    return {
        "success": True,
        "app_code": app.app_code,
        "app_name": app.app_name,
        "total_accounts_fetched": len(raw_accounts),
        "synced_count": synced_count,
        "accounts_synced": synced_count,
        "spoke_framework_version": getattr(app, "spoke_framework_version", None),
        "notice": inv.get("notice"),
        "synced_at": (app.last_sync_at or now).isoformat(),
    }


def _sync_priority_key(app: ConnectedApplication) -> tuple:
    code = (app.app_code or "").strip().lower()
    if code == "ad":
        return (0, app.id)
    if code == "m365":
        return (1, app.id)
    return (2, app.id)


async def execute_sync_all(
    db: Session,
    actor_username: str = "System-Scheduler",
    client_ip: str = "127.0.0.1 (SYSTEM)",
) -> Dict[str, Any]:
    """
    Execute unified inventory synchronization across all active connected applications.
    Deterministic order: AD first -> M365 second -> all other Spokes.
    """
    now_utc = datetime.now(timezone.utc)
    apps = sorted(
        db.query(ConnectedApplication).filter(ConnectedApplication.is_active == True).all(),
        key=_sync_priority_key,
    )
    results = []
    success_count = 0
    fail_count = 0

    logger.info("Starting sync-all for %d active applications (Actor: %s)", len(apps), actor_username)

    for app in apps:
        last_exc: Optional[Exception] = None
        res = None
        for attempt in range(2):
            try:
                res = await sync_single_application(
                    app,
                    db,
                    actor_username=actor_username,
                    client_ip=client_ip,
                )
                last_exc = None
                break
            except AdMassDisableBlockedError as guard_exc:
                db.rollback()
                last_exc = guard_exc
                break
            except Exception as exc:
                db.rollback()
                last_exc = exc
                if attempt == 0:
                    logger.warning(
                        "Sync attempt 1 failed for %s (%s); retrying once in 3s...",
                        app.app_code,
                        exc,
                    )
                    await asyncio.sleep(3)

        if last_exc is None and res is not None:
            results.append({
                "app_code": app.app_code,
                "app_name": app.app_name,
                "success": True,
                "accounts_synced": res["accounts_synced"],
                "spoke_framework_version": res.get("spoke_framework_version"),
                "error": None
            })
            success_count += 1
        else:
            logger.warning("Sync failed for %s: %s", app.app_code, last_exc)
            results.append({
                "app_code": app.app_code,
                "app_name": app.app_name,
                "success": False,
                "accounts_synced": 0,
                "spoke_framework_version": getattr(app, "spoke_framework_version", None),
                "error": str(last_exc)[:220]
            })
            fail_count += 1

    failed_items = [r for r in results if not r["success"]]
    if failed_items:
        failed_desc = "; ".join([f"{f['app_name']} ({f['app_code']}): {f['error']}" for f in failed_items])
        summary_text = f"ซิงก์สำเร็จ {success_count} ระบบ, ล้มเหลว {fail_count} ระบบ [พบปัญหา: {failed_desc}]"
        affected_apps = ",".join([f["app_code"] for f in failed_items])
    else:
        summary_text = f"ซิงก์สำเร็จ {success_count} ระบบ, ล้มเหลว 0 ระบบ"
        affected_apps = "ALL"

    details_payload = json.dumps({
        "total_apps": len(apps),
        "success_count": success_count,
        "fail_count": fail_count,
        "failed_apps": failed_items,
        "results": results
    }, ensure_ascii=False)

    # Audit log
    db.add(IamAuditLog(
        actor_username=actor_username,
        action_type="SYNC_ALL_APPS",
        target_username="ALL_CONNECTED_SPOKES",
        affected_app_code=affected_apps,
        execution_mode="SCHEDULED_OR_MANUAL",
        ip_address=client_ip,
        reason=summary_text,
        details=details_payload,
        status="SUCCESS" if fail_count == 0 else ("WARNING" if success_count > 0 else "FAILED")
    ))

    # Update system_settings last run (create if missing + flag_modified for JSON persistence)
    from sqlalchemy.orm.attributes import flag_modified
    today_bkk_str = get_current_bangkok_time().strftime("%Y-%m-%d")
    setting = db.query(SystemSetting).filter_by(setting_key="sync_schedule").first()
    if setting:
        val = dict(setting.setting_value) if isinstance(setting.setting_value, dict) else DEFAULT_SCHEDULE.copy()
        val["last_run_at"] = now_utc.isoformat()
        val["last_status"] = "SUCCESS" if fail_count == 0 else "PARTIAL_ERROR"
        val["last_summary"] = summary_text
        val["last_run_date"] = today_bkk_str
        setting.setting_value = val
        flag_modified(setting, "setting_value")
    else:
        val = {
            **DEFAULT_SCHEDULE,
            "last_run_at": now_utc.isoformat(),
            "last_status": "SUCCESS" if fail_count == 0 else "PARTIAL_ERROR",
            "last_summary": summary_text,
            "last_run_date": today_bkk_str,
        }
        db.add(SystemSetting(
            setting_key="sync_schedule",
            setting_value=val,
            description="Daily automated synchronization schedule for all connected spoke applications",
        ))
    db.commit()

    return {
        "success": fail_count == 0,
        "total_apps": len(apps),
        "success_count": success_count,
        "fail_count": fail_count,
        "summary": summary_text,
        "results": results,
        "timestamp": now_utc.isoformat()
    }

async def run_scheduler_worker():
    """
    Background worker loop checking every 30s whether it's time to run daily sync.
    Runs in Asia/Bangkok timezone.
    """
    logger.info("Central IAM Daily Scheduler worker initialized (Timezone: Asia/Bangkok)")
    last_pending_retry_at: Optional[datetime] = None
    last_hr_due_check_at: Optional[datetime] = None
    last_sync_run_date: Optional[str] = None
    while True:
        try:
            await asyncio.sleep(15)
            now_bkk = get_current_bangkok_time()
            today_str = now_bkk.strftime("%Y-%m-%d")
            current_hm = now_bkk.strftime("%H:%M")

            db = SessionLocal()
            try:
                # 1. Spoke Directory Inventory Sync Check (e.g. 04:00 AM with 15-min catch-up window)
                try:
                    schedule = get_sync_schedule(db)
                    if schedule.get("enabled", True):
                        target_time = schedule.get("time", "04:00")
                        last_run_date = schedule.get("last_run_date")
                        if (
                            _is_within_schedule_window(now_bkk, target_time, grace_minutes=15)
                            and last_run_date != today_str
                            and last_sync_run_date != today_str
                        ):
                            last_sync_run_date = today_str
                            logger.info("Executing scheduled sync at %s (target %s, Asia/Bangkok)", current_hm, target_time)
                            await execute_sync_all(db, actor_username=f"Auto-Scheduler-{target_time}")
                except Exception as sync_err:
                    logger.warning("Error running scheduled inventory sync: %s", sync_err)

                # 2. Telegram System & AD Sync Agent Health Monitor Check
                try:
                    from app.services.telegram_service import get_health_monitor_config, send_health_report
                    health_cfg = get_health_monitor_config(db)
                    if health_cfg.get("enabled", False):
                        start_time = health_cfg.get("start_time", "08:00")
                        interval = max(1, min(24, int(health_cfg.get("interval_hours", 4))))
                        parts = start_time.split(":")
                        start_h = int(parts[0])
                        start_m = int(parts[1]) if len(parts) > 1 else 0

                        is_target_minute = (now_bkk.minute == start_m)
                        is_target_hour = ((now_bkk.hour - start_h) % interval == 0)

                        last_run_iso = health_cfg.get("last_run_at")
                        already_ran_in_this_window = False
                        if last_run_iso:
                            try:
                                last_dt = datetime.fromisoformat(last_run_iso)
                                if (now_bkk - last_dt.astimezone(BANGKOK_TZ)).total_seconds() < 300:
                                    already_ran_in_this_window = True
                            except Exception:
                                pass

                        if is_target_minute and is_target_hour and not already_ran_in_this_window:
                            logger.info("Executing scheduled Telegram health report at %s", current_hm)
                            await send_health_report(db, triggered_by=f"AUTO_SCHEDULED_{current_hm}")
                except Exception as health_err:
                    logger.warning("Error running scheduled health monitor: %s", health_err)

                # 3. Daily Security & Identity Email Digest Check (e.g. 07:00 AM with 15-min catch-up window)
                try:
                    from app.services.daily_digest_service import get_daily_digest_config, send_daily_digest_email
                    digest_cfg = get_daily_digest_config(db, mask_password=False)
                    if digest_cfg.get("enabled", False):
                        target_digest_time = digest_cfg.get("send_time", "07:00")
                        # Use last_scheduled_date to isolate daily scheduler from manual test sends
                        last_scheduled_date = digest_cfg.get("last_scheduled_date")
                        if (
                            _is_within_schedule_window(now_bkk, target_digest_time, grace_minutes=15)
                            and last_scheduled_date != today_str
                        ):
                            logger.info("Executing scheduled Daily Email Digest at %s (target %s, Asia/Bangkok)", current_hm, target_digest_time)
                            await send_daily_digest_email(db, triggered_by=f"AUTO_SCHEDULED_{current_hm}")
                except Exception as digest_err:
                    logger.warning("Error running scheduled daily email digest: %s", digest_err)

                # 4. Real-Time AD Sync Agent Status Monitoring & Hourly Alert Loop
                try:
                    from app.services.telegram_service import check_and_notify_ad_status
                    await check_and_notify_ad_status(db)
                except Exception as ad_mon_err:
                    logger.warning("Error running real-time AD health monitor: %s", ad_mon_err)

                # 5. Real-Time SAP Business One (ERP) Status Monitoring & Hourly Alert Loop (Default: Every 5 minutes / Configurable)
                try:
                    from app.services.telegram_service import check_and_notify_sap_status
                    await check_and_notify_sap_status(db)
                except Exception as sap_mon_err:
                    logger.warning("Error running real-time SAP B1 health monitor: %s", sap_mon_err)

                # 6. Retry PENDING_PROVISION mappings on Mode A (REST_API) apps every 2 minutes
                try:
                    if last_pending_retry_at is None or (now_bkk - last_pending_retry_at).total_seconds() >= 120:
                        last_pending_retry_at = now_bkk
                        await retry_pending_provisions(db)
                except Exception as retry_err:
                    logger.warning("Error retrying pending Mode A provisions: %s", retry_err)

                # 7. Enforce scheduled HR resignations when resignation_date & cutoff time arrive (every 5 minutes)
                try:
                    if last_hr_due_check_at is None or (now_bkk - last_hr_due_check_at).total_seconds() >= 300:
                        last_hr_due_check_at = now_bkk
                        from app.services.hr_offboarding_service import process_due_hr_resignations
                        await process_due_hr_resignations(db)
                except Exception as hr_sched_err:
                    logger.warning("Error processing scheduled HR resignations: %s", hr_sched_err)

                # 8. HumanSoft Open API Shadow Read-Only HR Sync (e.g. 08:00 & 16:00 ICT with 15-min catch-up window)
                try:
                    from app.services.humansoft_sync_service import (
                        get_humansoft_config,
                        mark_scheduled_slot_executed,
                        run_humansoft_sync,
                    )
                    hs_cfg = get_humansoft_config(db, include_decrypted_key=False)
                    if hs_cfg.get("enabled") and hs_cfg.get("schedule_enabled") and hs_cfg.get("has_api_key"):
                        slot_times = hs_cfg.get("schedule_times") or []
                        done_slots = hs_cfg.get("last_scheduled_slots") or {}
                        for slot_hm in slot_times:
                            slot_key = f"{today_str}_{slot_hm}"
                            if (
                                _is_within_schedule_window(now_bkk, slot_hm, grace_minutes=15)
                                and slot_key not in done_slots
                            ):
                                mark_scheduled_slot_executed(db, slot_key)
                                logger.info(
                                    "Executing scheduled HumanSoft shadow sync at %s (target %s, Asia/Bangkok)",
                                    current_hm,
                                    slot_hm,
                                )
                                await run_humansoft_sync(db, triggered_by=f"AUTO_HUMANSOFT_{slot_hm}")
                                break
                except Exception as hs_err:
                    logger.warning("Error running scheduled HumanSoft shadow sync: %s", hs_err)

                # 9. Automated Encrypted Database Backup (e.g. 02:30 AM ICT with 15-min catch-up window)
                try:
                    from app.services.backup_service import (
                        create_backup,
                        get_backup_config,
                        notify_backup_result,
                    )
                    bk_cfg = get_backup_config(db)
                    if bk_cfg.get("enabled", False):
                        bk_time = bk_cfg.get("schedule_time", "02:30")
                        if (
                            _is_within_schedule_window(now_bkk, bk_time, grace_minutes=15)
                            and bk_cfg.get("last_scheduled_date") != today_str
                        ):
                            logger.info(
                                "Executing scheduled encrypted DB backup at %s (target %s, Asia/Bangkok)",
                                current_hm,
                                bk_time,
                            )
                            bk_run = create_backup(
                                db,
                                triggered_by=f"AUTO_BACKUP_{bk_time}",
                                trigger_type="AUTO_SCHEDULED",
                                client_ip="127.0.0.1 (SYSTEM)",
                            )
                            await notify_backup_result(db, bk_run, bk_cfg)
                except Exception as bk_err:
                    logger.warning("Error running scheduled database backup: %s", bk_err)
            finally:
                db.close()
        except asyncio.CancelledError:
            logger.info("Scheduler worker cancelled.")
            break
        except Exception as exc:
            logger.error("Error in scheduler worker loop: %s", exc)

_scheduler_task: Optional[asyncio.Task] = None

def start_background_scheduler():
    global _scheduler_task
    if _scheduler_task is None or _scheduler_task.done():
        _scheduler_task = asyncio.create_task(run_scheduler_worker())
        logger.info("Central IAM Background Scheduler task started.")
