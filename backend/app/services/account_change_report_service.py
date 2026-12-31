import csv
import io
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from sqlalchemy import desc, func, or_
from sqlalchemy.orm import Session

from app.models.application import ConnectedApplication
from app.models.audit import IamAuditLog
from app.models.file_share import FileShareChangeLog
from app.models.identity import MasterIdentity
from app.services.reconciliation import find_account_discrepancies

logger = logging.getLogger("ciam.account_change_report")

BANGKOK_TZ = timezone(timedelta(hours=7))

# Shared Single Source of Truth action sets (reused by daily_digest_service.py)
CREATED_ACTION_TYPES: Set[str] = {
    "PROVISION_USER",
    "CREATE_USER",
    "CREATE_LOCAL_PORTAL_ACCOUNT",
    "ASSIGN_SPOKE_ACCESS",
    "AD_ACCOUNT_DISCOVERED",
    "SPOKE_ACCOUNT_DISCOVERED",
    "AGENT_CMD_PROVISION_USER",
}
DISABLED_ACTION_TYPES: Set[str] = {
    "OFFBOARD_USER",
    "DEPROVISION_USER",
    "DISPATCH_DEPROVISION",
    "HR_AUTO_BLOCK_RESIGNED",
    "DISABLE_SPOKE_ACCESS",
    "AD_ACCOUNT_DISABLED",
    "AGENT_CMD_DISABLE_USER",
}
ENABLED_ACTION_TYPES: Set[str] = {
    "ENABLE_USER",
    "ENABLE_SPOKE_ACCESS",
    "AD_ACCOUNT_ENABLED",
    "AGENT_CMD_ENABLE_USER",
}
GOVERNANCE_ACTION_TYPES: Set[str] = {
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

ALL_ACCOUNT_CHANGE_ACTION_TYPES: Set[str] = (
    CREATED_ACTION_TYPES
    | DISABLED_ACTION_TYPES
    | ENABLED_ACTION_TYPES
    | GOVERNANCE_ACTION_TYPES
    | {"SPOKE_STATUS_CHANGED"}
)

AUTO_SYNC_ACTORS: Set[str] = {
    "SYSTEM",
    "AUTO_SYNC",
    "SCHEDULER",
    "AD_SYNC",
    "SYNC_ENGINE",
    "AGENT",
    "CIAM_SCHEDULER",
}

FILE_SHARE_LEVEL_LABELS_TH: Dict[str, str] = {
    "FULL_ACCESS": "Full Control",
    "MODIFY": "Read / Write",
    "READ_ONLY": "Read Only",
    "LIST_ONLY": "List Only",
    "DENY": "Deny",
}

FILE_SHARE_CHANGE_LABELS_TH: Dict[str, str] = {
    "GRANTED": "เพิ่มสิทธิ์ใหม่",
    "REVOKED": "ถอดถอน/ยกเลิกสิทธิ์",
    "LEVEL_CHANGED": "เปลี่ยนระดับสิทธิ์",
    "FOLDER_ADDED": "เพิ่มโฟลเดอร์ใหม่",
    "FOLDER_REMOVED": "ลบ/ยกเลิกแชร์โฟลเดอร์",
}

CATEGORY_META: Dict[str, Dict[str, str]] = {
    "CREATED": {"label_th": "สร้างบัญชีใหม่", "emoji": "🟢", "color": "#15803d", "bg": "#dcfce7"},
    "DISABLED": {"label_th": "ปิดใช้งาน / ลาออก", "emoji": "🔴", "color": "#b91c1c", "bg": "#fee2e2"},
    "ENABLED": {"label_th": "เปิดใช้งานคืน", "emoji": "🔵", "color": "#1d4ed8", "bg": "#dbeafe"},
    "GOVERNANCE": {"label_th": "ควบคุมสิทธิ์ / Role", "emoji": "🟠", "color": "#b45309", "bg": "#fef3c7"},
    "FILE_SHARE": {"label_th": "สิทธิ์ File Share", "emoji": "📂", "color": "#4338ca", "bg": "#e0e7ff"},
}

ACTOR_SOURCE_LABELS_TH: Dict[str, str] = {
    "ADMIN": "Admin ดำเนินการ",
    "AUTO_SYNC": "Auto Sync / Agent",
    "HR_AUTO": "HR Auto-Block",
    "FILE_SHARE_AGENT": "File Share Agent",
}

RANGE_LABELS_TH: Dict[str, str] = {
    "since_yesterday": "ตั้งแต่เมื่อวาน → ตอนนี้",
    "last_24h": "24 ชั่วโมงล่าสุด",
    "today": "วันนี้เท่านั้น",
    "yesterday_only": "เฉพาะเมื่อวาน",
    "last_7d": "7 วันล่าสุด",
}

FAILED_STATUSES: Set[str] = {"FAILED", "PARTIAL_FAILED", "ERROR"}

FILE_SHARE_SYSTEM_NAME = r"File Share (\\wa-files)"


def _to_utc_aware(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _fmt_bkk(dt: Optional[datetime], fmt: str = "%d/%m/%Y %H:%M") -> str:
    aware = _to_utc_aware(dt)
    if not aware:
        return "-"
    return aware.astimezone(BANGKOK_TZ).strftime(fmt)


def _safe_json_loads_list(raw: Optional[str]) -> List[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(x) for x in parsed if x is not None and str(x).strip()]
    except Exception:
        pass
    return []


def _format_fs_level(level: Optional[str]) -> str:
    if not level:
        return "-"
    clean = str(level).strip().upper()
    return FILE_SHARE_LEVEL_LABELS_TH.get(clean, clean)


def _clean_folder_display_path(folder_path: Optional[str], root_folder_name: Optional[str] = None) -> str:
    raw = str(folder_path or "").strip()
    if not raw:
        return str(root_folder_name or "-")
    cleaned = re.sub(r"^\\\\[^\\]+\\", "", raw)
    return cleaned or raw


def _classify_actor_source(actor: Optional[str], action_type: str) -> str:
    act = (action_type or "").upper()
    actor_up = (actor or "").strip().upper()
    if act.startswith("HR_") or "HR_AUTO" in actor_up or "HR_SYNC" in actor_up or "HUMANSOFT" in actor_up:
        return "HR_AUTO"
    if (
        actor_up in AUTO_SYNC_ACTORS
        or actor_up.startswith("AGENT:")
        or actor_up.startswith("SYNC:")
        or act.endswith("_DISCOVERED")
        or act.startswith("AGENT_CMD_")
        or act == "SPOKE_STATUS_CHANGED"
    ):
        return "AUTO_SYNC"
    return "ADMIN"


def _day_group_for_dt(dt_utc: datetime, today_date_str: str, yesterday_date_str: str) -> str:
    bkk_date_str = _to_utc_aware(dt_utc).astimezone(BANGKOK_TZ).strftime("%Y-%m-%d")
    if bkk_date_str == today_date_str:
        return "TODAY"
    if bkk_date_str == yesterday_date_str:
        return "YESTERDAY"
    return "EARLIER"


def resolve_report_window(range_key: str = "since_yesterday", now_utc: Optional[datetime] = None) -> Dict[str, Any]:
    """Resolve report time boundaries in Asia/Bangkok (UTC+7)."""
    key = (range_key or "since_yesterday").strip().lower()
    if key not in RANGE_LABELS_TH:
        key = "since_yesterday"

    now_aware_utc = _to_utc_aware(now_utc) or datetime.now(timezone.utc)
    now_bkk = now_aware_utc.astimezone(BANGKOK_TZ)
    today_start_bkk = now_bkk.replace(hour=0, minute=0, second=0, microsecond=0)
    yesterday_start_bkk = today_start_bkk - timedelta(days=1)
    yesterday_end_bkk = today_start_bkk - timedelta(microseconds=1)

    if key == "last_24h":
        start_bkk = now_bkk - timedelta(hours=24)
        end_bkk = now_bkk
    elif key == "today":
        start_bkk = today_start_bkk
        end_bkk = now_bkk
    elif key == "yesterday_only":
        start_bkk = yesterday_start_bkk
        end_bkk = yesterday_end_bkk
    elif key == "last_7d":
        start_bkk = today_start_bkk - timedelta(days=6)
        end_bkk = now_bkk
    else:  # since_yesterday
        start_bkk = yesterday_start_bkk
        end_bkk = now_bkk

    return {
        "range_key": key,
        "label_th": RANGE_LABELS_TH[key],
        "start_utc": start_bkk.astimezone(timezone.utc),
        "end_utc": end_bkk.astimezone(timezone.utc),
        "from_bkk": start_bkk.strftime("%d/%m/%Y %H:%M"),
        "to_bkk": end_bkk.strftime("%d/%m/%Y %H:%M"),
        "today_date_str": today_start_bkk.strftime("%Y-%m-%d"),
        "yesterday_date_str": yesterday_start_bkk.strftime("%Y-%m-%d"),
    }


def _classify_account_event_category(action_type: str, new_status: Optional[str]) -> Optional[str]:
    act = (action_type or "").upper()
    new_st = (new_status or "").upper()
    if act in {"SPOKE_ACCOUNT_DISCOVERED", "AD_ACCOUNT_DISCOVERED"} and new_st == "DISABLED":
        return None
    if act in CREATED_ACTION_TYPES:
        return "CREATED"
    if act in DISABLED_ACTION_TYPES or (act == "SPOKE_STATUS_CHANGED" and new_st == "DISABLED"):
        return "DISABLED"
    if act in ENABLED_ACTION_TYPES or (act == "SPOKE_STATUS_CHANGED" and new_st == "ACTIVE"):
        return "ENABLED"
    if act in GOVERNANCE_ACTION_TYPES or act == "SPOKE_STATUS_CHANGED":
        return "GOVERNANCE"
    return None


def _build_group_headline(group: Dict[str, Any]) -> str:
    events = group.get("events") or []
    if events and all(
        ev.get("category") == "FILE_SHARE"
        and ev.get("change_type") in {"FOLDER_ADDED", "FOLDER_REMOVED"}
        for ev in events
    ):
        added = sum(1 for ev in events if ev.get("change_type") == "FOLDER_ADDED")
        removed = sum(1 for ev in events if ev.get("change_type") == "FOLDER_REMOVED")
        folders = group["affected_folders"]
        f_txt = (
            f" ({', '.join(folders[:2])}{' +' + str(len(folders) - 2) if len(folders) > 2 else ''})"
            if folders
            else ""
        )
        f_parts: List[str] = []
        if added > 0:
            f_parts.append(f"เพิ่มโฟลเดอร์ย่อยใหม่ {added} โฟลเดอร์{f_txt}")
        if removed > 0:
            f_parts.append(f"ลบ/ปิดโฟลเดอร์ {removed} โฟลเดอร์{f_txt if added == 0 else ''}")
        return " • ".join(f_parts) if f_parts else "เปลี่ยนแปลงโครงสร้างโฟลเดอร์ File Share"

    parts: List[str] = []
    non_fs_systems = [s for s in group["affected_systems"] if s != "FILE_SHARE"]
    sys_preview = ", ".join(non_fs_systems[:4])
    if len(non_fs_systems) > 4:
        sys_preview += f" +{len(non_fs_systems) - 4}"

    if group["disabled_count"] > 0:
        label = f"ปิดใช้งาน {group['disabled_count']} รายการ"
        if sys_preview:
            label += f" ({sys_preview})"
        parts.append(label)
    if group["created_count"] > 0:
        label = f"สร้าง/เพิ่มสิทธิ์ใหม่ {group['created_count']} รายการ"
        if group["disabled_count"] == 0 and sys_preview:
            label += f" ({sys_preview})"
        parts.append(label)
    if group["enabled_count"] > 0:
        parts.append(f"เปิดใช้งานคืน {group['enabled_count']} รายการ")
    if group["governance_count"] > 0:
        parts.append(f"ควบคุมสิทธิ์ {group['governance_count']} รายการ")
    if group["file_share_count"] > 0:
        folders = group["affected_folders"]
        f_txt = f" ({', '.join(folders[:2])}{' +' + str(len(folders) - 2) if len(folders) > 2 else ''})" if folders else ""
        parts.append(f"File Share {group['file_share_count']} รายการ{f_txt}")
    return " • ".join(parts) if parts else "มีการเปลี่ยนแปลงสิทธิ์"


def _build_text_summary(report: Dict[str, Any]) -> str:
    win = report["window"]
    s = report["summary"]
    ar = report["action_required"]
    groups = report["grouped_by_account"]

    lines = [
        f"📊 สรุปความเคลื่อนไหวบัญชี & File Share ({win['label_th']})",
        f"ช่วงเวลา: {win['from_bkk']} – {win['to_bkk']} (เวลาไทย)",
        "──────────────────────────",
        f"• รวมทั้งหมด: {s['total_changes']} รายการ ({s['affected_accounts_count']} บัญชี)",
        f"• 🟢 สร้างบัญชี/เพิ่มสิทธิ์ใหม่: +{s['created_count']}",
        f"• 🔴 ปิดใช้งาน / ลาออก: {s['disabled_count']}",
        f"• 🔵 เปิดใช้งานคืน: {s['enabled_count']}",
        f"• 🟠 ควบคุมสิทธิ์ / Role: {s['governance_count']}",
        f"• 📂 File Share: {s['file_share_count']} (+{s['file_share_granted_count']} เพิ่ม / -{s['file_share_revoked_count']} ถอดถอน / ~{s['file_share_changed_count']} เปลี่ยนระดับ)",
    ]

    if groups:
        lines.append("")
        lines.append("รายการสำคัญที่เปลี่ยนแปลง:")
        for g in groups[:8]:
            name_label = g.get("full_name_th") or g.get("full_name") or g["username"]
            user_tag = f" ({g['username']})" if g["username"] and name_label != g["username"] else ""
            lines.append(f"- {name_label}{user_tag}: {g['headline_th']}")
        if len(groups) > 8:
            lines.append(f"...และอีก {len(groups) - 8} บัญชี")

    warnings: List[str] = []
    if ar["ghost_accounts_count"] > 0:
        warnings.append(f"บัญชีผีค้าง {ar['ghost_accounts_count']} ราย")
    if ar["humansoft_enabled"] and ar["humansoft_pending_disable_count"] > 0:
        warnings.append(f"HumanSoft รอปิดสิทธิ์ {ar['humansoft_pending_disable_count']} ราย")
    if ar["file_share_stale_risk_count"] > 0:
        warnings.append(f"สิทธิ์ File Share ค้างเสี่ยง {ar['file_share_stale_risk_count']} รายการ")
    if ar["failed_changes_count"] > 0:
        warnings.append(f"ทำรายการล้มเหลว {ar['failed_changes_count']} รายการ")

    if warnings:
        lines.append("")
        lines.append("⚠️ ต้องติดตาม: " + " | ".join(warnings))

    return "\n".join(lines)


def build_account_change_report(
    db: Session,
    range_key: str = "since_yesterday",
    category: str = "ALL",
    app_code: Optional[str] = None,
    source: str = "ALL",
    q: Optional[str] = None,
    include_file_share: bool = True,
    now_utc: Optional[datetime] = None,
) -> Dict[str, Any]:
    """
    Build the unified Daily Account & File Share Change Report.
    Strictly excludes Spoke server Online/Offline health status.
    """
    window = resolve_report_window(range_key=range_key, now_utc=now_utc)
    start_utc = window["start_utc"]
    end_utc = window["end_utc"]
    today_date_str = window["today_date_str"]
    yesterday_date_str = window["yesterday_date_str"]

    # 1. Load apps metadata (for friendly system names only; never Online/Offline health)
    apps = db.query(ConnectedApplication).all()
    app_name_by_code: Dict[str, str] = {}
    for a in apps:
        code_up = (a.app_code or "").strip().upper()
        if code_up:
            app_name_by_code[code_up] = a.app_name or code_up
    app_name_by_code.setdefault("AD", "Active Directory")
    app_name_by_code.setdefault("ALL", "ทุกระบบ (All Apps)")
    app_name_by_code.setdefault("CIAM", "Central IAM")
    app_name_by_code["FILE_SHARE"] = FILE_SHARE_SYSTEM_NAME

    # 2. Query IamAuditLog account changes inside window
    audit_rows = (
        db.query(IamAuditLog)
        .filter(
            IamAuditLog.action_type.in_(list(ALL_ACCOUNT_CHANGE_ACTION_TYPES)),
            IamAuditLog.created_at >= start_utc,
            IamAuditLog.created_at <= end_utc,
            or_(IamAuditLog.source_app_code.is_(None), IamAuditLog.source_app_code == "CIAM"),
        )
        .order_by(desc(IamAuditLog.created_at), desc(IamAuditLog.id))
        .all()
    )

    # 3. Query FileShareChangeLog inside window & suppress inherited L2 burst noise
    fs_rows: List[FileShareChangeLog] = []
    if include_file_share:
        from app.services.file_share_service import filter_inherited_folder_burst_changes

        raw_fs_rows = (
            db.query(FileShareChangeLog)
            .filter(
                FileShareChangeLog.detected_at >= start_utc,
                FileShareChangeLog.detected_at <= end_utc,
            )
            .order_by(desc(FileShareChangeLog.detected_at), desc(FileShareChangeLog.id))
            .all()
        )
        fs_rows = filter_inherited_folder_burst_changes(db, raw_fs_rows)

    # 4. Batch-load MasterIdentity enrichment map
    usernames_needed: Set[str] = set()
    identity_ids_needed: Set[int] = set()
    for log in audit_rows:
        u = (log.target_username or "").strip().lower()
        if u and u not in {"system", "-", "all"}:
            usernames_needed.add(u)
    for chg in fs_rows:
        if chg.identity_id:
            identity_ids_needed.add(int(chg.identity_id))
        u = (chg.username or "").strip().lower()
        if u:
            usernames_needed.add(u)

    ident_by_username: Dict[str, MasterIdentity] = {}
    ident_by_id: Dict[int, MasterIdentity] = {}
    if usernames_needed or identity_ids_needed:
        conditions = []
        if usernames_needed:
            conditions.append(func.lower(MasterIdentity.username).in_(list(usernames_needed)))
        if identity_ids_needed:
            conditions.append(MasterIdentity.id.in_(list(identity_ids_needed)))
        for ident in db.query(MasterIdentity).filter(or_(*conditions)).all():
            ident_by_id[ident.id] = ident
            u_low = (ident.username or "").strip().lower()
            if u_low:
                ident_by_username[u_low] = ident

    # 5. Normalize all events into a single list (before interactive filters)
    all_events: List[Dict[str, Any]] = []

    for log in audit_rows:
        cat = _classify_account_event_category(log.action_type or "", log.new_status)
        if not cat:
            continue
        meta = CATEGORY_META[cat]
        act = (log.action_type or "").upper()
        sys_code = (log.affected_app_code or "CIAM").strip().upper()
        sys_name = app_name_by_code.get(sys_code, sys_code)
        target_user = (log.target_username or "SYSTEM").strip()
        ident = ident_by_username.get(target_user.lower())
        actor = (log.actor_username or "System").strip()
        actor_source = _classify_actor_source(actor, act)
        dt_utc = _to_utc_aware(log.created_at) or datetime.now(timezone.utc)
        res_date = ident.resignation_date.isoformat() if (ident and ident.resignation_date) else None

        all_events.append({
            "event_key": f"audit-{log.id}",
            "source_table": "AUDIT",
            "id": log.id,
            "event_id": log.event_id,
            "category": cat,
            "category_label": meta["label_th"],
            "change_type": act,
            "target_username": target_user,
            "identity_id": ident.id if ident else None,
            "full_name": ident.full_name if ident else None,
            "full_name_th": getattr(ident, "full_name_th", None) if ident else None,
            "department": ident.department if ident else None,
            "employee_id": ident.employee_id if ident else None,
            "is_active_in_ad": ident.is_active_in_ad if ident else None,
            "hr_status": getattr(ident, "hr_status", None) if ident else None,
            "resignation_date": res_date,
            "system_code": sys_code,
            "system_name": sys_name,
            "folder_path": None,
            "root_folder_name": None,
            "previous_value": log.previous_status or None,
            "new_value": log.new_status or None,
            "via_groups": [],
            "actor": actor,
            "actor_source": actor_source,
            "actor_source_label": ACTOR_SOURCE_LABELS_TH[actor_source],
            "ip_address": log.ip_address or None,
            "status": (log.status or "SUCCESS").upper(),
            "reason": log.reason or "-",
            "timestamp": dt_utc.isoformat(),
            "timestamp_bkk": _fmt_bkk(dt_utc, "%d/%m/%Y %H:%M"),
            "time_only_bkk": _fmt_bkk(dt_utc, "%H:%M"),
            "day_group": _day_group_for_dt(dt_utc, today_date_str, yesterday_date_str),
        })

    for chg in fs_rows:
        meta = CATEGORY_META["FILE_SHARE"]
        ctype = (chg.change_type or "").upper()
        ident = ident_by_id.get(chg.identity_id) if chg.identity_id else None
        if ident is None and chg.username:
            ident = ident_by_username.get(chg.username.strip().lower())
        target_user = (chg.username or chg.principal_name or "SYSTEM").strip()
        clean_path = _clean_folder_display_path(chg.folder_path, chg.root_folder_name)
        via_groups = _safe_json_loads_list(chg.via_groups)
        dt_utc = _to_utc_aware(chg.detected_at) or datetime.now(timezone.utc)
        res_date = ident.resignation_date.isoformat() if (ident and ident.resignation_date) else None
        server_name = (chg.server_name or "wa-files").strip()
        is_folder_struct_event = ctype in {"FOLDER_ADDED", "FOLDER_REMOVED"}
        fs_full_name = (
            "โครงสร้างโฟลเดอร์ File Share"
            if is_folder_struct_event
            else (ident.full_name if ident else chg.principal_name)
        )
        fs_full_name_th = (
            "โครงสร้างโฟลเดอร์ File Share"
            if is_folder_struct_event
            else (getattr(ident, "full_name_th", None) if ident else None)
        )

        all_events.append({
            "event_key": f"fs-{chg.id}",
            "source_table": "FILE_SHARE",
            "id": chg.id,
            "event_id": 4670,
            "category": "FILE_SHARE",
            "category_label": FILE_SHARE_CHANGE_LABELS_TH.get(ctype, meta["label_th"]),
            "change_type": ctype,
            "target_username": target_user,
            "identity_id": ident.id if ident else chg.identity_id,
            "full_name": fs_full_name,
            "full_name_th": fs_full_name_th,
            "department": ident.department if ident else None,
            "employee_id": ident.employee_id if ident else None,
            "is_active_in_ad": ident.is_active_in_ad if ident else None,
            "hr_status": getattr(ident, "hr_status", None) if ident else None,
            "resignation_date": res_date,
            "system_code": "FILE_SHARE",
            "system_name": FILE_SHARE_SYSTEM_NAME,
            "folder_path": clean_path,
            "root_folder_name": chg.root_folder_name,
            "previous_value": _format_fs_level(chg.previous_access_level) if chg.previous_access_level else None,
            "new_value": _format_fs_level(chg.new_access_level) if chg.new_access_level else None,
            "via_groups": via_groups,
            "actor": f"FS_AGENT ({server_name})",
            "actor_source": "FILE_SHARE_AGENT",
            "actor_source_label": ACTOR_SOURCE_LABELS_TH["FILE_SHARE_AGENT"],
            "ip_address": None,
            "status": "SUCCESS",
            "reason": chg.summary_th or "-",
            "timestamp": dt_utc.isoformat(),
            "timestamp_bkk": _fmt_bkk(dt_utc, "%d/%m/%Y %H:%M"),
            "time_only_bkk": _fmt_bkk(dt_utc, "%H:%M"),
            "day_group": _day_group_for_dt(dt_utc, today_date_str, yesterday_date_str),
        })

    # Sort combined events newest first
    all_events.sort(key=lambda e: (e["timestamp"], e["id"]), reverse=True)

    # 6. Compute unfiltered top-level KPI summary & per-system impact pills
    unfiltered_accounts: Set[str] = set()
    created_count = 0
    disabled_count = 0
    enabled_count = 0
    governance_count = 0
    fs_count = 0
    fs_granted_count = 0
    fs_revoked_count = 0
    fs_changed_count = 0
    failed_count = 0
    system_map: Dict[str, Dict[str, Any]] = {}

    for ev in all_events:
        acct_key = ev["target_username"].strip().lower()
        if acct_key and acct_key not in {"system", "-", "all"}:
            unfiltered_accounts.add(acct_key)

        cat = ev["category"]
        if cat == "CREATED":
            created_count += 1
        elif cat == "DISABLED":
            disabled_count += 1
        elif cat == "ENABLED":
            enabled_count += 1
        elif cat == "GOVERNANCE":
            governance_count += 1
        elif cat == "FILE_SHARE":
            fs_count += 1
            if ev["change_type"] == "GRANTED":
                fs_granted_count += 1
            elif ev["change_type"] == "REVOKED":
                fs_revoked_count += 1
            elif ev["change_type"] == "LEVEL_CHANGED":
                fs_changed_count += 1

        if ev["status"] in FAILED_STATUSES:
            failed_count += 1

        s_code = ev["system_code"]
        entry = system_map.get(s_code)
        if entry is None:
            entry = {
                "system_code": s_code,
                "system_name": ev["system_name"],
                "total": 0,
                "added": 0,
                "removed": 0,
                "changed": 0,
            }
            system_map[s_code] = entry
        entry["total"] += 1
        if cat == "CREATED" or (cat == "FILE_SHARE" and ev["change_type"] in {"GRANTED", "FOLDER_ADDED"}):
            entry["added"] += 1
        elif cat == "DISABLED" or (cat == "FILE_SHARE" and ev["change_type"] in {"REVOKED", "FOLDER_REMOVED"}):
            entry["removed"] += 1
        else:
            entry["changed"] += 1

    by_system = sorted(system_map.values(), key=lambda x: (-x["total"], x["system_code"]))

    summary = {
        "total_changes": len(all_events),
        "affected_accounts_count": len(unfiltered_accounts),
        "created_count": created_count,
        "disabled_count": disabled_count,
        "enabled_count": enabled_count,
        "governance_count": governance_count,
        "file_share_count": fs_count,
        "file_share_granted_count": fs_granted_count,
        "file_share_revoked_count": fs_revoked_count,
        "file_share_changed_count": fs_changed_count,
        "failed_count": failed_count,
    }

    # 7. Apply interactive filters for timeline & grouped_by_account
    cat_filter = (category or "ALL").strip().upper()
    app_filter = (app_code or "").strip().upper()
    source_filter = (source or "ALL").strip().upper()
    q_filter = (q or "").strip().lower()

    filtered_events: List[Dict[str, Any]] = []
    for ev in all_events:
        if cat_filter and cat_filter != "ALL" and ev["category"] != cat_filter:
            continue
        if app_filter and app_filter != "ALL" and ev["system_code"] != app_filter:
            continue
        if source_filter and source_filter != "ALL" and ev["actor_source"] != source_filter:
            continue
        if q_filter:
            haystack = " ".join([
                str(ev.get("target_username") or ""),
                str(ev.get("full_name") or ""),
                str(ev.get("full_name_th") or ""),
                str(ev.get("department") or ""),
                str(ev.get("employee_id") or ""),
                str(ev.get("system_code") or ""),
                str(ev.get("system_name") or ""),
                str(ev.get("folder_path") or ""),
                str(ev.get("root_folder_name") or ""),
                str(ev.get("reason") or ""),
                str(ev.get("actor") or ""),
                str(ev.get("change_type") or ""),
            ]).lower()
            if q_filter not in haystack:
                continue
        filtered_events.append(ev)

    # 8. Group filtered events by account
    groups_map: Dict[str, Dict[str, Any]] = {}
    for ev in filtered_events:
        u_display = ev["target_username"] or "SYSTEM"
        g_key = u_display.strip().lower() or "system"
        grp = groups_map.get(g_key)
        if grp is None:
            grp = {
                "username": u_display,
                "identity_id": ev.get("identity_id"),
                "full_name": ev.get("full_name"),
                "full_name_th": ev.get("full_name_th"),
                "department": ev.get("department"),
                "employee_id": ev.get("employee_id"),
                "is_active_in_ad": ev.get("is_active_in_ad"),
                "hr_status": ev.get("hr_status"),
                "resignation_date": ev.get("resignation_date"),
                "categories": [],
                "affected_systems": [],
                "affected_folders": [],
                "total_events": 0,
                "created_count": 0,
                "disabled_count": 0,
                "enabled_count": 0,
                "governance_count": 0,
                "file_share_count": 0,
                "failed_count": 0,
                "latest_at": ev["timestamp"],
                "latest_at_bkk": ev["timestamp_bkk"],
                "latest_day_group": ev["day_group"],
                "headline_th": "",
                "events": [],
            }
            groups_map[g_key] = grp

        grp["total_events"] += 1
        cat = ev["category"]
        if cat not in grp["categories"]:
            grp["categories"].append(cat)
        if ev["system_code"] not in grp["affected_systems"]:
            grp["affected_systems"].append(ev["system_code"])
        if ev.get("root_folder_name") and ev["root_folder_name"] not in grp["affected_folders"]:
            grp["affected_folders"].append(ev["root_folder_name"])

        if cat == "CREATED":
            grp["created_count"] += 1
        elif cat == "DISABLED":
            grp["disabled_count"] += 1
        elif cat == "ENABLED":
            grp["enabled_count"] += 1
        elif cat == "GOVERNANCE":
            grp["governance_count"] += 1
        elif cat == "FILE_SHARE":
            grp["file_share_count"] += 1
        if ev["status"] in FAILED_STATUSES:
            grp["failed_count"] += 1

        if ev["timestamp"] > grp["latest_at"]:
            grp["latest_at"] = ev["timestamp"]
            grp["latest_at_bkk"] = ev["timestamp_bkk"]
            grp["latest_day_group"] = ev["day_group"]

        grp["events"].append(ev)

    grouped_by_account: List[Dict[str, Any]] = []
    for grp in groups_map.values():
        grp["headline_th"] = _build_group_headline(grp)
        grouped_by_account.append(grp)
    grouped_by_account.sort(key=lambda g: g["latest_at"], reverse=True)

    # 9. Action Required snapshot (strictly no Spoke Online/Offline health status)
    discrepancies = find_account_discrepancies(db)
    hr_ghost_count = sum(1 for d in discrepancies if (getattr(d, "ghost_type", "AD_GHOST") or "AD_GHOST") == "HR_GHOST")
    ad_ghost_count = len(discrepancies) - hr_ghost_count

    humansoft_enabled = False
    humansoft_pending_disable = 0
    humansoft_new_hire = 0
    try:
        from app.services.humansoft_sync_service import get_humansoft_digest_summary
        hs_sum = get_humansoft_digest_summary(db)
        if hs_sum and hs_sum.get("enabled"):
            humansoft_enabled = True
            counts = hs_sum.get("counts") or {}
            humansoft_pending_disable = int(counts.get("pending_disable") or 0)
            humansoft_new_hire = int(counts.get("new_hire") or 0)
    except Exception as exc:
        logger.debug("HumanSoft action summary skipped: %s", exc)

    fs_stale_risk = 0
    try:
        from app.services.file_share_service import get_file_share_digest_summary
        fs_sum = get_file_share_digest_summary(db, hours=24)
        if fs_sum:
            fs_stale_risk = int(fs_sum.get("stale_risk_count") or 0)
    except Exception as exc:
        logger.debug("File Share action summary skipped: %s", exc)

    action_required = {
        "ghost_accounts_count": len(discrepancies),
        "ad_ghost_count": ad_ghost_count,
        "hr_ghost_count": hr_ghost_count,
        "failed_changes_count": failed_count,
        "humansoft_enabled": humansoft_enabled,
        "humansoft_pending_disable_count": humansoft_pending_disable,
        "humansoft_new_hire_count": humansoft_new_hire,
        "file_share_stale_risk_count": fs_stale_risk,
    }

    report: Dict[str, Any] = {
        "window": {
            "range_key": window["range_key"],
            "label_th": window["label_th"],
            "from_bkk": window["from_bkk"],
            "to_bkk": window["to_bkk"],
            "start_iso": start_utc.isoformat(),
            "end_iso": end_utc.isoformat(),
            "today_date_str": today_date_str,
            "yesterday_date_str": yesterday_date_str,
        },
        "summary": summary,
        "action_required": action_required,
        "by_system": by_system,
        "grouped_by_account": grouped_by_account,
        "timeline": filtered_events,
        "filtered_total": len(filtered_events),
        "text_summary": "",
    }
    report["text_summary"] = _build_text_summary(report)
    return report


def build_account_changes_export_xlsx(report: Dict[str, Any]) -> bytes:
    """Export the Account & File Share Change Report as a styled 2-sheet Excel workbook."""
    wb = Workbook()
    header_fill = PatternFill(start_color="0B1329", end_color="0B1329", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=10)
    thin_side = Side(style="thin", color="CBD5E1")
    border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    cat_fills = {
        "CREATED": PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid"),
        "DISABLED": PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid"),
        "ENABLED": PatternFill(start_color="DBEAFE", end_color="DBEAFE", fill_type="solid"),
        "GOVERNANCE": PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid"),
        "FILE_SHARE": PatternFill(start_color="E0E7FF", end_color="E0E7FF", fill_type="solid"),
    }

    # Sheet 1: Summary by Account
    ws_sum = wb.active
    ws_sum.title = "Summary by Account"
    sum_headers = [
        "Username",
        "ชื่อ-สกุล",
        "ชื่อ-สกุล (ไทย)",
        "แผนก",
        "รหัสพนักงาน",
        "สถานะ AD",
        "สถานะ HR",
        "จำนวนเหตุการณ์",
        "สร้างใหม่",
        "ปิด/ลาออก",
        "เปิดคืน",
        "ควบคุมสิทธิ์",
        "File Share",
        "ระบบที่เกี่ยวข้อง",
        "สรุปการเปลี่ยนแปลง",
        "ล่าสุดเมื่อ",
    ]
    ws_sum.append(sum_headers)
    for col_idx in range(1, len(sum_headers) + 1):
        cell = ws_sum.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border
    ws_sum.row_dimensions[1].height = 24
    ws_sum.freeze_panes = "A2"

    for r_idx, grp in enumerate(report.get("grouped_by_account") or [], start=2):
        ad_txt = "-" if grp.get("is_active_in_ad") is None else ("Active" if grp["is_active_in_ad"] else "Disabled")
        ws_sum.append([
            grp["username"],
            grp.get("full_name") or "-",
            grp.get("full_name_th") or "-",
            grp.get("department") or "-",
            grp.get("employee_id") or "-",
            ad_txt,
            grp.get("hr_status") or "-",
            grp["total_events"],
            grp["created_count"],
            grp["disabled_count"],
            grp["enabled_count"],
            grp["governance_count"],
            grp["file_share_count"],
            ", ".join(grp["affected_systems"]),
            grp["headline_th"],
            grp["latest_at_bkk"],
        ])
        fill = cat_fills.get("DISABLED") if grp["disabled_count"] > 0 else (
            cat_fills.get("CREATED") if grp["created_count"] > 0 else (
                cat_fills.get("FILE_SHARE") if grp["file_share_count"] > 0 else None
            )
        )
        for c_idx in range(1, len(sum_headers) + 1):
            cell = ws_sum.cell(row=r_idx, column=c_idx)
            cell.border = border
            cell.font = Font(size=10)
            if fill and c_idx in (1, 15):
                cell.fill = fill

    sum_widths = [18, 24, 24, 18, 13, 11, 14, 13, 10, 10, 10, 12, 11, 24, 48, 17]
    for idx, w in enumerate(sum_widths, start=1):
        ws_sum.column_dimensions[get_column_letter(idx)].width = w

    # Sheet 2: All Change Events
    ws_ev = wb.create_sheet(title="All Change Events")
    ev_headers = [
        "วัน-เวลา (ICT)",
        "ประเภท",
        "Action / Event",
        "Event ID",
        "Username",
        "ชื่อ-สกุล",
        "แผนก",
        "ระบบ",
        "โฟลเดอร์ (File Share)",
        "ค่าเดิม",
        "ค่าใหม่",
        "ผู้ดำเนินการ",
        "แหล่งที่มา",
        "IP Address",
        "สถานะ",
        "รายละเอียด",
    ]
    ws_ev.append(ev_headers)
    for col_idx in range(1, len(ev_headers) + 1):
        cell = ws_ev.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border
    ws_ev.row_dimensions[1].height = 24
    ws_ev.freeze_panes = "A2"

    for r_idx, ev in enumerate(report.get("timeline") or [], start=2):
        ws_ev.append([
            ev["timestamp_bkk"],
            ev["category_label"],
            ev["change_type"],
            ev.get("event_id") or "-",
            ev["target_username"],
            ev.get("full_name_th") or ev.get("full_name") or "-",
            ev.get("department") or "-",
            ev["system_name"],
            ev.get("folder_path") or "-",
            ev.get("previous_value") or "-",
            ev.get("new_value") or "-",
            ev["actor"],
            ev["actor_source_label"],
            ev.get("ip_address") or "-",
            ev["status"],
            ev["reason"],
        ])
        fill = cat_fills.get(ev["category"])
        for c_idx in range(1, len(ev_headers) + 1):
            cell = ws_ev.cell(row=r_idx, column=c_idx)
            cell.border = border
            cell.font = Font(size=10)
            if fill and c_idx == 2:
                cell.fill = fill

    ev_widths = [17, 20, 26, 9, 18, 24, 18, 22, 30, 15, 15, 20, 18, 16, 12, 48]
    for idx, w in enumerate(ev_widths, start=1):
        ws_ev.column_dimensions[get_column_letter(idx)].width = w

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_account_changes_export_csv(report: Dict[str, Any]) -> bytes:
    """Export the Account & File Share Change Report timeline as UTF-8 BOM CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "วัน-เวลา (ICT)",
        "ประเภท",
        "Action / Event",
        "Event ID",
        "Username",
        "ชื่อ-สกุล",
        "แผนก",
        "ระบบ",
        "โฟลเดอร์ (File Share)",
        "ค่าเดิม",
        "ค่าใหม่",
        "ผู้ดำเนินการ",
        "แหล่งที่มา",
        "IP Address",
        "สถานะ",
        "รายละเอียด",
    ])
    for ev in report.get("timeline") or []:
        writer.writerow([
            ev["timestamp_bkk"],
            ev["category_label"],
            ev["change_type"],
            ev.get("event_id") or "-",
            ev["target_username"],
            ev.get("full_name_th") or ev.get("full_name") or "-",
            ev.get("department") or "-",
            ev["system_name"],
            ev.get("folder_path") or "-",
            ev.get("previous_value") or "-",
            ev.get("new_value") or "-",
            ev["actor"],
            ev["actor_source_label"],
            ev.get("ip_address") or "-",
            ev["status"],
            ev["reason"],
        ])
    return buf.getvalue().encode("utf-8-sig")
