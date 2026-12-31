"""
File Share Access Governance Service (Read-Only Monitor for \\\\wa-files).

Design Principles:
- Strictly READ-ONLY: Never writes ACLs or modifies AD groups on the file server.
- Supports 2 folder levels (Depth 1 & Depth 2) and both Direct User ACEs and AD Groups.
- Detects GRANTED, REVOKED (direct ACE removal or removal from AD group),
  LEVEL_CHANGED, FOLDER_ADDED, and FOLDER_REMOVED across sync runs.
- Fail-Closed: Rejects empty wipes when >= 5 active folders already exist unless explicitly overridden.
- Encrypts Agent API Key at rest with Fernet (derived from settings.SECRET_KEY).
"""
import base64
import csv
import hashlib
import hmac
import io
import json
import logging
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from cryptography.fernet import Fernet, InvalidToken
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from sqlalchemy import desc, func, or_
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.core.config import settings
from app.models.audit import IamAuditLog
from app.models.file_share import (
    FileShareChangeLog,
    FileShareFolder,
    FileSharePermission,
    FileShareSyncRun,
)
from app.models.identity import MasterIdentity
from app.models.setting import SystemSetting
from app.schemas.file_share import (
    AgentPermissionEntryIn,
    FileShareAgentSyncRequest,
)

logger = logging.getLogger("ciam.file_share")

FILE_SHARE_CONFIG_KEY = "file_share_agent_config"
BANGKOK_TZ = timezone(timedelta(hours=7))

ACCESS_LEVEL_RANK: Dict[str, int] = {
    "LIST_ONLY": 1,
    "READ_ONLY": 2,
    "MODIFY": 3,
    "FULL_ACCESS": 4,
    "DENY": 99,
}

ACCESS_LEVEL_LABELS_TH: Dict[str, str] = {
    "FULL_ACCESS": "Full Access",
    "MODIFY": "Read / Write",
    "READ_ONLY": "Read Only",
    "LIST_ONLY": "List Only",
    "DENY": "Deny (ปฏิเสธ)",
}


def _format_relative_folder_label(root_folder_name: str, folder_name: str, depth: int) -> str:
    """Return clean folder path without \\\\wa-files\\ prefix (e.g., 'Depart IT' or 'Depart IT\\00_PDPA')."""
    if depth >= 2 and folder_name and folder_name.lower() != root_folder_name.lower():
        return f"{root_folder_name}\\{folder_name}"
    return root_folder_name

CHANGE_TYPE_LABELS_TH: Dict[str, str] = {
    "GRANTED": "เพิ่มสิทธิ์ใหม่",
    "REVOKED": "ถอดถอน/ยกเลิกสิทธิ์",
    "LEVEL_CHANGED": "เปลี่ยนระดับสิทธิ์",
    "FOLDER_ADDED": "เพิ่มโฟลเดอร์ใหม่",
    "FOLDER_REMOVED": "ลบ/ปิดโฟลเดอร์",
}

RISK_LABELS_TH: Dict[str, str] = {
    "RESIGNED_HR": "HR แจ้งลาออกแล้ว",
    "AD_DISABLED": "บัญชี AD ปิดใช้งาน",
    "ORPHAN_SID": "Orphan SID (ถูกลบจาก AD)",
    "DIRECT_USER_ACE": "ให้สิทธิ์ตรงรายบุคคล",
    "EVERYONE_WRITE": "Everyone/Auth Users เขียนได้",
    "NON_ADMIN_FULL_ACCESS": "ผู้ใช้ทั่วไปได้ Full Access",
    "CROSS_DEPARTMENT": "สิทธิ์ข้ามแผนก",
}

DEFAULT_EXCLUDED_PRINCIPALS = [
    "NT AUTHORITY\\SYSTEM",
    "BUILTIN\\Administrators",
    "CREATOR OWNER",
    "NT SERVICE\\TrustedInstaller",
    "BUILTIN\\Server Operators",
    "BUILTIN\\Backup Operators",
]

SPECIAL_GROUP_KEYWORDS = {
    "everyone",
    "authenticated users",
    "domain users",
    "builtin\\users",
    "nt authority\\authenticated users",
    "users",
}

ADMIN_GROUPS_LOWER = {
    "domain admins",
    "enterprise admins",
    "administrators",
    "it",
    "it admin",
}

ADMIN_USERNAMES_LOWER = {
    "administrator",
    "admin",
    "system",
}


def _resolve_folder_names(
    folder_path: str,
    share_name: Optional[str],
    root_folder_name: Optional[str],
    folder_name: Optional[str],
    depth: int,
) -> Tuple[str, str]:
    """Ensure root_folder_name and folder_name are never blank (guards against PowerShell 5.1 Split-Path UNC bug)."""
    norm_path = _normalize_folder_path(folder_path)
    parts = [p.strip() for p in norm_path.lstrip("\\").split("\\") if p.strip()]
    resolved_root = (root_folder_name or "").strip()
    if not resolved_root:
        s_clean = (share_name or "").strip()
        if s_clean:
            resolved_root = s_clean
        elif len(parts) >= 2:
            resolved_root = parts[1]
        elif parts:
            resolved_root = parts[-1]
        else:
            resolved_root = "ROOT"
    resolved_name = (folder_name or "").strip()
    if not resolved_name:
        if int(depth) <= 1:
            resolved_name = resolved_root
        elif parts:
            resolved_name = parts[-1]
        else:
            resolved_name = resolved_root
    return (resolved_root[:255], resolved_name[:255])

DEFAULT_FILE_SHARE_CONFIG: Dict[str, Any] = {
    "enabled": True,
    "server_name": "wa-files",
    "root_path": r"\\wa-files",
    "max_depth": 2,
    "schedule_hint": "03:30",
    "excluded_folders": ["$RECYCLE.BIN", "System Volume Information", "DfsrPrivate"],
    "excluded_principals": list(DEFAULT_EXCLUDED_PRINCIPALS),
    "include_in_daily_digest": True,
    "api_key_encrypted": "",
    "api_key_hash": "",
    "api_key_preview": "",
    "last_sync_at": None,
    "last_sync_status": None,
    "last_sync_summary": None,
}

SID_PATTERN = re.compile(r"^S-1-\d+(-\d+)+$", re.IGNORECASE)


class FileShareEmptySyncBlockedError(RuntimeError):
    """Raised when an agent submits an empty folder list while active folders exist."""


# ---------------------------------------------------------------------------
# Crypto & Config Helpers
# ---------------------------------------------------------------------------

def _get_fernet() -> Fernet:
    digest = hashlib.sha256((settings.SECRET_KEY or "ciam-fallback-secret").encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def _encrypt_secret(plain: str) -> str:
    if not plain:
        return ""
    return _get_fernet().encrypt(plain.encode("utf-8")).decode("utf-8")


def _decrypt_secret(token: str) -> str:
    if not token:
        return ""
    try:
        return _get_fernet().decrypt(token.encode("utf-8")).decode("utf-8")
    except (InvalidToken, Exception):
        return ""


def _hash_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def _mask_key(raw_key: str) -> str:
    if not raw_key:
        return ""
    if len(raw_key) <= 12:
        return "****"
    return f"{raw_key[:10]}...{raw_key[-4:]}"


def _load_raw_config(db: Session) -> Tuple[Optional[SystemSetting], Dict[str, Any]]:
    setting = db.query(SystemSetting).filter_by(setting_key=FILE_SHARE_CONFIG_KEY).first()
    merged = dict(DEFAULT_FILE_SHARE_CONFIG)
    if setting and isinstance(setting.setting_value, dict):
        merged.update(setting.setting_value)
    return setting, merged


def _save_raw_config(db: Session, setting: Optional[SystemSetting], value: Dict[str, Any]) -> None:
    if not setting:
        setting = SystemSetting(
            setting_key=FILE_SHARE_CONFIG_KEY,
            setting_value=dict(value),
            description="Read-only File Share Access Governance agent configuration (wa-files)",
        )
        db.add(setting)
    else:
        setting.setting_value = dict(value)
        flag_modified(setting, "setting_value")
    db.commit()


def ensure_file_share_api_key(db: Session) -> str:
    """Return existing decrypted API key or auto-generate a new one if unset."""
    setting, cfg = _load_raw_config(db)
    existing_plain = _decrypt_secret(cfg.get("api_key_encrypted") or "")
    if existing_plain:
        return existing_plain
    new_key = f"sec_fs_agent_{secrets.token_hex(16)}"
    cfg["api_key_encrypted"] = _encrypt_secret(new_key)
    cfg["api_key_hash"] = _hash_key(new_key)
    cfg["api_key_preview"] = _mask_key(new_key)
    _save_raw_config(db, setting, cfg)
    return new_key


def verify_file_share_api_key(db: Session, candidate_key: Optional[str]) -> bool:
    """Constant-time verification of the on-premise agent API key."""
    if not candidate_key or not candidate_key.strip():
        return False
    _, cfg = _load_raw_config(db)
    if not cfg.get("enabled", True):
        return False
    stored_hash = cfg.get("api_key_hash") or ""
    if not stored_hash:
        return False
    cand_hash = _hash_key(candidate_key.strip())
    return hmac.compare_digest(stored_hash, cand_hash)


def rotate_file_share_api_key(db: Session, actor_username: str, client_ip: str) -> Dict[str, str]:
    setting, cfg = _load_raw_config(db)
    new_key = f"sec_fs_agent_{secrets.token_hex(16)}"
    cfg["api_key_encrypted"] = _encrypt_secret(new_key)
    cfg["api_key_hash"] = _hash_key(new_key)
    cfg["api_key_preview"] = _mask_key(new_key)
    _save_raw_config(db, setting, cfg)

    db.add(IamAuditLog(
        actor_username=actor_username,
        action_type="FILE_SHARE_KEY_ROTATED",
        target_username=cfg.get("server_name") or "wa-files",
        affected_app_code="FILE_SHARE",
        execution_mode="ADMIN_CONFIG",
        ip_address=client_ip,
        status="SUCCESS",
        reason="หมุนเวียน API Key สำหรับ File Share Agent (wa-files)",
    ))
    db.commit()
    return {"api_key": new_key, "api_key_masked": cfg["api_key_preview"]}


def get_file_share_config(db: Session) -> Dict[str, Any]:
    _, cfg = _load_raw_config(db)
    has_key = bool(cfg.get("api_key_hash"))
    last_sync_raw = cfg.get("last_sync_at")
    last_sync_dt = None
    if last_sync_raw:
        try:
            last_sync_dt = datetime.fromisoformat(str(last_sync_raw).replace("Z", "+00:00"))
        except Exception:
            last_sync_dt = None
    return {
        "enabled": bool(cfg.get("enabled", True)),
        "server_name": str(cfg.get("server_name") or "wa-files"),
        "root_path": str(cfg.get("root_path") or r"\\wa-files"),
        "max_depth": 2,
        "schedule_hint": str(cfg.get("schedule_hint") or "03:30"),
        "excluded_folders": list(cfg.get("excluded_folders") or []),
        "excluded_principals": list(cfg.get("excluded_principals") or []),
        "include_in_daily_digest": bool(cfg.get("include_in_daily_digest", True)),
        "has_api_key": has_key,
        "api_key_masked": str(cfg.get("api_key_preview") or ""),
        "last_sync_at": last_sync_dt,
        "last_sync_status": cfg.get("last_sync_status"),
        "last_sync_summary": cfg.get("last_sync_summary"),
    }


def save_file_share_config(
    db: Session,
    update_data: Dict[str, Any],
    actor_username: str,
    client_ip: str,
) -> Dict[str, Any]:
    setting, cfg = _load_raw_config(db)
    if update_data.get("enabled") is not None:
        cfg["enabled"] = bool(update_data["enabled"])
    if update_data.get("server_name") is not None and str(update_data["server_name"]).strip():
        cfg["server_name"] = str(update_data["server_name"]).strip()[:100]
    if update_data.get("root_path") is not None and str(update_data["root_path"]).strip():
        cfg["root_path"] = str(update_data["root_path"]).strip()[:500]
    if update_data.get("schedule_hint") is not None and str(update_data["schedule_hint"]).strip():
        cfg["schedule_hint"] = str(update_data["schedule_hint"]).strip()[:20]
    if update_data.get("excluded_folders") is not None:
        cfg["excluded_folders"] = [
            str(x).strip() for x in update_data["excluded_folders"] if str(x).strip()
        ]
    if update_data.get("excluded_principals") is not None:
        cfg["excluded_principals"] = [
            str(x).strip() for x in update_data["excluded_principals"] if str(x).strip()
        ]
    if update_data.get("include_in_daily_digest") is not None:
        cfg["include_in_daily_digest"] = bool(update_data["include_in_daily_digest"])

    _save_raw_config(db, setting, cfg)
    db.add(IamAuditLog(
        actor_username=actor_username,
        action_type="FILE_SHARE_CONFIG_UPDATED",
        target_username=cfg["server_name"],
        affected_app_code="FILE_SHARE",
        execution_mode="ADMIN_CONFIG",
        ip_address=client_ip,
        status="SUCCESS",
        reason=f"อัปเดตการตั้งค่า File Share Monitor ({cfg['root_path']})",
    ))
    db.commit()
    return get_file_share_config(db)


# ---------------------------------------------------------------------------
# Normalization, Effective Access & Risk Analysis Helpers
# ---------------------------------------------------------------------------

def _to_utc_aware(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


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


def _strip_domain(name: str) -> str:
    clean = (name or "").strip()
    if "\\" in clean:
        clean = clean.split("\\", 1)[-1].strip()
    if "@" in clean:
        clean = clean.split("@", 1)[0].strip()
    return clean


def _normalize_folder_path(raw_path: str) -> str:
    p = (raw_path or "").strip().replace("/", "\\")
    # Preserve leading UNC double backslash \\server\share
    if p.startswith("\\\\"):
        body = re.sub(r"\\+", r"\\", p[2:]).rstrip("\\")
        return f"\\\\{body}"
    return re.sub(r"\\+", r"\\", p).rstrip("\\")


def normalize_access_level(
    access_level: Optional[str] = None,
    raw_rights: Optional[str] = None,
    access_control_type: Optional[str] = "Allow",
) -> str:
    """Normalize Windows NTFS/SMB rights to standard 5-tier access levels."""
    if str(access_control_type or "").strip().lower() == "deny":
        return "DENY"

    al = str(access_level or "").strip().upper().replace("-", "_").replace(" ", "_")
    if al in {"DENY", "FULL_ACCESS", "MODIFY", "READ_ONLY", "LIST_ONLY"}:
        return al
    if al in {"FULL", "FULLCONTROL", "FULL_CONTROL"}:
        return "FULL_ACCESS"
    if al in {"CHANGE", "READ_WRITE", "READWRITE", "WRITE", "RW"}:
        return "MODIFY"
    if al in {"READ", "READ_AND_EXECUTE", "READANDEXECUTE", "RO"}:
        return "READ_ONLY"
    if al in {"LIST", "LIST_DIRECTORY", "LISTDIRECTORY", "TRAVERSE"}:
        return "LIST_ONLY"

    raw_low = str(raw_rights or "").lower()
    if "fullcontrol" in raw_low or "full control" in raw_low or "full" == raw_low.strip():
        return "FULL_ACCESS"
    if (
        "modify" in raw_low
        or "write" in raw_low
        or "delete" in raw_low
        or "change" in raw_low
        or "appenddata" in raw_low
        or "createdirectories" in raw_low
        or "createfiles" in raw_low
    ):
        return "MODIFY"
    if "readandexecute" in raw_low or "readextendedattributes" in raw_low or "read" in raw_low:
        return "READ_ONLY"
    if "listdirectory" in raw_low or "traverse" in raw_low:
        return "LIST_ONLY"
    return "READ_ONLY"


def cap_by_share_permission(ntfs_level: str, share_level_raw: Optional[str]) -> str:
    """Effective access is the stricter intersection of NTFS ACL and SMB Share permission."""
    if not share_level_raw or not str(share_level_raw).strip():
        return ntfs_level
    share_norm = normalize_access_level(access_level=share_level_raw, raw_rights=share_level_raw)
    if ntfs_level == "DENY" or share_norm == "DENY":
        return "DENY"
    if ACCESS_LEVEL_RANK.get(share_norm, 4) < ACCESS_LEVEL_RANK.get(ntfs_level, 2):
        return share_norm
    return ntfs_level


def _classify_principal(entry: AgentPermissionEntryIn) -> Tuple[str, Optional[str], str]:
    """Return (principal_type, normalized_username, principal_key)."""
    pname = (entry.principal_name or "").strip()
    psid = (entry.principal_sid or "").strip() or None
    uname_raw = (entry.username or "").strip()
    p_type = (entry.principal_type or "").strip().upper()

    if p_type == "ORPHAN_SID" or SID_PATTERN.match(pname) or (not pname and psid and SID_PATTERN.match(psid)):
        sid_val = psid or pname
        return "ORPHAN_SID", None, f"sid:{sid_val.lower()}"

    stripped_p = _strip_domain(pname).lower()
    if p_type == "SPECIAL_GROUP" or pname.lower() in SPECIAL_GROUP_KEYWORDS or stripped_p in SPECIAL_GROUP_KEYWORDS:
        label = stripped_p or pname.lower()
        return "SPECIAL_GROUP", None, f"special:{label}"

    clean_user = _strip_domain(uname_raw or pname).lower()
    if not clean_user:
        fallback_key = (psid or pname).lower()
        return "ORPHAN_SID", None, f"sid:{fallback_key}"
    return "USER", clean_user, f"user:{clean_user}"


def _is_excluded_principal(principal_name: str, excluded_lower: set) -> bool:
    pn_low = (principal_name or "").strip().lower()
    if pn_low in excluded_lower:
        return True
    stripped = _strip_domain(principal_name).lower()
    return stripped in excluded_lower


def merge_entries_per_folder(
    entries: List[AgentPermissionEntryIn],
    excluded_principals: List[str],
) -> Dict[str, Dict[str, Any]]:
    """
    Consolidate multiple ACEs (Direct + multiple AD Groups) for the same principal
    on a single folder into one effective access record.
    """
    excluded_lower = {p.strip().lower() for p in excluded_principals if p and p.strip()}
    for p in list(excluded_lower):
        excluded_lower.add(_strip_domain(p).lower())

    merged: Dict[str, Dict[str, Any]] = {}
    for entry in entries:
        if _is_excluded_principal(entry.principal_name, excluded_lower):
            continue
        p_type, clean_user, p_key = _classify_principal(entry)
        if p_type == "USER" and clean_user and _is_excluded_principal(clean_user, excluded_lower):
            continue

        ntfs_level = normalize_access_level(
            access_level=entry.access_level,
            raw_rights=entry.raw_rights,
            access_control_type=entry.access_control_type,
        )
        effective_level = cap_by_share_permission(ntfs_level, entry.share_permission)
        src = "GROUP" if (entry.via_group or str(entry.access_source or "").upper() == "GROUP") else "DIRECT"
        grp = (entry.via_group or "").strip() or None

        existing = merged.get(p_key)
        if not existing:
            merged[p_key] = {
                "principal_key": p_key,
                "principal_type": p_type,
                "username": _strip_domain(entry.username or entry.principal_name) if p_type == "USER" else None,
                "principal_name": entry.principal_name.strip() or (entry.principal_sid or p_key),
                "principal_sid": (entry.principal_sid or "").strip() or None,
                "access_level": effective_level,
                "raw_rights": (entry.raw_rights or "").strip()[:255] or None,
                "sources": {src},
                "via_groups": {grp} if grp else set(),
                "is_inherited": bool(entry.is_inherited),
                "share_permission": (entry.share_permission or "").strip()[:30] or None,
            }
        else:
            existing["sources"].add(src)
            if grp:
                existing["via_groups"].add(grp)
            existing["is_inherited"] = existing["is_inherited"] and bool(entry.is_inherited)
            if not existing["principal_sid"] and entry.principal_sid:
                existing["principal_sid"] = entry.principal_sid.strip()
            if not existing["share_permission"] and entry.share_permission:
                existing["share_permission"] = entry.share_permission.strip()[:30]

            cur_rank = ACCESS_LEVEL_RANK.get(existing["access_level"], 0)
            new_rank = ACCESS_LEVEL_RANK.get(effective_level, 0)
            if effective_level == "DENY" or (existing["access_level"] != "DENY" and new_rank > cur_rank):
                existing["access_level"] = effective_level
                if entry.raw_rights:
                    existing["raw_rights"] = entry.raw_rights.strip()[:255]

    out: Dict[str, Dict[str, Any]] = {}
    for p_key, item in merged.items():
        sources = item["sources"]
        if "DIRECT" in sources and "GROUP" in sources:
            acc_src = "BOTH"
        elif "GROUP" in sources:
            acc_src = "GROUP"
        else:
            acc_src = "DIRECT"
        out[p_key] = {
            "principal_key": p_key,
            "principal_type": item["principal_type"],
            "username": item["username"],
            "principal_name": item["principal_name"],
            "principal_sid": item["principal_sid"],
            "access_level": item["access_level"],
            "raw_rights": item["raw_rights"],
            "access_source": acc_src,
            "via_groups": sorted(item["via_groups"]),
            "is_inherited": item["is_inherited"],
            "share_permission": item["share_permission"],
        }
    return out


def _folder_matches_department(root_folder_name: str, user_department: Optional[str]) -> bool:
    """Heuristic check whether a user's AD OU/department plausibly matches a root folder name."""
    if not user_department or not root_folder_name:
        return True
    dept_low = user_department.strip().lower()
    folder_low = root_folder_name.strip().lower()
    if dept_low in {
        "it",
        "executive",
        "management",
        "admin",
        "administration",
        "md",
        "ceo",
        "ho",
        "head office",
        "system",
        "ops",
    }:
        return True
    # Common department keyword pairs
    aliases = [
        ("it", "information technology"),
        ("hr", "human resource"),
        ("pu", "purchasing"),
        ("ac", "accounting"),
        ("ac", "account"),
        ("acc", "accounting"),
        ("fin", "finance"),
        ("wh", "warehouse"),
        ("qa", "quality"),
        ("qc", "quality"),
        ("sale", "sales"),
        ("mkt", "marketing"),
        ("pd", "production"),
        ("eng", "engineering"),
        ("log", "logistic"),
    ]
    dept_tokens = {t for t in re.split(r"[^a-z0-9ก-๙]+", dept_low) if len(t) >= 2}
    folder_tokens = {t for t in re.split(r"[^a-z0-9ก-๙]+", folder_low) if len(t) >= 2}
    if dept_tokens & folder_tokens:
        return True
    if dept_low in folder_low or folder_low in dept_low:
        return True
    for a, b in aliases:
        if (a in dept_low or b in dept_low) and (a in folder_low or b in folder_low):
            return True
    return False


def compute_risk_flags(
    entry: Dict[str, Any],
    identity: Optional[MasterIdentity],
    root_folder_name: str,
) -> List[str]:
    flags: List[str] = []
    p_type = entry["principal_type"]
    acc_level = entry["access_level"]
    acc_src = entry["access_source"]
    via_groups_low = {g.lower() for g in entry.get("via_groups", [])}

    if p_type == "ORPHAN_SID":
        flags.append("ORPHAN_SID")
        return flags

    if p_type == "SPECIAL_GROUP":
        if acc_level in {"MODIFY", "FULL_ACCESS"}:
            flags.append("EVERYONE_WRITE")
        return flags

    if identity is not None:
        if getattr(identity, "hr_status", "ACTIVE") == "RESIGNED":
            flags.append("RESIGNED_HR")
        is_approved_local = bool(
            getattr(identity, "is_approved_exception", False)
            and (getattr(identity, "exception_type", "") or "").upper() in {"LOCAL_ACCOUNT", "SERVICE_ACCOUNT"}
        )
        if not identity.is_active_in_ad and not is_approved_local:
            flags.append("AD_DISABLED")

    if acc_src in {"DIRECT", "BOTH"} and acc_level != "DENY":
        flags.append("DIRECT_USER_ACE")

    entry_user_low = (entry.get("username") or "").strip().lower()
    entry_principal_low = _strip_domain(entry.get("principal_name") or "").lower()
    is_admin_member = (
        bool(via_groups_low & ADMIN_GROUPS_LOWER)
        or entry_user_low in ADMIN_USERNAMES_LOWER
        or entry_principal_low in ADMIN_USERNAMES_LOWER
        or (identity is not None and (identity.department or "").strip().lower() in {"it", "executive"})
    )
    if acc_level == "FULL_ACCESS" and not is_admin_member:
        flags.append("NON_ADMIN_FULL_ACCESS")

    if (
        identity is not None
        and identity.department
        and acc_level != "DENY"
        and root_folder_name.lower() not in {"public", "share", "common", "general", "all"}
        and not _folder_matches_department(root_folder_name, identity.department)
    ):
        flags.append("CROSS_DEPARTMENT")

    return flags


def _format_level_th(level: Optional[str]) -> str:
    if not level:
        return "-"
    return ACCESS_LEVEL_LABELS_TH.get(level, level)


# ---------------------------------------------------------------------------
# Snapshot Ingestion & Diff Engine (Read-Only Monitoring)
# ---------------------------------------------------------------------------

def ingest_file_share_snapshot(
    db: Session,
    payload: FileShareAgentSyncRequest,
    client_ip: str = "127.0.0.1",
) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    server_name = (payload.server_name or "wa-files").strip()[:100]
    root_path = _normalize_folder_path(payload.root_path or rf"\\{server_name}")
    run_code = f"FS-{now.strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6].upper()}"

    setting, cfg = _load_raw_config(db)
    excluded_folders_low = {f.strip().lower() for f in (cfg.get("excluded_folders") or []) if f and f.strip()}
    excluded_principals = list(cfg.get("excluded_principals") or DEFAULT_EXCLUDED_PRINCIPALS)

    # Filter & deduplicate incoming folders (depth 1 or 2 only)
    dedup_folders: Dict[str, Any] = {}
    for f in payload.folders:
        if f.depth not in (1, 2):
            continue
        norm_path = _normalize_folder_path(f.folder_path)
        if not norm_path:
            continue
        resolved_root, resolved_name = _resolve_folder_names(
            norm_path, f.share_name, f.root_folder_name, f.folder_name, int(f.depth)
        )
        f_name_low = resolved_name.lower()
        root_name_low = resolved_root.lower()
        if f_name_low in excluded_folders_low or root_name_low in excluded_folders_low:
            continue
        dedup_folders[norm_path.lower()] = (norm_path, resolved_root, resolved_name, f)

    existing_active_folders = (
        db.query(FileShareFolder)
        .filter(
            func.lower(FileShareFolder.server_name) == server_name.lower(),
            FileShareFolder.is_active == True,
        )
        .all()
    )

    # Fail-Closed Guard against accidental empty snapshot wiping tracked permissions
    if len(dedup_folders) == 0 and len(existing_active_folders) >= 5 and not payload.allow_empty_wipe:
        err_msg = (
            f"ระงับการล้างข้อมูล File Share อัตโนมัติ (Safety Guard): Agent ส่งรายการโฟลเดอร์ว่าง (0 รายการ) "
            f"ขณะที่ระบบมีโฟลเดอร์ที่ติดตามอยู่ {len(existing_active_folders)} โฟลเดอร์"
        )
        run = FileShareSyncRun(
            run_code=run_code,
            server_name=server_name,
            root_path=root_path,
            agent_host=(payload.agent_host or "")[:150] or None,
            status="BLOCKED",
            is_baseline=False,
            duration_ms=int(payload.scan_duration_ms or 0),
            error_message=err_msg,
            started_at=now,
            completed_at=now,
        )
        db.add(run)
        db.add(IamAuditLog(
            actor_username=f"FS_AGENT:{server_name.upper()}",
            action_type="FILE_SHARE_SYNC_EMPTY_BLOCKED",
            target_username=server_name,
            affected_app_code="FILE_SHARE",
            execution_mode="SAFETY_GUARD",
            ip_address=client_ip,
            status="FAILED",
            reason=err_msg,
        ))
        db.commit()
        raise FileShareEmptySyncBlockedError(err_msg)

    prior_success_run = (
        db.query(FileShareSyncRun.id)
        .filter(
            func.lower(FileShareSyncRun.server_name) == server_name.lower(),
            FileShareSyncRun.status == "SUCCESS",
        )
        .first()
    )
    is_baseline = prior_success_run is None

    run = FileShareSyncRun(
        run_code=run_code,
        server_name=server_name,
        root_path=root_path,
        agent_host=(payload.agent_host or "")[:150] or None,
        status="SUCCESS",
        is_baseline=is_baseline,
        duration_ms=int(payload.scan_duration_ms or 0),
        started_at=now,
    )
    db.add(run)
    db.flush()

    # Load MasterIdentity lookup once (by lowercase username and ad_guid)
    all_identities = db.query(MasterIdentity).all()
    ident_by_username: Dict[str, MasterIdentity] = {}
    for ident in all_identities:
        u_low = (ident.username or "").strip().lower()
        if u_low:
            ident_by_username[u_low] = ident

    existing_folders_by_path: Dict[str, FileShareFolder] = {
        (f.folder_path or "").strip().lower(): f
        for f in db.query(FileShareFolder)
        .filter(func.lower(FileShareFolder.server_name) == server_name.lower())
        .all()
    }

    # Pre-seed parent L1 effective permissions so new/deleted L2 inherited ACLs do not emit false-positive diffs
    l1_effective_by_root: Dict[str, Dict[str, str]] = {}
    existing_l1_folders = [f for f in existing_folders_by_path.values() if f.is_active and int(f.depth) == 1]
    if existing_l1_folders:
        l1_fids = [f.id for f in existing_l1_folders]
        l1_root_by_fid = {f.id: f.root_folder_name.lower() for f in existing_l1_folders}
        for p_l1 in db.query(FileSharePermission).filter(FileSharePermission.folder_id.in_(l1_fids)).all():
            r_low = l1_root_by_fid.get(p_l1.folder_id)
            if r_low:
                l1_effective_by_root.setdefault(r_low, {})[p_l1.principal_key] = p_l1.access_level

    granted_count = 0
    revoked_count = 0
    changed_count = 0
    total_entries = 0
    stale_risk_count = 0
    orphan_sid_count = 0
    unique_users: set = set()
    audit_events_to_emit: List[IamAuditLog] = []
    seen_paths_lower: set = set()
    seen_l1_roots: set = set()

    # Deterministic Depth-1-first processing so L1 permissions are updated before L2 children
    ordered_folders = sorted(
        dedup_folders.items(),
        key=lambda kv: (int(kv[1][3].depth), kv[0]),
    )

    for path_low, (norm_path, resolved_root, resolved_name, folder_in) in ordered_folders:
        seen_paths_lower.add(path_low)
        folder = existing_folders_by_path.get(path_low)
        parent_norm = _normalize_folder_path(folder_in.parent_path) if folder_in.parent_path else None
        is_new_folder = False

        if folder is None:
            is_new_folder = True
            folder = FileShareFolder(
                server_name=server_name,
                share_name=(folder_in.share_name or "")[:150] or None,
                root_folder_name=resolved_root,
                folder_name=resolved_name,
                folder_path=norm_path[:500],
                parent_path=parent_norm[:500] if parent_norm else None,
                depth=int(folder_in.depth),
                is_active=True,
                last_seen_at=now,
                created_at=now,
                updated_at=now,
            )
            db.add(folder)
            db.flush()
            existing_folders_by_path[path_low] = folder
            if not is_baseline:
                db.add(FileShareChangeLog(
                    sync_run_id=run.id,
                    change_type="FOLDER_ADDED",
                    server_name=server_name,
                    root_folder_name=folder.root_folder_name,
                    folder_path=folder.folder_path,
                    depth=folder.depth,
                    principal_name="SYSTEM",
                    summary_th=f"ตรวจพบโฟลเดอร์ใหม่: {folder.folder_path}",
                    detected_at=now,
                ))
        else:
            was_inactive = not folder.is_active
            is_new_folder = was_inactive
            folder.share_name = (folder_in.share_name or "")[:150] or folder.share_name
            folder.root_folder_name = resolved_root
            folder.folder_name = resolved_name
            folder.parent_path = parent_norm[:500] if parent_norm else folder.parent_path
            folder.depth = int(folder_in.depth)
            folder.is_active = True
            folder.last_seen_at = now
            folder.updated_at = now
            if was_inactive and not is_baseline:
                db.add(FileShareChangeLog(
                    sync_run_id=run.id,
                    change_type="FOLDER_ADDED",
                    server_name=server_name,
                    root_folder_name=folder.root_folder_name,
                    folder_path=folder.folder_path,
                    depth=folder.depth,
                    principal_name="SYSTEM",
                    summary_th=f"โฟลเดอร์กลับมาออนไลน์/ถูกเปิดติดตามอีกครั้ง: {folder.folder_path}",
                    detected_at=now,
                ))

        merged_entries = merge_entries_per_folder(folder_in.entries, excluded_principals)
        root_low = folder.root_folder_name.lower()
        if int(folder.depth) == 1:
            seen_l1_roots.add(root_low)
            l1_effective_by_root[root_low] = {
                pk: ent["access_level"] for pk, ent in merged_entries.items()
            }

        existing_perms: Dict[str, FileSharePermission] = {
            p.principal_key: p
            for p in db.query(FileSharePermission)
            .filter(FileSharePermission.folder_id == folder.id)
            .all()
        }

        parent_l1_perms = l1_effective_by_root.get(root_low, {})

        # Upsert current permissions & track GRANTED / LEVEL_CHANGED
        for p_key, entry in merged_entries.items():
            matched_ident = (
                ident_by_username.get(entry["username"].lower())
                if entry["principal_type"] == "USER" and entry.get("username")
                else None
            )
            risk_flags = compute_risk_flags(entry, matched_ident, folder.root_folder_name)
            total_entries += 1
            if entry["principal_type"] == "USER" and entry.get("username"):
                unique_users.add(entry["username"].lower())
            # Count actionable risks only (L1 always, L2 only when ACL differs from parent L1)
            is_actionable_entry = (
                int(folder.depth) == 1
                or parent_l1_perms.get(p_key) != entry["access_level"]
            )
            if is_actionable_entry:
                if entry["principal_type"] == "ORPHAN_SID":
                    orphan_sid_count += 1
                if "RESIGNED_HR" in risk_flags or "AD_DISABLED" in risk_flags:
                    stale_risk_count += 1

            via_groups_json = json.dumps(entry["via_groups"], ensure_ascii=False)
            risk_flags_json = json.dumps(risk_flags, ensure_ascii=False)

            existing_p = existing_perms.get(p_key)
            if existing_p is None:
                db.add(FileSharePermission(
                    folder_id=folder.id,
                    principal_key=p_key,
                    principal_type=entry["principal_type"],
                    username=entry["username"],
                    principal_name=entry["principal_name"][:255],
                    principal_sid=entry["principal_sid"],
                    identity_id=matched_ident.id if matched_ident else None,
                    access_level=entry["access_level"],
                    raw_rights=entry["raw_rights"],
                    access_source=entry["access_source"],
                    via_groups=via_groups_json,
                    is_inherited=entry["is_inherited"],
                    share_permission=entry["share_permission"],
                    risk_flags=risk_flags_json,
                    first_seen_at=now,
                    last_seen_at=now,
                    updated_at=now,
                ))
                # Suppress false-positive GRANTED flood when a new L2 subfolder inherits parent L1 permissions
                suppress_inherited_grant = (
                    int(folder.depth) >= 2
                    and is_new_folder
                    and (
                        bool(entry.get("is_inherited"))
                        or parent_l1_perms.get(p_key) == entry["access_level"]
                    )
                )
                if not is_baseline and not suppress_inherited_grant:
                    granted_count += 1
                    summary = (
                        f"เพิ่มสิทธิ์ {_format_level_th(entry['access_level'])} ให้ "
                        f"{entry['username'] or entry['principal_name']} บน {folder.folder_path}"
                    )
                    if entry["via_groups"]:
                        summary += f" (ผ่าน {', '.join(entry['via_groups'][:3])})"
                    db.add(FileShareChangeLog(
                        sync_run_id=run.id,
                        change_type="GRANTED",
                        server_name=server_name,
                        root_folder_name=folder.root_folder_name,
                        folder_path=folder.folder_path,
                        depth=folder.depth,
                        username=entry["username"],
                        principal_name=entry["principal_name"][:255],
                        identity_id=matched_ident.id if matched_ident else None,
                        previous_access_level=None,
                        new_access_level=entry["access_level"],
                        previous_source=None,
                        new_source=entry["access_source"],
                        via_groups=via_groups_json,
                        summary_th=summary[:500],
                        detected_at=now,
                    ))
                    if len(audit_events_to_emit) < 100:
                        audit_events_to_emit.append(IamAuditLog(
                            actor_username=f"FS_AGENT:{server_name.upper()}",
                            action_type="FILE_SHARE_ACCESS_GRANTED",
                            target_username=(entry["username"] or entry["principal_name"])[:100],
                            affected_app_code="FILE_SHARE",
                            previous_status="NONE",
                            new_status=entry["access_level"],
                            execution_mode="READ_ONLY_MONITOR",
                            ip_address=client_ip,
                            status="SUCCESS",
                            reason=summary[:450],
                        ))
            else:
                old_level = existing_p.access_level
                old_source = existing_p.access_source
                existing_p.principal_type = entry["principal_type"]
                existing_p.username = entry["username"]
                existing_p.principal_name = entry["principal_name"][:255]
                existing_p.principal_sid = entry["principal_sid"]
                existing_p.identity_id = matched_ident.id if matched_ident else None
                existing_p.access_level = entry["access_level"]
                existing_p.raw_rights = entry["raw_rights"]
                existing_p.access_source = entry["access_source"]
                existing_p.via_groups = via_groups_json
                existing_p.is_inherited = entry["is_inherited"]
                existing_p.share_permission = entry["share_permission"]
                existing_p.risk_flags = risk_flags_json
                existing_p.last_seen_at = now
                existing_p.updated_at = now

                if not is_baseline and old_level != entry["access_level"]:
                    changed_count += 1
                    summary = (
                        f"เปลี่ยนระดับสิทธิ์ของ {entry['username'] or entry['principal_name']} "
                        f"บน {folder.folder_path}: {_format_level_th(old_level)} → {_format_level_th(entry['access_level'])}"
                    )
                    db.add(FileShareChangeLog(
                        sync_run_id=run.id,
                        change_type="LEVEL_CHANGED",
                        server_name=server_name,
                        root_folder_name=folder.root_folder_name,
                        folder_path=folder.folder_path,
                        depth=folder.depth,
                        username=entry["username"],
                        principal_name=entry["principal_name"][:255],
                        identity_id=matched_ident.id if matched_ident else None,
                        previous_access_level=old_level,
                        new_access_level=entry["access_level"],
                        previous_source=old_source,
                        new_source=entry["access_source"],
                        via_groups=via_groups_json,
                        summary_th=summary[:500],
                        detected_at=now,
                    ))
                    if len(audit_events_to_emit) < 100:
                        audit_events_to_emit.append(IamAuditLog(
                            actor_username=f"FS_AGENT:{server_name.upper()}",
                            action_type="FILE_SHARE_ACCESS_CHANGED",
                            target_username=(entry["username"] or entry["principal_name"])[:100],
                            affected_app_code="FILE_SHARE",
                            previous_status=old_level,
                            new_status=entry["access_level"],
                            execution_mode="READ_ONLY_MONITOR",
                            ip_address=client_ip,
                            status="SUCCESS",
                            reason=summary[:450],
                        ))

        # Detect REVOKED permissions (removed Direct ACE or removed from AD group)
        for p_key, old_p in existing_perms.items():
            if p_key not in merged_entries:
                if not is_baseline:
                    revoked_count += 1
                    old_groups = _safe_json_loads_list(old_p.via_groups)
                    summary = (
                        f"ถอดถอน/ยกเลิกสิทธิ์ {_format_level_th(old_p.access_level)} ของ "
                        f"{old_p.username or old_p.principal_name} บน {folder.folder_path}"
                    )
                    if old_groups:
                        summary += f" (เดิมผ่าน {', '.join(old_groups[:3])})"
                    db.add(FileShareChangeLog(
                        sync_run_id=run.id,
                        change_type="REVOKED",
                        server_name=server_name,
                        root_folder_name=folder.root_folder_name,
                        folder_path=folder.folder_path,
                        depth=folder.depth,
                        username=old_p.username,
                        principal_name=old_p.principal_name,
                        identity_id=old_p.identity_id,
                        previous_access_level=old_p.access_level,
                        new_access_level=None,
                        previous_source=old_p.access_source,
                        new_source=None,
                        via_groups=old_p.via_groups,
                        summary_th=summary[:500],
                        detected_at=now,
                    ))
                    if len(audit_events_to_emit) < 100:
                        audit_events_to_emit.append(IamAuditLog(
                            actor_username=f"FS_AGENT:{server_name.upper()}",
                            action_type="FILE_SHARE_ACCESS_REVOKED",
                            target_username=(old_p.username or old_p.principal_name)[:100],
                            affected_app_code="FILE_SHARE",
                            previous_status=old_p.access_level,
                            new_status="REVOKED",
                            execution_mode="READ_ONLY_MONITOR",
                            ip_address=client_ip,
                            status="SUCCESS",
                            reason=summary[:450],
                        ))
                db.delete(old_p)

    # Mark missing folders as inactive & record FOLDER_REMOVED / REVOKED
    for old_folder in existing_active_folders:
        old_path_low = (old_folder.folder_path or "").strip().lower()
        if old_path_low not in seen_paths_lower:
            old_folder.is_active = False
            old_folder.updated_at = now
            if not is_baseline:
                db.add(FileShareChangeLog(
                    sync_run_id=run.id,
                    change_type="FOLDER_REMOVED",
                    server_name=server_name,
                    root_folder_name=old_folder.root_folder_name,
                    folder_path=old_folder.folder_path,
                    depth=old_folder.depth,
                    principal_name="SYSTEM",
                    summary_th=f"ไม่พบโฟลเดอร์ในการสแกนรอบล่าสุด (ถูกลบ/ย้าย/ยกเลิกแชร์): {old_folder.folder_path}",
                    detected_at=now,
                ))
            old_folder_perms = (
                db.query(FileSharePermission)
                .filter(FileSharePermission.folder_id == old_folder.id)
                .all()
            )
            old_root_low = old_folder.root_folder_name.lower()
            old_parent_l1_perms = l1_effective_by_root.get(old_root_low, {})
            parent_still_active = int(old_folder.depth) >= 2 and old_root_low in seen_l1_roots

            for op in old_folder_perms:
                suppress_inherited_revoke = (
                    parent_still_active
                    and (
                        bool(op.is_inherited)
                        or old_parent_l1_perms.get(op.principal_key) == op.access_level
                    )
                )
                if not is_baseline and not suppress_inherited_revoke:
                    revoked_count += 1
                    db.add(FileShareChangeLog(
                        sync_run_id=run.id,
                        change_type="REVOKED",
                        server_name=server_name,
                        root_folder_name=old_folder.root_folder_name,
                        folder_path=old_folder.folder_path,
                        depth=old_folder.depth,
                        username=op.username,
                        principal_name=op.principal_name,
                        identity_id=op.identity_id,
                        previous_access_level=op.access_level,
                        new_access_level=None,
                        previous_source=op.access_source,
                        new_source=None,
                        via_groups=op.via_groups,
                        summary_th=(
                            f"ยกเลิกสิทธิ์ {_format_level_th(op.access_level)} ของ "
                            f"{op.username or op.principal_name} (โฟลเดอร์ถูกลบ/ยกเลิกแชร์: {old_folder.folder_path})"
                        )[:500],
                        detected_at=now,
                    ))
                db.delete(op)

    run.total_folders = len(dedup_folders)
    run.total_entries = total_entries
    run.total_unique_users = len(unique_users)
    run.granted_count = granted_count
    run.revoked_count = revoked_count
    run.changed_count = changed_count
    run.stale_risk_count = stale_risk_count
    run.orphan_sid_count = orphan_sid_count
    run.completed_at = now

    summary_msg = (
        f"บันทึก Baseline สำเร็จ: {len(dedup_folders)} โฟลเดอร์, {total_entries} รายการสิทธิ์, {len(unique_users)} ผู้ใช้"
        if is_baseline
        else (
            f"ซิงก์สำเร็จ: {len(dedup_folders)} โฟลเดอร์, เพิ่ม +{granted_count}, "
            f"ถอดถอน {revoked_count}, เปลี่ยนระดับ {changed_count}, สิทธิ์ค้างเสี่ยง {stale_risk_count}"
        )
    )
    for ev in audit_events_to_emit:
        db.add(ev)
    db.add(IamAuditLog(
        actor_username=f"FS_AGENT:{server_name.upper()}",
        action_type="FILE_SHARE_SYNC_COMPLETED",
        target_username=server_name,
        affected_app_code="FILE_SHARE",
        execution_mode="READ_ONLY_MONITOR",
        ip_address=client_ip,
        status="SUCCESS",
        reason=summary_msg,
        details=json.dumps({
            "run_code": run_code,
            "is_baseline": is_baseline,
            "total_folders": len(dedup_folders),
            "total_entries": total_entries,
            "total_unique_users": len(unique_users),
            "granted_count": granted_count,
            "revoked_count": revoked_count,
            "changed_count": changed_count,
            "stale_risk_count": stale_risk_count,
            "orphan_sid_count": orphan_sid_count,
        }, ensure_ascii=False),
    ))

    cfg["last_sync_at"] = now.isoformat()
    cfg["last_sync_status"] = "SUCCESS"
    cfg["last_sync_summary"] = summary_msg
    _save_raw_config(db, setting, cfg)

    return {
        "status": "SUCCESS",
        "run_code": run_code,
        "is_baseline": is_baseline,
        "total_folders": len(dedup_folders),
        "total_entries": total_entries,
        "total_unique_users": len(unique_users),
        "granted_count": granted_count,
        "revoked_count": revoked_count,
        "changed_count": changed_count,
        "stale_risk_count": stale_risk_count,
        "orphan_sid_count": orphan_sid_count,
        "message": summary_msg,
    }


# ---------------------------------------------------------------------------
# Read / Summary / Tree / Query Helpers
# ---------------------------------------------------------------------------

def _serialize_permission_row(p: FileSharePermission, f: FileShareFolder, ident: Optional[MasterIdentity]) -> Dict[str, Any]:
    return {
        "id": p.id,
        "folder_id": f.id,
        "server_name": f.server_name,
        "root_folder_name": f.root_folder_name,
        "folder_name": f.folder_name,
        "folder_path": f.folder_path,
        "depth": f.depth,
        "principal_type": p.principal_type,
        "username": p.username,
        "principal_name": p.principal_name,
        "principal_sid": p.principal_sid,
        "identity_id": p.identity_id,
        "full_name": ident.full_name if ident else None,
        "full_name_th": getattr(ident, "full_name_th", None) if ident else None,
        "employee_id": ident.employee_id if ident else None,
        "department": ident.department if ident else None,
        "is_active_in_ad": ident.is_active_in_ad if ident else None,
        "hr_status": getattr(ident, "hr_status", None) if ident else None,
        "resignation_date": getattr(ident, "resignation_date", None) if ident else None,
        "access_level": p.access_level,
        "raw_rights": p.raw_rights,
        "access_source": p.access_source,
        "via_groups": _safe_json_loads_list(p.via_groups),
        "is_inherited": bool(p.is_inherited),
        "share_permission": p.share_permission,
        "risk_flags": _safe_json_loads_list(p.risk_flags),
        "first_seen_at": p.first_seen_at,
        "last_seen_at": p.last_seen_at,
    }


def _serialize_change_row(c: FileShareChangeLog) -> Dict[str, Any]:
    return {
        "id": c.id,
        "sync_run_id": c.sync_run_id,
        "change_type": c.change_type,
        "server_name": c.server_name,
        "root_folder_name": c.root_folder_name,
        "folder_path": c.folder_path,
        "depth": c.depth,
        "username": c.username,
        "principal_name": c.principal_name,
        "identity_id": c.identity_id,
        "previous_access_level": c.previous_access_level,
        "new_access_level": c.new_access_level,
        "previous_source": c.previous_source,
        "new_source": c.new_source,
        "via_groups": _safe_json_loads_list(c.via_groups),
        "summary_th": c.summary_th,
        "detected_at": c.detected_at,
    }


def filter_inherited_folder_burst_changes(
    db: Session,
    changes: List[FileShareChangeLog],
) -> List[FileShareChangeLog]:
    """
    Retroactively suppress fake GRANTED/REVOKED change-log bursts emitted when a new or removed
    Depth-2 subfolder merely inherited permissions identical to its parent Depth-1 folder.
    """
    if not changes:
        return []

    l2_added_keys = {
        (c.sync_run_id, (c.folder_path or "").strip().lower())
        for c in changes
        if c.sync_run_id is not None and int(c.depth or 1) >= 2 and c.change_type == "FOLDER_ADDED"
    }
    l2_removed_keys = {
        (c.sync_run_id, (c.folder_path or "").strip().lower())
        for c in changes
        if c.sync_run_id is not None and int(c.depth or 1) >= 2 and c.change_type == "FOLDER_REMOVED"
    }

    # Also check DB for matching FOLDER_ADDED/FOLDER_REMOVED rows in the same sync_run_id
    # (handles queries filtered to change_type='GRANTED' or 'REVOKED' alone)
    candidate_run_ids = {
        c.sync_run_id
        for c in changes
        if c.sync_run_id is not None
        and int(c.depth or 1) >= 2
        and c.change_type in {"GRANTED", "REVOKED"}
    }
    if candidate_run_ids:
        db_folder_events = (
            db.query(
                FileShareChangeLog.sync_run_id,
                FileShareChangeLog.folder_path,
                FileShareChangeLog.change_type,
            )
            .filter(
                FileShareChangeLog.sync_run_id.in_(list(candidate_run_ids)),
                FileShareChangeLog.depth >= 2,
                FileShareChangeLog.change_type.in_(["FOLDER_ADDED", "FOLDER_REMOVED"]),
            )
            .all()
        )
        for rid, fpath, ctype in db_folder_events:
            key = (rid, (fpath or "").strip().lower())
            if ctype == "FOLDER_ADDED":
                l2_added_keys.add(key)
            elif ctype == "FOLDER_REMOVED":
                l2_removed_keys.add(key)

    if not l2_added_keys and not l2_removed_keys:
        return changes

    affected_roots = {
        (c.root_folder_name or "").strip().lower()
        for c in changes
        if c.sync_run_id is not None
        and int(c.depth or 1) >= 2
        and (
            (c.change_type == "GRANTED" and (c.sync_run_id, (c.folder_path or "").strip().lower()) in l2_added_keys)
            or (c.change_type == "REVOKED" and (c.sync_run_id, (c.folder_path or "").strip().lower()) in l2_removed_keys)
        )
        and (c.root_folder_name or "").strip()
    }
    if not affected_roots:
        return changes

    l1_rows = (
        db.query(
            FileShareFolder.root_folder_name,
            FileSharePermission.principal_key,
            FileSharePermission.username,
            FileSharePermission.principal_name,
            FileSharePermission.access_level,
        )
        .join(FileShareFolder, FileSharePermission.folder_id == FileShareFolder.id)
        .filter(
            FileShareFolder.is_active == True,
            FileShareFolder.depth == 1,
            func.lower(FileShareFolder.root_folder_name).in_(list(affected_roots)),
        )
        .all()
    )

    l1_match_set: set = set()
    for r_name, p_key, u_name, p_name, acc_lvl in l1_rows:
        r_low = (r_name or "").strip().lower()
        lvl = (acc_lvl or "").strip().upper()
        if p_key:
            l1_match_set.add((r_low, p_key.lower(), lvl))
        if u_name:
            l1_match_set.add((r_low, _strip_domain(u_name).lower(), lvl))
        if p_name:
            l1_match_set.add((r_low, p_name.strip().lower(), lvl))
            l1_match_set.add((r_low, _strip_domain(p_name).lower(), lvl))

    filtered: List[FileShareChangeLog] = []
    for c in changes:
        key = (c.sync_run_id, (c.folder_path or "").strip().lower())
        is_burst_candidate = (
            c.sync_run_id is not None
            and int(c.depth or 1) >= 2
            and (
                (c.change_type == "GRANTED" and key in l2_added_keys)
                or (c.change_type == "REVOKED" and key in l2_removed_keys)
            )
        )
        if is_burst_candidate:
            r_low = (c.root_folder_name or "").strip().lower()
            lvl = ((c.new_access_level if c.change_type == "GRANTED" else c.previous_access_level) or "").strip().upper()
            u_low = _strip_domain(c.username or "").lower() if c.username else ""
            p_raw_low = (c.principal_name or "").strip().lower()
            p_strip_low = _strip_domain(c.principal_name or "").lower()
            matched_parent = (
                (u_low and ((r_low, f"user:{u_low}", lvl) in l1_match_set or (r_low, u_low, lvl) in l1_match_set))
                or (p_raw_low and (r_low, p_raw_low, lvl) in l1_match_set)
                or (p_strip_low and (r_low, p_strip_low, lvl) in l1_match_set)
            )
            if matched_parent:
                continue
        filtered.append(c)

    return filtered


def get_file_share_summary(db: Session) -> Dict[str, Any]:
    cfg = get_file_share_config(db)
    last_run = (
        db.query(FileShareSyncRun)
        .filter(FileShareSyncRun.status == "SUCCESS")
        .order_by(desc(FileShareSyncRun.started_at), desc(FileShareSyncRun.id))
        .first()
    )
    active_folders = db.query(FileShareFolder).filter(FileShareFolder.is_active == True).all()
    l1_cnt = sum(1 for f in active_folders if f.depth == 1)
    l2_cnt = sum(1 for f in active_folders if f.depth == 2)

    all_perm_rows = (
        db.query(FileSharePermission, FileShareFolder)
        .join(FileShareFolder, FileSharePermission.folder_id == FileShareFolder.id)
        .filter(FileShareFolder.is_active == True)
        .all()
    )
    unique_users = {
        p.username.lower()
        for p, _ in all_perm_rows
        if p.principal_type == "USER" and p.username
    }

    # Deduplicate inherited L2 permissions matching parent L1 so risk counts reflect actionable entries only
    l1_perm_tuples = {
        (f.root_folder_name.lower(), p.principal_key, p.access_level)
        for p, f in all_perm_rows
        if int(f.depth) == 1
    }

    resigned_or_disabled = 0
    orphan_cnt = 0
    everyone_write = 0
    direct_cnt = 0
    stale_risk_total = 0

    for p, f in all_perm_rows:
        is_actionable = (
            int(f.depth) == 1
            or (f.root_folder_name.lower(), p.principal_key, p.access_level) not in l1_perm_tuples
        )
        if not is_actionable:
            continue
        flags = set(_safe_json_loads_list(p.risk_flags))
        if "RESIGNED_HR" in flags or "AD_DISABLED" in flags:
            resigned_or_disabled += 1
        if "ORPHAN_SID" in flags or p.principal_type == "ORPHAN_SID":
            orphan_cnt += 1
        if "EVERYONE_WRITE" in flags:
            everyone_write += 1
        if p.access_source in {"DIRECT", "BOTH"}:
            direct_cnt += 1
        if flags & {"RESIGNED_HR", "AD_DISABLED", "ORPHAN_SID", "EVERYONE_WRITE"}:
            stale_risk_total += 1

    since_24h = datetime.now(timezone.utc) - timedelta(hours=24)
    raw_recent_changes = db.query(FileShareChangeLog).filter(FileShareChangeLog.detected_at >= since_24h).all()
    recent_changes = filter_inherited_folder_burst_changes(db, raw_recent_changes)
    granted_24h = sum(1 for c in recent_changes if c.change_type == "GRANTED")
    revoked_24h = sum(1 for c in recent_changes if c.change_type == "REVOKED")
    level_changed_24h = sum(1 for c in recent_changes if c.change_type == "LEVEL_CHANGED")
    folder_changes_24h = sum(1 for c in recent_changes if c.change_type in {"FOLDER_ADDED", "FOLDER_REMOVED"})

    return {
        "server_name": cfg["server_name"],
        "root_path": cfg["root_path"],
        "has_synced": last_run is not None,
        "last_sync_at": last_run.completed_at or last_run.started_at if last_run else None,
        "last_sync_status": last_run.status if last_run else None,
        "last_sync_run_code": last_run.run_code if last_run else None,
        "level1_folders_count": l1_cnt,
        "level2_folders_count": l2_cnt,
        "total_folders": len(active_folders),
        "total_permissions": len(all_perm_rows),
        "total_unique_users": len(unique_users),
        "granted_24h": granted_24h,
        "revoked_24h": revoked_24h,
        "level_changed_24h": level_changed_24h,
        "folder_changes_24h": folder_changes_24h,
        "stale_risk_count": stale_risk_total,
        "resigned_or_disabled_count": resigned_or_disabled,
        "orphan_sid_count": orphan_cnt,
        "everyone_write_count": everyone_write,
        "direct_ace_count": direct_cnt,
    }


def get_file_share_folder_tree(db: Session, search: Optional[str] = None) -> List[Dict[str, Any]]:
    folders = (
        db.query(FileShareFolder)
        .filter(FileShareFolder.is_active == True)
        .order_by(FileShareFolder.root_folder_name.asc(), FileShareFolder.depth.asc(), FileShareFolder.folder_path.asc())
        .all()
    )
    if not folders:
        return []

    # Auto-heal any legacy rows with blank root_folder_name / folder_name from UNC Split-Path bug
    repaired_any = False
    for f in folders:
        if not (f.root_folder_name or "").strip() or not (f.folder_name or "").strip():
            new_root, new_name = _resolve_folder_names(
                f.folder_path, f.share_name, f.root_folder_name, f.folder_name, int(f.depth)
            )
            if f.root_folder_name != new_root or f.folder_name != new_name:
                f.root_folder_name = new_root
                f.folder_name = new_name
                repaired_any = True
    if repaired_any:
        db.commit()
        folders.sort(key=lambda x: ((x.root_folder_name or "").lower(), x.depth, (x.folder_path or "").lower()))

    perms = db.query(FileSharePermission).filter(FileSharePermission.folder_id.in_([f.id for f in folders])).all()
    stats_by_fid: Dict[int, Dict[str, int]] = {
        f.id: {"user_count": 0, "direct_count": 0, "group_count": 0, "risk_count": 0, "orphan_count": 0}
        for f in folders
    }
    perm_sig_by_fid: Dict[int, Dict[str, str]] = {f.id: {} for f in folders}
    for p in perms:
        st = stats_by_fid.get(p.folder_id)
        if not st:
            continue
        st["user_count"] += 1
        perm_sig_by_fid[p.folder_id][p.principal_key] = p.access_level
        if p.access_source in {"DIRECT", "BOTH"}:
            st["direct_count"] += 1
        if p.access_source in {"GROUP", "BOTH"}:
            st["group_count"] += 1
        flags = set(_safe_json_loads_list(p.risk_flags))
        if flags & {"RESIGNED_HR", "AD_DISABLED", "ORPHAN_SID", "EVERYONE_WRITE"}:
            st["risk_count"] += 1
        if p.principal_type == "ORPHAN_SID":
            st["orphan_count"] += 1

    l1_nodes: Dict[str, Dict[str, Any]] = {}
    l2_list: List[FileShareFolder] = []

    for f in folders:
        node = {
            "id": f.id,
            "server_name": f.server_name,
            "share_name": f.share_name,
            "root_folder_name": f.root_folder_name,
            "folder_name": f.folder_name,
            "folder_path": f.folder_path,
            "parent_path": f.parent_path,
            "depth": f.depth,
            "is_active": f.is_active,
            "has_custom_acl": False,
            "last_seen_at": f.last_seen_at,
            "children": [],
            **stats_by_fid[f.id],
        }
        if f.depth == 1:
            l1_nodes[f.root_folder_name.lower()] = node
        else:
            l2_list.append((f, node))

    for f, node in l2_list:
        parent = l1_nodes.get(f.root_folder_name.lower())
        if parent:
            node["has_custom_acl"] = (
                perm_sig_by_fid.get(f.id, {}) != perm_sig_by_fid.get(parent["id"], {})
            )
            parent["children"].append(node)
        else:
            # Orphan L2 whose L1 wasn't explicitly reported — create synthetic root grouping
            synthetic_key = f.root_folder_name.lower()
            l1_nodes[synthetic_key] = {
                "id": f.id,
                "server_name": f.server_name,
                "share_name": f.share_name,
                "root_folder_name": f.root_folder_name,
                "folder_name": f.root_folder_name,
                "folder_path": f.parent_path or f.root_folder_name,
                "parent_path": None,
                "depth": 1,
                "is_active": True,
                "user_count": 0,
                "direct_count": 0,
                "group_count": 0,
                "risk_count": 0,
                "orphan_count": 0,
                "has_custom_acl": False,
                "last_seen_at": f.last_seen_at,
                "children": [node],
            }

    tree = list(l1_nodes.values())
    if search and search.strip():
        q = search.strip().lower()
        filtered: List[Dict[str, Any]] = []
        for root_node in tree:
            matched_children = [
                ch for ch in root_node["children"]
                if q in ch["folder_name"].lower() or q in ch["folder_path"].lower()
            ]
            root_hit = (
                q in root_node["root_folder_name"].lower()
                or q in root_node["folder_name"].lower()
                or q in root_node["folder_path"].lower()
            )
            if root_hit or matched_children:
                copy_node = dict(root_node)
                copy_node["children"] = root_node["children"] if root_hit else matched_children
                filtered.append(copy_node)
        tree = filtered

    tree.sort(key=lambda x: x["root_folder_name"].lower())
    return tree


def _build_permissions_query(
    db: Session,
    root_folder_name: Optional[str] = None,
    folder_path: Optional[str] = None,
    include_subfolders: bool = True,
    username: Optional[str] = None,
    access_level: Optional[str] = None,
    access_source: Optional[str] = None,
    risk_flag: Optional[str] = None,
    risk_only: bool = False,
    search: Optional[str] = None,
):
    q = (
        db.query(FileSharePermission, FileShareFolder, MasterIdentity)
        .join(FileShareFolder, FileSharePermission.folder_id == FileShareFolder.id)
        .outerjoin(MasterIdentity, FileSharePermission.identity_id == MasterIdentity.id)
        .filter(FileShareFolder.is_active == True)
    )
    if root_folder_name and root_folder_name.strip():
        q = q.filter(func.lower(FileShareFolder.root_folder_name) == root_folder_name.strip().lower())
        if not folder_path and not include_subfolders:
            q = q.filter(FileShareFolder.depth == 1)
    if folder_path and folder_path.strip():
        fp_norm = _normalize_folder_path(folder_path).lower()
        if include_subfolders:
            q = q.filter(
                or_(
                    func.lower(FileShareFolder.folder_path) == fp_norm,
                    func.lower(FileShareFolder.folder_path).like(f"{fp_norm}\\%"),
                )
            )
        else:
            q = q.filter(func.lower(FileShareFolder.folder_path) == fp_norm)
    if username and username.strip():
        u_clean = _strip_domain(username).lower()
        q = q.filter(
            or_(
                func.lower(FileSharePermission.username) == u_clean,
                func.lower(MasterIdentity.username) == u_clean,
            )
        )
    if access_level and access_level.strip() and access_level.strip().upper() != "ALL":
        q = q.filter(FileSharePermission.access_level == access_level.strip().upper())
    if access_source and access_source.strip() and access_source.strip().upper() != "ALL":
        q = q.filter(FileSharePermission.access_source == access_source.strip().upper())
    if risk_flag and risk_flag.strip():
        q = q.filter(FileSharePermission.risk_flags.like(f'%"{risk_flag.strip().upper()}"%'))
    if risk_only:
        q = q.filter(
            or_(
                FileSharePermission.risk_flags.like('%"RESIGNED_HR"%'),
                FileSharePermission.risk_flags.like('%"AD_DISABLED"%'),
                FileSharePermission.risk_flags.like('%"ORPHAN_SID"%'),
                FileSharePermission.risk_flags.like('%"EVERYONE_WRITE"%'),
            )
        )
    if search and search.strip():
        like = f"%{search.strip()}%"
        q = q.filter(
            or_(
                FileSharePermission.username.ilike(like),
                FileSharePermission.principal_name.ilike(like),
                FileSharePermission.via_groups.ilike(like),
                FileShareFolder.folder_path.ilike(like),
                FileShareFolder.folder_name.ilike(like),
                MasterIdentity.full_name.ilike(like),
                MasterIdentity.full_name_th.ilike(like),
                MasterIdentity.department.ilike(like),
                MasterIdentity.employee_id.ilike(like),
            )
        )
    return q.order_by(
        FileShareFolder.root_folder_name.asc(),
        FileShareFolder.depth.asc(),
        FileShareFolder.folder_path.asc(),
        FileSharePermission.username.asc(),
        FileSharePermission.principal_name.asc(),
    )


def query_file_share_permissions(
    db: Session,
    page: int = 1,
    page_size: int = 50,
    **filters,
) -> Dict[str, Any]:
    q = _build_permissions_query(db, **filters)
    total = q.count()
    page = max(1, page)
    page_size = max(1, min(page_size, 500))
    rows = q.offset((page - 1) * page_size).limit(page_size).all()
    return {
        "items": [_serialize_permission_row(p, f, ident) for p, f, ident in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def get_user_file_share_access(db: Session, username: str) -> List[Dict[str, Any]]:
    rows = _build_permissions_query(db, username=username).all()
    return [_serialize_permission_row(p, f, ident) for p, f, ident in rows]


def query_file_share_changes(
    db: Session,
    days: int = 7,
    change_type: Optional[str] = None,
    root_folder_name: Optional[str] = None,
    search: Optional[str] = None,
    page: int = 1,
    page_size: int = 50,
) -> Dict[str, Any]:
    q = db.query(FileShareChangeLog)
    if days > 0:
        since_dt = datetime.now(timezone.utc) - timedelta(days=days)
        q = q.filter(FileShareChangeLog.detected_at >= since_dt)
    if change_type and change_type.strip() and change_type.strip().upper() != "ALL":
        q = q.filter(FileShareChangeLog.change_type == change_type.strip().upper())
    if root_folder_name and root_folder_name.strip():
        q = q.filter(func.lower(FileShareChangeLog.root_folder_name) == root_folder_name.strip().lower())
    if search and search.strip():
        like = f"%{search.strip()}%"
        q = q.filter(
            or_(
                FileShareChangeLog.username.ilike(like),
                FileShareChangeLog.principal_name.ilike(like),
                FileShareChangeLog.folder_path.ilike(like),
                FileShareChangeLog.summary_th.ilike(like),
                FileShareChangeLog.via_groups.ilike(like),
            )
        )
    raw_rows = q.order_by(desc(FileShareChangeLog.detected_at), desc(FileShareChangeLog.id)).all()
    filtered_rows = filter_inherited_folder_burst_changes(db, raw_rows)
    total = len(filtered_rows)
    page = max(1, page)
    page_size = max(1, min(page_size, 500))
    start_idx = (page - 1) * page_size
    rows = filtered_rows[start_idx : start_idx + page_size]
    return {
        "items": [_serialize_change_row(c) for c in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def list_file_share_runs(db: Session, limit: int = 30) -> List[FileShareSyncRun]:
    return (
        db.query(FileShareSyncRun)
        .order_by(desc(FileShareSyncRun.started_at), desc(FileShareSyncRun.id))
        .limit(max(1, min(limit, 100)))
        .all()
    )


# ---------------------------------------------------------------------------
# Daily Morning Digest Helper (07:00 AM)
# ---------------------------------------------------------------------------

def get_file_share_digest_summary(db: Session, hours: int = 24) -> Optional[Dict[str, Any]]:
    """Return summary dict for Daily Digest email, or None if never synced or disabled."""
    cfg = get_file_share_config(db)
    if not cfg.get("include_in_daily_digest", True):
        return None
    last_run = (
        db.query(FileShareSyncRun)
        .filter(FileShareSyncRun.status == "SUCCESS")
        .order_by(desc(FileShareSyncRun.started_at), desc(FileShareSyncRun.id))
        .first()
    )
    if not last_run:
        return None

    since_dt = datetime.now(timezone.utc) - timedelta(hours=hours)
    raw_changes = (
        db.query(FileShareChangeLog)
        .filter(FileShareChangeLog.detected_at >= since_dt)
        .order_by(desc(FileShareChangeLog.detected_at), desc(FileShareChangeLog.id))
        .all()
    )
    changes = filter_inherited_folder_burst_changes(db, raw_changes)
    summary = get_file_share_summary(db)

    def _fmt_bkk(dt: Optional[datetime]) -> str:
        aware = _to_utc_aware(dt)
        return aware.astimezone(BANGKOK_TZ).strftime("%d/%m %H:%M") if aware else "-"

    top_items = [
        {
            "change_type": c.change_type,
            "change_label": CHANGE_TYPE_LABELS_TH.get(c.change_type, c.change_type),
            "root_folder_name": c.root_folder_name,
            "folder_path": c.folder_path,
            "username": c.username or c.principal_name,
            "previous_access_level": c.previous_access_level,
            "new_access_level": c.new_access_level,
            "summary_th": c.summary_th,
            "timestamp": _fmt_bkk(c.detected_at),
        }
        for c in changes[:15]
    ]

    return {
        "server_name": summary["server_name"],
        "root_path": summary["root_path"],
        "last_sync_at": _fmt_bkk(last_run.completed_at or last_run.started_at),
        "last_sync_status": last_run.status,
        "total_folders": summary["total_folders"],
        "total_unique_users": summary["total_unique_users"],
        "granted_24h": summary["granted_24h"],
        "revoked_24h": summary["revoked_24h"],
        "level_changed_24h": summary["level_changed_24h"],
        "folder_changes_24h": summary["folder_changes_24h"],
        "total_changes_24h": len(changes),
        "resigned_or_disabled_count": summary["resigned_or_disabled_count"],
        "orphan_sid_count": summary["orphan_sid_count"],
        "everyone_write_count": summary["everyone_write_count"],
        "stale_risk_count": summary["stale_risk_count"],
        "items": top_items,
    }


# ---------------------------------------------------------------------------
# Excel (.xlsx) & CSV Export Builders (Per Main Folder / Per User)
# ---------------------------------------------------------------------------

EXPORT_HEADERS = [
    "Folder หลัก (L1)",
    "Folder ย่อย (L2)",
    "Full Path",
    "Username",
    "ชื่อ-นามสกุล (EN)",
    "ชื่อ-นามสกุล (TH)",
    "รหัสพนักงาน",
    "แผนก (AD)",
    "สถานะ AD",
    "สถานะ HR",
    "ระดับสิทธิ์",
    "แหล่งที่มา",
    "AD Groups",
    "Inherited",
    "ธงความเสี่ยง",
    "ซิงก์ล่าสุด",
]


def _format_perm_export_row(p: FileSharePermission, f: FileShareFolder, ident: Optional[MasterIdentity]) -> List[Any]:
    l2_name = f.folder_name if f.depth >= 2 else "(Root Level 1)"
    ad_status = "-"
    hr_status = "-"
    if p.principal_type == "ORPHAN_SID":
        ad_status = "ไม่พบใน AD (Orphan SID)"
    elif p.principal_type == "SPECIAL_GROUP":
        ad_status = "Special Group"
    elif ident is not None:
        ad_status = "Active" if ident.is_active_in_ad else "Disabled"
        hr_status = getattr(ident, "hr_status", "ACTIVE") or "ACTIVE"
    else:
        ad_status = "ไม่พบใน Master AD"

    via_groups = ", ".join(_safe_json_loads_list(p.via_groups)) or "-"
    risk_labels = ", ".join(
        RISK_LABELS_TH.get(rf, rf) for rf in _safe_json_loads_list(p.risk_flags)
    ) or "-"
    seen_dt = _to_utc_aware(p.last_seen_at)
    seen_str = seen_dt.astimezone(BANGKOK_TZ).strftime("%d/%m/%Y %H:%M") if seen_dt else "-"

    return [
        f.root_folder_name,
        l2_name,
        _format_relative_folder_label(f.root_folder_name, f.folder_name, f.depth),
        p.username or p.principal_name,
        ident.full_name if ident else p.principal_name,
        (getattr(ident, "full_name_th", None) or "-") if ident else "-",
        (ident.employee_id or "-") if ident else "-",
        (ident.department or "-") if ident else "-",
        ad_status,
        hr_status,
        _format_level_th(p.access_level),
        p.access_source,
        via_groups,
        "Yes" if p.is_inherited else "No",
        risk_labels,
        seen_str,
    ]


def build_file_share_export_xlsx(db: Session, days: int = 30, **filters) -> bytes:
    rows = _build_permissions_query(db, **filters).all()

    wb = Workbook()
    ws = wb.active
    ws.title = "User Permissions"

    header_fill = PatternFill(start_color="0B1329", end_color="0B1329", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=10)
    risk_fill = PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid")
    thin_side = Side(style="thin", color="CBD5E1")
    border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    ws.append(EXPORT_HEADERS)
    for col_idx in range(1, len(EXPORT_HEADERS) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border
    ws.row_dimensions[1].height = 24
    ws.freeze_panes = "A2"

    for r_idx, (p, f, ident) in enumerate(rows, start=2):
        row_vals = _format_perm_export_row(p, f, ident)
        ws.append(row_vals)
        flags = set(_safe_json_loads_list(p.risk_flags))
        is_high_risk = bool(flags & {"RESIGNED_HR", "AD_DISABLED", "ORPHAN_SID", "EVERYONE_WRITE"})
        for c_idx in range(1, len(EXPORT_HEADERS) + 1):
            cell = ws.cell(row=r_idx, column=c_idx)
            cell.border = border
            cell.font = Font(size=10)
            if is_high_risk:
                cell.fill = risk_fill

    col_widths = [18, 22, 38, 18, 26, 26, 14, 18, 16, 14, 22, 12, 28, 10, 28, 18]
    for idx, w in enumerate(col_widths, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = w

    # Sheet 2: Recent Changes
    ws_chg = wb.create_sheet(title="Recent Changes")
    chg_headers = [
        "วันที่/เวลา",
        "ประเภทการเปลี่ยนแปลง",
        "Folder หลัก (L1)",
        "Full Path",
        "Username / Principal",
        "สิทธิ์เดิม",
        "สิทธิ์ใหม่",
        "AD Groups",
        "สรุปรายละเอียด",
    ]
    ws_chg.append(chg_headers)
    for col_idx in range(1, len(chg_headers) + 1):
        cell = ws_chg.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = border
    ws_chg.freeze_panes = "A2"

    chg_q = db.query(FileShareChangeLog)
    if days > 0:
        chg_q = chg_q.filter(FileShareChangeLog.detected_at >= datetime.now(timezone.utc) - timedelta(days=days))
    if filters.get("root_folder_name"):
        chg_q = chg_q.filter(func.lower(FileShareChangeLog.root_folder_name) == str(filters["root_folder_name"]).strip().lower())
    if filters.get("username"):
        u_clean = _strip_domain(str(filters["username"])).lower()
        chg_q = chg_q.filter(func.lower(FileShareChangeLog.username) == u_clean)
    chg_rows = chg_q.order_by(desc(FileShareChangeLog.detected_at), desc(FileShareChangeLog.id)).limit(1000).all()

    revoked_fill = PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid")
    granted_fill = PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid")
    changed_fill = PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid")

    for r_idx, chg in enumerate(chg_rows, start=2):
        dt_aware = _to_utc_aware(chg.detected_at)
        dt_str = dt_aware.astimezone(BANGKOK_TZ).strftime("%d/%m/%Y %H:%M") if dt_aware else "-"
        ws_chg.append([
            dt_str,
            CHANGE_TYPE_LABELS_TH.get(chg.change_type, chg.change_type),
            chg.root_folder_name,
            chg.folder_path,
            chg.username or chg.principal_name,
            _format_level_th(chg.previous_access_level),
            _format_level_th(chg.new_access_level),
            ", ".join(_safe_json_loads_list(chg.via_groups)) or "-",
            chg.summary_th,
        ])
        fill = revoked_fill if chg.change_type == "REVOKED" else (granted_fill if chg.change_type == "GRANTED" else (changed_fill if chg.change_type == "LEVEL_CHANGED" else None))
        for c_idx in range(1, len(chg_headers) + 1):
            cell = ws_chg.cell(row=r_idx, column=c_idx)
            cell.border = border
            cell.font = Font(size=10)
            if fill:
                cell.fill = fill

    for idx, w in enumerate([18, 22, 18, 38, 20, 18, 18, 28, 48], start=1):
        ws_chg.column_dimensions[get_column_letter(idx)].width = w

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_file_share_export_csv(db: Session, **filters) -> bytes:
    rows = _build_permissions_query(db, **filters).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(EXPORT_HEADERS)
    for p, f, ident in rows:
        writer.writerow(_format_perm_export_row(p, f, ident))
    # UTF-8 BOM for proper Thai rendering in Microsoft Excel
    return buf.getvalue().encode("utf-8-sig")


# ---------------------------------------------------------------------------
# On-Premise Read-Only PowerShell Agent Script Generator
# ---------------------------------------------------------------------------

def render_powershell_agent_script(ciam_base_url: str, cfg: Dict[str, Any]) -> str:
    clean_url = (ciam_base_url or "https://ciam.windowasia.com").rstrip("/")
    server_name = str(cfg.get("server_name") or "wa-files")
    root_path = str(cfg.get("root_path") or r"\\wa-files")
    excluded_folders = ",".join("'" + str(x).replace("'", "''") + "'" for x in (cfg.get("excluded_folders") or ["$RECYCLE.BIN", "System Volume Information", "DfsrPrivate"]))
    return f'''<#
.SYNOPSIS
    Window Asia Central IAM - Read-Only File Share Access Monitor Agent (v1.0)
    Target Server: {server_name} ({root_path}) | Max Depth: 2 Levels
    Security: STRICTLY READ-ONLY. Never modifies NTFS ACLs, SMB Shares, or AD Groups.

.EXAMPLE
    # Run manually with API key from CIAM (/file-shares -> Agent Config tab):
    .\\Invoke-CiamFileShareSync.ps1 -CiamUrl "{clean_url}" -ApiKey "<YOUR_API_KEY>" -ServerName "{server_name}" -RootPath "{root_path}"

.EXAMPLE
    # Register Windows Task Scheduler (Daily at 03:30 AM before 04:00 AM CIAM sync):
    schtasks /create /tn "CIAM_FileShare_Monitor" /tr "powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:\\CIAMFileShareAgent\\Invoke-CiamFileShareSync.ps1 -CiamUrl {clean_url} -ApiKey <YOUR_API_KEY>" /sc daily /st 03:30 /ru SYSTEM
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $false)][string]$CiamUrl = "{clean_url}",
    [Parameter(Mandatory = $true)][string]$ApiKey,
    [Parameter(Mandatory = $false)][string]$ServerName = "{server_name}",
    [Parameter(Mandatory = $false)][string]$RootPath = "{root_path}",
    [Parameter(Mandatory = $false)][string[]]$ExcludedFolders = @({excluded_folders}),
    [Parameter(Mandatory = $false)][switch]$DryRun
)

$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$sw = [System.Diagnostics.Stopwatch]::StartNew()

$hasAdModule = [bool](Get-Module -ListAvailable -Name ActiveDirectory)
$adPrincipalCtx = $null
$adMode = "Unavailable (No AD Module / Non-Domain)"
if ($hasAdModule) {{
    Import-Module ActiveDirectory -ErrorAction SilentlyContinue
    $adMode = "ActiveDirectory Module"
}} else {{
    try {{
        Add-Type -AssemblyName System.DirectoryServices.AccountManagement -ErrorAction Stop
        $adPrincipalCtx = New-Object System.DirectoryServices.AccountManagement.PrincipalContext([System.DirectoryServices.AccountManagement.ContextType]::Domain)
        $adMode = ".NET AccountManagement (Domain)"
    }} catch {{
        $adPrincipalCtx = $null
    }}
}}

$groupMemberCache = @{{}}
$adObjectCache = @{{}}
$sidPattern = '^S-1-\\d+(-\\d+)+$'

function Convert-RightsToLevel {{
    param([string]$Rights, [string]$ControlType)
    if ($ControlType -eq "Deny") {{ return "DENY" }}
    $r = $Rights.ToLower()
    if ($r -match "fullcontrol|full") {{ return "FULL_ACCESS" }}
    if ($r -match "modify|write|delete|change|createdirectories|createfiles|appenddata") {{ return "MODIFY" }}
    if ($r -match "readandexecute|readextendedattributes|read") {{ return "READ_ONLY" }}
    if ($r -match "listdirectory|traverse") {{ return "LIST_ONLY" }}
    return "READ_ONLY"
}}

function Resolve-PrincipalInfo {{
    param([string]$IdentityRef)
    if (-not $IdentityRef) {{ return $null }}
    if ($adObjectCache.ContainsKey($IdentityRef)) {{ return $adObjectCache[$IdentityRef] }}

    $info = [PSCustomObject]@{{
        IsGroup = $false
        IsOrphan = $false
        IsSpecial = $false
        Name = $IdentityRef
        SamAccountName = $null
        Sid = $null
    }}

    if ($IdentityRef -match $sidPattern) {{
        $info.IsOrphan = $true
        $info.Sid = $IdentityRef
        $adObjectCache[$IdentityRef] = $info
        return $info
    }}

    $clean = $IdentityRef
    if ($clean.Contains("\\")) {{ $clean = $clean.Split("\\")[-1] }}

    if ($clean.ToLower() -in @("everyone", "authenticated users", "domain users", "users")) {{
        $info.IsSpecial = $true
        $adObjectCache[$IdentityRef] = $info
        return $info
    }}

    if (-not $clean.ToLower().StartsWith("nt authority") -and -not $clean.ToLower().StartsWith("nt service") -and $IdentityRef -notmatch "^BUILTIN\\\\") {{
        if ($hasAdModule) {{
            try {{
                $cleanEsc = $clean.Replace("'", "''")
                $obj = Get-ADObject -Filter "sAMAccountName -eq '$cleanEsc' -or Name -eq '$cleanEsc'" -Properties objectClass,sAMAccountName,objectSID -ErrorAction SilentlyContinue | Select-Object -First 1
                if ($obj) {{
                    $info.SamAccountName = $obj.sAMAccountName
                    $info.Sid = if ($obj.objectSID) {{ $obj.objectSID.Value }} else {{ $null }}
                    $info.IsGroup = ($obj.objectClass -eq "group")
                }}
            }} catch {{}}
        }} elseif ($adPrincipalCtx) {{
            try {{
                $pr = [System.DirectoryServices.AccountManagement.Principal]::FindByIdentity($adPrincipalCtx, $clean)
                if ($pr) {{
                    $info.SamAccountName = if ($pr.SamAccountName) {{ $pr.SamAccountName }} else {{ $pr.Name }}
                    $info.Sid = if ($pr.Sid) {{ $pr.Sid.Value }} else {{ $null }}
                    $info.IsGroup = ($pr -is [System.DirectoryServices.AccountManagement.GroupPrincipal])
                }}
            }} catch {{}}
        }}
    }}

    $adObjectCache[$IdentityRef] = $info
    return $info
}}

function Get-ExpandedGroupUsers {{
    param([string]$GroupName)
    if ($groupMemberCache.ContainsKey($GroupName)) {{ return $groupMemberCache[$GroupName] }}
    $users = @()
    if ($hasAdModule) {{
        try {{
            $members = Get-ADGroupMember -Identity $GroupName -Recursive -ErrorAction SilentlyContinue | Where-Object {{ $_.objectClass -eq "user" }}
            foreach ($m in $members) {{
                $users += [PSCustomObject]@{{
                    SamAccountName = $m.SamAccountName
                    Sid = if ($m.SID) {{ $m.SID.Value }} else {{ $null }}
                }}
            }}
        }} catch {{}}
    }} elseif ($adPrincipalCtx) {{
        try {{
            $grp = [System.DirectoryServices.AccountManagement.GroupPrincipal]::FindByIdentity($adPrincipalCtx, $GroupName)
            if ($grp) {{
                foreach ($m in $grp.GetMembers($true)) {{
                    if ($m -is [System.DirectoryServices.AccountManagement.UserPrincipal]) {{
                        $users += [PSCustomObject]@{{
                            SamAccountName = $m.SamAccountName
                            Sid = if ($m.Sid) {{ $m.Sid.Value }} else {{ $null }}
                        }}
                    }}
                }}
            }}
        }} catch {{}}
    }}
    $groupMemberCache[$GroupName] = $users
    return $users
}}

function Get-ShareAccessMap {{
    param([string]$ComputerName)
    $map = @{{}}
    try {{
        $isLocal = ($ComputerName -ieq $env:COMPUTERNAME) -or ($ComputerName -ieq "localhost") -or ($ComputerName -eq ".")
        if ($isLocal) {{
            $shares = Get-SmbShare -ErrorAction SilentlyContinue | Where-Object {{ -not $_.Special -and ($_.ShareType -eq "FileSystemDirectory" -or $_.ShareType -eq 0) -and $_.Name -notlike "*$" }}
        }} else {{
            $shares = Get-SmbShare -CimSession $ComputerName -ErrorAction SilentlyContinue | Where-Object {{ -not $_.Special -and ($_.ShareType -eq "FileSystemDirectory" -or $_.ShareType -eq 0) -and $_.Name -notlike "*$" }}
        }}
        foreach ($s in $shares) {{
            if ($isLocal) {{
                $accList = Get-SmbShareAccess -Name $s.Name -ErrorAction SilentlyContinue
            }} else {{
                $accList = Get-SmbShareAccess -CimSession $ComputerName -Name $s.Name -ErrorAction SilentlyContinue
            }}
            $perPrincipal = @{{}}
            foreach ($a in $accList) {{
                $lvl = Convert-RightsToLevel -Rights ([string]$a.AccessRight) -ControlType ([string]$a.AccessControlType)
                $perPrincipal[$a.AccountName.ToLower()] = $lvl
            }}
            $map[$s.Name] = [PSCustomObject]@{{
                ShareName = $s.Name
                UncPath = "\\\\$ComputerName\\$($s.Name)"
                PerPrincipal = $perPrincipal
            }}
        }}
    }} catch {{
        Write-Warning "Could not enumerate SMB Share Access on $ComputerName : $_"
    }}
    return $map
}}

function Get-FolderEntries {{
    param(
        [string]$FolderPath,
        [hashtable]$SharePermMap
    )
    $entries = New-Object System.Collections.Generic.List[object]
    try {{
        $acl = Get-Acl -LiteralPath $FolderPath -ErrorAction Stop
    }} catch {{
        Write-Warning "Skipping unreadable folder '$FolderPath': $_"
        return ,@()
    }}

    foreach ($ace in $acl.Access) {{
        $idRef = [string]$ace.IdentityReference
        if (-not $idRef) {{ continue }}
        $lvl = Convert-RightsToLevel -Rights ([string]$ace.FileSystemRights) -ControlType ([string]$ace.AccessControlType)
        $rawRights = [string]$ace.FileSystemRights
        $ctlType = [string]$ace.AccessControlType
        $isInh = [bool]$ace.IsInherited

        $sharePerm = $null
        if ($SharePermMap -and $SharePermMap.ContainsKey($idRef.ToLower())) {{
            $sharePerm = $SharePermMap[$idRef.ToLower()]
        }} elseif ($SharePermMap -and $SharePermMap.ContainsKey("everyone")) {{
            $sharePerm = $SharePermMap["everyone"]
        }} elseif ($SharePermMap -and $SharePermMap.ContainsKey("authenticated users")) {{
            $sharePerm = $SharePermMap["authenticated users"]
        }}

        $pInfo = Resolve-PrincipalInfo -IdentityRef $idRef
        if (-not $pInfo) {{ continue }}

        if ($pInfo.IsOrphan) {{
            $entries.Add(@{{
                username = $null
                principal_name = $idRef
                principal_sid = $pInfo.Sid
                principal_type = "ORPHAN_SID"
                access_level = $lvl
                raw_rights = $rawRights
                access_control_type = $ctlType
                access_source = "DIRECT"
                via_group = $null
                is_inherited = $isInh
                share_permission = $sharePerm
            }})
        }} elseif ($pInfo.IsSpecial) {{
            $entries.Add(@{{
                username = $null
                principal_name = $idRef
                principal_sid = $null
                principal_type = "SPECIAL_GROUP"
                access_level = $lvl
                raw_rights = $rawRights
                access_control_type = $ctlType
                access_source = "GROUP"
                via_group = $idRef
                is_inherited = $isInh
                share_permission = $sharePerm
            }})
        }} elseif ($pInfo.IsGroup) {{
            $grpSam = if ($pInfo.SamAccountName) {{ $pInfo.SamAccountName }} else {{ $idRef }}
            $members = Get-ExpandedGroupUsers -GroupName $grpSam
            foreach ($u in $members) {{
                $entries.Add(@{{
                    username = $u.SamAccountName
                    principal_name = $u.SamAccountName
                    principal_sid = $u.Sid
                    principal_type = "USER"
                    access_level = $lvl
                    raw_rights = $rawRights
                    access_control_type = $ctlType
                    access_source = "GROUP"
                    via_group = $idRef
                    is_inherited = $isInh
                    share_permission = $sharePerm
                }})
            }}
        }} else {{
            $sam = if ($pInfo.SamAccountName) {{ $pInfo.SamAccountName }} else {{ $idRef }}
            $entries.Add(@{{
                username = $sam
                principal_name = $idRef
                principal_sid = $pInfo.Sid
                principal_type = "USER"
                access_level = $lvl
                raw_rights = $rawRights
                access_control_type = $ctlType
                access_source = "DIRECT"
                via_group = $null
                is_inherited = $isInh
                share_permission = $sharePerm
            }})
        }}
    }}
    return ,$entries.ToArray()
}}

# --- Enumerate Level 1 and Level 2 directories ---
$shareCatalog = Get-ShareAccessMap -ComputerName $ServerName
$scanRoots = @()
$trimmedRoot = $RootPath.TrimEnd("\\")
if ($trimmedRoot -eq "\\\\$ServerName") {{
    # Bare \\wa-files: enumerate non-hidden SMB shares as Level 1 roots
    if ($shareCatalog.Count -gt 0) {{
        foreach ($item in $shareCatalog.Values) {{
            $scanRoots += [PSCustomObject]@{{ ShareName = $item.ShareName; Path = $item.UncPath; SharePermMap = $item.PerPrincipal }}
        }}
    }} else {{
        throw "No SMB shares discovered on $trimmedRoot. Specify -RootPath \\\\$ServerName\\<ShareName> explicitly."
    }}
}} else {{
    $parts = $trimmedRoot.TrimStart("\\").Split("\\")
    $sName = if ($parts.Length -ge 2) {{ $parts[1] }} else {{ "" }}
    $spMap = if ($shareCatalog.ContainsKey($sName)) {{ $shareCatalog[$sName].PerPrincipal }} else {{ $null }}
    # Treat each direct subfolder under RootPath as Level 1
    $l1Dirs = Get-ChildItem -LiteralPath $trimmedRoot -Directory -ErrorAction Stop | Where-Object {{ $_.Name -notin $ExcludedFolders }}
    foreach ($d1 in $l1Dirs) {{
        $scanRoots += [PSCustomObject]@{{ ShareName = $sName; Path = $d1.FullName; SharePermMap = $spMap }}
    }}
}}

$foldersPayload = New-Object System.Collections.Generic.List[object]
foreach ($root in $scanRoots) {{
    $l1Path = $root.Path.TrimEnd("\\")
    $l1Name = if ($root.ShareName -and ($l1Path -ieq "\\\\$ServerName\\$($root.ShareName)")) {{
        $root.ShareName
    }} else {{
        ($l1Path.TrimEnd("\\").Split("\\") | Where-Object {{ $_ }})[-1]
    }}
    if (-not $l1Name -or ($l1Name -in $ExcludedFolders)) {{ continue }}

    $l1Entries = Get-FolderEntries -FolderPath $l1Path -SharePermMap $root.SharePermMap
    $foldersPayload.Add(@{{
        share_name = $root.ShareName
        root_folder_name = $l1Name
        folder_name = $l1Name
        folder_path = $l1Path
        parent_path = $null
        depth = 1
        entries = if ($l1Entries) {{ [object[]]$l1Entries }} else {{ @() }}
    }})

    $l2Dirs = Get-ChildItem -LiteralPath $l1Path -Directory -ErrorAction SilentlyContinue | Where-Object {{ $_.Name -notin $ExcludedFolders }}
    foreach ($d2 in $l2Dirs) {{
        $l2Entries = Get-FolderEntries -FolderPath $d2.FullName -SharePermMap $root.SharePermMap
        $foldersPayload.Add(@{{
            share_name = $root.ShareName
            root_folder_name = $l1Name
            folder_name = $d2.Name
            folder_path = $d2.FullName.TrimEnd("\\")
            parent_path = $l1Path
            depth = 2
            entries = if ($l2Entries) {{ [object[]]$l2Entries }} else {{ @() }}
        }})
    }}
}}

$sw.Stop()
$bodyObj = @{{
    server_name = $ServerName
    root_path = $RootPath
    agent_host = $env:COMPUTERNAME
    scan_duration_ms = [int]$sw.ElapsedMilliseconds
    allow_empty_wipe = $false
    folders = [object[]]$foldersPayload.ToArray()
}}
$jsonBody = $bodyObj | ConvertTo-Json -Depth 10 -Compress

if ($DryRun) {{
    $totalEntries = 0
    $l1Names = @()
    foreach ($f in $foldersPayload) {{
        $totalEntries += $f.entries.Count
        if ($f.depth -eq 1) {{ $l1Names += $f.root_folder_name }}
    }}
    Write-Host "DRY RUN: Scanned $($foldersPayload.Count) folders ($totalEntries permission entries) in $($sw.ElapsedMilliseconds) ms." -ForegroundColor Cyan
    Write-Host "AD Group Expansion Mode: $adMode" -ForegroundColor Cyan
    if ($l1Names.Count -gt 0) {{
        Write-Host "Level 1 Roots ($($l1Names.Count)): $($l1Names -join ', ')" -ForegroundColor Cyan
    }}
    return
}}

$endpoint = "$($CiamUrl.TrimEnd('/'))/api/v1/file-shares/agent/sync"
$headers = @{{
    "Content-Type" = "application/json; charset=utf-8"
    "X-FileShare-API-Key" = $ApiKey
}}
$utf8Bytes = [System.Text.Encoding]::UTF8.GetBytes($jsonBody)
$response = Invoke-RestMethod -Uri $endpoint -Method Post -Headers $headers -Body $utf8Bytes -TimeoutSec 120
Write-Host "[OK] $($response.message) (Run: $($response.run_code))" -ForegroundColor Green
'''
