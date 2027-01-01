"""
Standard Security Event ID Taxonomy & Audit Log Enrichment Engine (v2.20.0).

Inspired by Microsoft Windows Security Event IDs (46xx/47xx) extended with
structured Enterprise CIAM ranges (51xx-59xx) for centralized audit logging,
cross-spoke correlation, filtering, and standard SIEM export (CEF/RFC 5424/ECS/Splunk HEC).
"""
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

SEVERITY_LEVELS = ("INFO", "LOW", "MEDIUM", "HIGH", "CRITICAL")
SEVERITY_RANK: Dict[str, int] = {
    "INFO": 0,
    "LOW": 1,
    "MEDIUM": 2,
    "HIGH": 3,
    "CRITICAL": 4,
}
SEVERITY_TO_CEF: Dict[str, int] = {
    "INFO": 1,
    "LOW": 3,
    "MEDIUM": 5,
    "HIGH": 8,
    "CRITICAL": 10,
}
SEVERITY_TO_SYSLOG: Dict[str, int] = {
    "INFO": 6,      # Informational
    "LOW": 5,       # Notice
    "MEDIUM": 4,    # Warning
    "HIGH": 3,      # Error
    "CRITICAL": 2,  # Critical
}

CATEGORY_LABELS: Dict[str, str] = {
    "AUTH": "การยืนยันตัวตนและเซสชัน",
    "IDENTITY": "การจัดการบัญชีและสิทธิ์",
    "POLICY": "นโยบายและการตั้งค่าระบบ",
    "WEBAUTHN": "Passkey / Biometric",
    "SYNC": "การซิงก์และกำกับดูแล",
    "HR_GOVERNANCE": "HR Watchtower พนักงานลาออก",
    "SYSTEM_ALERT": "แจ้งเตือนและรายงานระบบ",
    "SPOKE_APP": "เหตุการณ์จากระบบลูก (Spoke)",
    "GENERAL": "ทั่วไป",
}

SENSITIVE_KEY_MARKERS = (
    "password",
    "passwd",
    "secret",
    "token",
    "api_key",
    "apikey",
    "authorization",
    "cookie",
    "private_key",
    "client_secret",
    "smtp_password",
    "bot_token",
    "auth_token",
    "subscription_key",
    "ocp-apim-subscription-key",
    "backup_passphrase",
    "backup_api_key",
    "x-backup-api-key",
)


@dataclass(frozen=True)
class AuditEventDef:
    event_id: int
    code: str
    category: str
    category_th: str
    label_th: str
    label_en: str
    default_severity: str
    windows_ref: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "event_id": self.event_id,
            "code": self.code,
            "category": self.category,
            "category_th": self.category_th,
            "label_th": self.label_th,
            "label_en": self.label_en,
            "default_severity": self.default_severity,
            "windows_ref": self.windows_ref,
        }


EVENT_CATALOG: Dict[int, AuditEventDef] = {
    # --- AUTH (Windows 46xx / 4740) ---
    4624: AuditEventDef(4624, "LOGON_SUCCESS", "AUTH", CATEGORY_LABELS["AUTH"], "เข้าสู่ระบบสำเร็จ", "Account Logon Success", "INFO", "MS Event ID 4624"),
    4625: AuditEventDef(4625, "LOGON_FAILED", "AUTH", CATEGORY_LABELS["AUTH"], "เข้าสู่ระบบล้มเหลว / ถูกปฏิเสธ", "Account Logon Failed", "MEDIUM", "MS Event ID 4625"),
    4634: AuditEventDef(4634, "LOGOFF", "AUTH", CATEGORY_LABELS["AUTH"], "ออกจากระบบ", "Account Logoff", "INFO", "MS Event ID 4634"),
    4647: AuditEventDef(4647, "IDLE_LOGOFF", "AUTH", CATEGORY_LABELS["AUTH"], "ตัดเซสชันอัตโนมัติ (Idle Timeout)", "Idle Session Timeout Logoff", "LOW", "MS Event ID 4647"),
    4648: AuditEventDef(4648, "SSO_EXPLICIT_LOGON", "AUTH", CATEGORY_LABELS["AUTH"], "ยืนยันตัวตนข้ามระบบ (SSO / OIDC)", "OIDC / SSO Explicit Authorization", "INFO", "MS Event ID 4648"),
    4740: AuditEventDef(4740, "ACCOUNT_LOCKOUT_OR_BOT", "AUTH", CATEGORY_LABELS["AUTH"], "บัญชีถูกล็อก / บล็อกบอทและ Rate Limit", "Account Locked Out / Bot Defense Blocked", "HIGH", "MS Event ID 4740"),

    # --- IDENTITY (Windows 47xx) ---
    4720: AuditEventDef(4720, "ACCOUNT_CREATED", "IDENTITY", CATEGORY_LABELS["IDENTITY"], "สร้างบัญชีผู้ใช้ / ค้นพบบัญชีใหม่", "User Account Created / Discovered", "LOW", "MS Event ID 4720"),
    4722: AuditEventDef(4722, "ACCOUNT_ENABLED", "IDENTITY", CATEGORY_LABELS["IDENTITY"], "เปิดใช้งานบัญชีผู้ใช้", "User Account Enabled", "LOW", "MS Event ID 4722"),
    4723: AuditEventDef(4723, "PASSWORD_CHANGED", "IDENTITY", CATEGORY_LABELS["IDENTITY"], "ผู้ใช้เปลี่ยนรหัสผ่านเอง", "Password Changed (Self-Service)", "LOW", "MS Event ID 4723"),
    4724: AuditEventDef(4724, "PASSWORD_RESET", "IDENTITY", CATEGORY_LABELS["IDENTITY"], "ผู้ดูแลระบบรีเซ็ตรหัสผ่าน", "Password Reset (Admin)", "MEDIUM", "MS Event ID 4724"),
    4725: AuditEventDef(4725, "ACCOUNT_DISABLED", "IDENTITY", CATEGORY_LABELS["IDENTITY"], "ปิดใช้งาน / ระงับสิทธิ์บัญชีผู้ใช้", "User Account Disabled / Offboarded", "HIGH", "MS Event ID 4725"),
    4726: AuditEventDef(4726, "ACCOUNT_DELETED", "IDENTITY", CATEGORY_LABELS["IDENTITY"], "ลบบัญชีผู้ใช้", "User Account Deleted", "HIGH", "MS Event ID 4726"),
    4728: AuditEventDef(4728, "PRIVILEGE_MODIFIED", "IDENTITY", CATEGORY_LABELS["IDENTITY"], "เปลี่ยนแปลงบทบาทและสิทธิ์ผู้ดูแล", "Role / Privilege Modified", "HIGH", "MS Event ID 4728"),
    4738: AuditEventDef(4738, "ACCOUNT_MODIFIED", "IDENTITY", CATEGORY_LABELS["IDENTITY"], "แก้ไข / เชื่อมโยงบัญชี / ข้อยกเว้น", "User Account Modified / Linked / Synced", "LOW", "MS Event ID 4738"),
    4670: AuditEventDef(4670, "FILE_SHARE_PERMISSION_CHANGED", "IDENTITY", CATEGORY_LABELS["IDENTITY"], "เปลี่ยนแปลง/ถอดถอนสิทธิ์ File Share", "File Share Permission Changed", "MEDIUM", "MS Event ID 4670"),

    # --- POLICY (Windows 4719 + CIAM 51xx) ---
    4719: AuditEventDef(4719, "POLICY_CHANGED", "POLICY", CATEGORY_LABELS["POLICY"], "แก้ไขการตั้งค่าระบบ / นโยบายความปลอดภัย", "System Security / Audit Policy Changed", "MEDIUM", "MS Event ID 4719"),
    5101: AuditEventDef(5101, "APP_CREATED", "POLICY", CATEGORY_LABELS["POLICY"], "ลงทะเบียนระบบลูกใหม่", "Connected App Created", "MEDIUM", "CIAM-5101"),
    5102: AuditEventDef(5102, "APP_MODIFIED", "POLICY", CATEGORY_LABELS["POLICY"], "แก้ไขการตั้งค่าระบบลูก", "Connected App Modified", "MEDIUM", "CIAM-5102"),
    5103: AuditEventDef(5103, "APP_DELETED", "POLICY", CATEGORY_LABELS["POLICY"], "ลบระบบลูกออกจาก CIAM", "Connected App Deleted", "HIGH", "CIAM-5103"),
    5104: AuditEventDef(5104, "CREDENTIALS_INSPECTED", "POLICY", CATEGORY_LABELS["POLICY"], "เปิดดู Secret / API Key ระบบลูก", "Sensitive Credentials Inspected", "HIGH", "CIAM-5104"),
    5105: AuditEventDef(5105, "BLUEPRINT_ACCESSED", "POLICY", CATEGORY_LABELS["POLICY"], "เข้าดูหรือส่งออก System Blueprint / Starter Kit", "System Blueprint / Starter Kit Accessed", "INFO", "CIAM-5105"),

    # --- WEBAUTHN (CIAM 52xx) ---
    5201: AuditEventDef(5201, "PASSKEY_REGISTERED", "WEBAUTHN", CATEGORY_LABELS["WEBAUTHN"], "ลงทะเบียน Face ID / Passkey", "Passkey Registered", "LOW", "CIAM-5201"),
    5202: AuditEventDef(5202, "PASSKEY_REVOKED", "WEBAUTHN", CATEGORY_LABELS["WEBAUTHN"], "เพิกถอนอุปกรณ์ Passkey", "Passkey Revoked", "MEDIUM", "CIAM-5202"),
    5203: AuditEventDef(5203, "PASSKEY_CLONE_DETECTED", "WEBAUTHN", CATEGORY_LABELS["WEBAUTHN"], "ตรวจพบความผิดปกติ / โคลน Passkey", "Passkey Clone / Tamper Detected", "CRITICAL", "CIAM-5203"),

    # --- SYNC (CIAM 53xx) ---
    5301: AuditEventDef(5301, "SYNC_EXECUTED", "SYNC", CATEGORY_LABELS["SYNC"], "ซิงก์ข้อมูลบัญชี AD / ระบบลูก", "Directory / Spoke Sync Executed", "INFO", "CIAM-5301"),
    5302: AuditEventDef(5302, "SPOKE_OVERRIDE_REJECTED", "SYNC", CATEGORY_LABELS["SYNC"], "ปฏิเสธการเขียนทับสิทธิ์จากระบบลูก (Authority Lock)", "Spoke Override Rejected", "MEDIUM", "CIAM-5302"),
    5303: AuditEventDef(5303, "AD_MASS_DISABLE_GUARD", "SYNC", CATEGORY_LABELS["SYNC"], "ระงับการซิงก์ AD อัตโนมัติ (Mass-Disable Guard)", "AD Mass-Disable Safety Guard Triggered", "CRITICAL", "CIAM-5303"),
    5304: AuditEventDef(5304, "FILE_SHARE_SYNC", "SYNC", CATEGORY_LABELS["SYNC"], "ซิงก์ข้อมูลสิทธิ์ File Share", "File Share Access Snapshot Synced", "INFO", "CIAM-5304"),
    5305: AuditEventDef(5305, "BACKUP_EXECUTED", "SYNC", CATEGORY_LABELS["SYNC"], "สำรองข้อมูลฐานข้อมูล Central IAM", "Database Backup Executed", "INFO", "CIAM-5305"),

    # --- HR GOVERNANCE (CIAM 54xx) ---
    5401: AuditEventDef(5401, "HR_AUTO_BLOCK", "HR_GOVERNANCE", CATEGORY_LABELS["HR_GOVERNANCE"], "ระงับสิทธิ์อัตโนมัติจากข้อมูล HR ลาออก", "HR Resignation Auto-Block", "HIGH", "CIAM-5401"),
    5402: AuditEventDef(5402, "HR_SCHEDULED", "HR_GOVERNANCE", CATEGORY_LABELS["HR_GOVERNANCE"], "ตั้งคิวระงับสิทธิ์พนักงานลาออกล่วงหน้า", "HR Future Resignation Scheduled", "LOW", "CIAM-5402"),
    5403: AuditEventDef(5403, "HR_MASS_BLOCK_GUARD", "HR_GOVERNANCE", CATEGORY_LABELS["HR_GOVERNANCE"], "ระงับการปิดบัญชีหมู่จากไฟล์ HR (Circuit Breaker)", "HR Mass-Block Safety Guard Triggered", "CRITICAL", "CIAM-5403"),
    5404: AuditEventDef(5404, "HR_GOVERNANCE_ACTION", "HR_GOVERNANCE", CATEGORY_LABELS["HR_GOVERNANCE"], "ผูกตัวตน / ยกเลิกการบล็อก / นำเข้า HR Seed", "HR Record Governance Action", "LOW", "CIAM-5404"),

    # --- SYSTEM ALERTS (CIAM 55xx) ---
    5501: AuditEventDef(5501, "DAILY_DIGEST_SENT", "SYSTEM_ALERT", CATEGORY_LABELS["SYSTEM_ALERT"], "ส่งรายงานความปลอดภัยประจำวันทางอีเมล", "Daily Security Digest Sent", "INFO", "CIAM-5501"),
    5502: AuditEventDef(5502, "INFRA_ALERT", "SYSTEM_ALERT", CATEGORY_LABELS["SYSTEM_ALERT"], "แจ้งเตือนสถานะ AD / SAP / ระบบผ่าน Telegram", "Infrastructure Health / Telegram Alert", "MEDIUM", "CIAM-5502"),
    5503: AuditEventDef(5503, "PUSH_BROADCAST", "SYSTEM_ALERT", CATEGORY_LABELS["SYSTEM_ALERT"], "ส่งแจ้งเตือนแบบ Broadcast (Web Push)", "Push Notification Broadcast", "INFO", "CIAM-5503"),
    5504: AuditEventDef(5504, "SIEM_FORWARD_EVENT", "SYSTEM_ALERT", CATEGORY_LABELS["SYSTEM_ALERT"], "ทดสอบหรือส่งต่อ Log ไปยัง External SIEM", "External SIEM Forwarding / Test", "INFO", "CIAM-5504"),
    5505: AuditEventDef(5505, "THREAT_PATTERN_DETECTED", "SYSTEM_ALERT", CATEGORY_LABELS["SYSTEM_ALERT"], "ตรวจพบพฤติกรรมต้องสงสัย / ภัยคุกคามความปลอดภัย", "Suspicious Security Pattern / Threat Detected", "HIGH", "CIAM-5505"),

    # --- SPOKE APPS & FALLBACK (CIAM 56xx / 5999) ---
    5601: AuditEventDef(5601, "SPOKE_BREAK_GLASS", "SPOKE_APP", CATEGORY_LABELS["SPOKE_APP"], "เปิด/ปิดโหมดฉุกเฉิน Break-Glass บนระบบลูก", "Spoke Break-Glass Mode Changed", "CRITICAL", "CIAM-5601"),
    5602: AuditEventDef(5602, "SPOKE_DATA_EXPORT", "SPOKE_APP", CATEGORY_LABELS["SPOKE_APP"], "ส่งออกข้อมูลหรือรายงานจากระบบลูก", "Spoke Sensitive Data Export", "LOW", "CIAM-5602"),
    5603: AuditEventDef(5603, "SPOKE_GENERAL_EVENT", "SPOKE_APP", CATEGORY_LABELS["SPOKE_APP"], "เหตุการณ์ทั่วไปจากระบบลูก (Spoke Event)", "Spoke Business / General Audit Event", "INFO", "CIAM-5603"),
    5999: AuditEventDef(5999, "GENERAL_EVENT", "GENERAL", CATEGORY_LABELS["GENERAL"], "เหตุการณ์ทั่วไปของระบบ", "General Unclassified Event", "INFO", "CIAM-5999"),
}

ACTION_TO_EVENT_ID: Dict[str, int] = {
    # AUTH
    "ADMIN_LOGIN_SUCCESS": 4624,
    "USER_LOGIN_SUCCESS": 4624,
    "LOGIN_SUCCESS": 4624,
    "PASSKEY_LOGIN_SUCCESS": 4624,
    "SSO_LOGIN_SUCCESS": 4624,
    "SPOKE_LOGIN_SUCCESS": 4624,

    "ADMIN_LOGIN_FAILED": 4625,
    "USER_LOGIN_FAILED": 4625,
    "LOGIN_FAILED": 4625,
    "PASSKEY_LOGIN_FAILED": 4625,
    "ADMIN_LOGIN_INACTIVE": 4625,
    "PASSKEY_LOGIN_BLOCKED_INACTIVE_AD": 4625,
    "HR_RESIGNED_LOGIN_BLOCKED": 4625,

    "USER_LOGOUT": 4634,
    "ADMIN_LOGOUT": 4634,
    "SSO_LOGOUT": 4634,
    "SPOKE_LOGOUT": 4634,

    "SESSION_IDLE_TIMEOUT_LOGOUT": 4647,
    "SESSION_IDLE_TIMEOUT": 4647,

    "SSO_AUTHORIZE": 4648,
    "SSO_SEAMLESS_LOGIN": 4648,
    "SSO_PORTAL_LAUNCH": 4648,
    "OIDC_TOKEN_ISSUED": 4648,

    "ADMIN_ACCOUNT_LOCKED": 4740,
    "ADMIN_LOGIN_LOCKED": 4740,
    "IP_RATE_LIMITED": 4740,
    "BOT_HONEYPOT_DETECTED": 4740,
    "BOT_TIMING_VIOLATION": 4740,

    # IDENTITY
    "CREATE_USER": 4720,
    "CREATE_LOCAL_PORTAL_ACCOUNT": 4720,
    "PROVISION_USER": 4720,
    "ASSIGN_SPOKE_ACCESS": 4720,
    "AD_ACCOUNT_DISCOVERED": 4720,
    "SPOKE_ACCOUNT_DISCOVERED": 4720,
    "AGENT_CMD_PROVISION_USER": 4720,

    "ENABLE_USER": 4722,
    "ENABLE_SPOKE_ACCESS": 4722,
    "AD_ACCOUNT_ENABLED": 4722,
    "AGENT_CMD_ENABLE_USER": 4722,

    "PASSWORD_CHANGED": 4723,
    "USER_PASSWORD_CHANGE": 4723,

    "PASSWORD_RESET": 4724,
    "ADMIN_PASSWORD_RESET": 4724,

    "OFFBOARD_USER": 4725,
    "OFFBOARD": 4725,
    "DISABLE_USER": 4725,
    "DISABLE_SPOKE_ACCESS": 4725,
    "AD_ACCOUNT_DISABLED": 4725,
    "DEPROVISION_USER": 4725,
    "DISPATCH_DEPROVISION": 4725,
    "AGENT_CMD_DISABLE_USER": 4725,

    "DELETE_USER": 4726,
    "SPOKE_ACCOUNT_DELETED": 4726,

    "USER_ROLE_UPDATED": 4728,
    "ROLE_CHANGED": 4728,
    "PERMISSION_UPDATED": 4728,

    "UPDATE_ADMIN_PROFILE": 4738,
    "LINK_APP_ACCOUNT": 4738,
    "MERGE_IDENTITY": 4738,
    "SPOKE_STATUS_CHANGED": 4738,
    "LOCK_ACCOUNT_STATUS": 4738,
    "UNLOCK_ACCOUNT_STATUS": 4738,
    "ADMIN_LOCK_STATUS": 4738,
    "ADMIN_UNLOCK_STATUS": 4738,
    "APPROVE_EXCEPTION": 4738,
    "REVOKE_EXCEPTION": 4738,
    "FILE_SHARE_ACCESS_GRANTED": 4670,
    "FILE_SHARE_ACCESS_REVOKED": 4670,
    "FILE_SHARE_ACCESS_CHANGED": 4670,

    # POLICY
    "UPDATE_SYSTEM_SETTING": 4719,
    "UPDATE_AD_CLUSTER": 4719,
    "WEB_PUSH_CONFIG_UPDATED": 4719,
    "SIEM_CONFIG_UPDATED": 4719,
    "THREAT_CONFIG_UPDATED": 4719,
    "HUMANSOFT_CONFIG_UPDATED": 4719,
    "SYNC_SCHEDULE_UPDATED": 4719,
    "AI_SETTINGS_UPDATED": 4719,
    "FILE_SHARE_CONFIG_UPDATED": 4719,
    "FILE_SHARE_KEY_ROTATED": 4719,
    "BACKUP_CONFIG_UPDATED": 4719,
    "BACKUP_KEY_ROTATED": 4719,
    "BACKUP_PASSPHRASE_UPDATED": 4719,
    "BACKUP_DELETED": 4719,

    "CREATE_APP": 5101,
    "UPDATE_APP": 5102,
    "DELETE_APP": 5103,
    "VIEW_APP_CREDENTIALS": 5104,
    "VIEW_FILE_SHARE_KEY": 5104,
    "VIEW_SYSTEM_BLUEPRINT": 5105,
    "EXPORT_SYSTEM_BLUEPRINT": 5105,
    "EXPORT_STARTER_KIT": 5105,

    # WEBAUTHN
    "PASSKEY_REGISTERED": 5201,
    "PASSKEY_REVOKED": 5202,
    "PASSKEY_CLONE_DETECTED": 5203,

    # SYNC
    "SYNC": 5301,
    "SYNC_ALL_APPS": 5301,
    "SYNC_AD_DIRECT": 5301,
    "AGENT_CMD_REQUEST_FULL_SYNC": 5301,
    "SPOKE_OVERRIDE_REJECTED": 5302,
    "AD_SYNC_MASS_DISABLE_BLOCKED": 5303,
    "FILE_SHARE_SYNC_EMPTY_BLOCKED": 5303,
    "FILE_SHARE_SYNC_COMPLETED": 5304,
    "BACKUP_CREATED": 5305,
    "BACKUP_FAILED": 5305,

    # HR GOVERNANCE
    "HR_AUTO_BLOCK_RESIGNED": 5401,
    "HR_RESIGNATION_SCHEDULED": 5402,
    "HR_MASS_BLOCK_GUARD_TRIGGERED": 5403,
    "HR_IDENTITY_LINKED": 5404,
    "HR_RECORD_DISMISSED": 5404,
    "HR_BLOCK_CLEARED": 5404,
    "HR_MASTER_SEED_IMPORT": 5404,
    "HUMANSOFT_SYNC_COMPLETED": 5404,
    "HUMANSOFT_SYNC_FAILED": 5404,
    "HUMANSOFT_PENDING_DISABLE_DETECTED": 5404,
    "HUMANSOFT_NEW_HIRE_DETECTED": 5404,
    "HUMANSOFT_SNAPSHOT_LINKED": 5404,

    # SYSTEM ALERT
    "DAILY_EMAIL_DIGEST": 5501,
    "TELEGRAM_HEALTH_ALERT": 5502,
    "TEST_TELEGRAM_DM": 5502,
    "WEB_PUSH_BROADCAST": 5503,
    "SIEM_TEST_DELIVERY": 5504,
    "SIEM_FORWARD_FAILED": 5504,
    "THREAT_PATTERN_DETECTED": 5505,

    # SPOKE APP
    "BREAK_GLASS_ACTIVATED": 5601,
    "BREAK_GLASS_DEACTIVATED": 5601,
    "SPOKE_BREAK_GLASS": 5601,
    "DATA_EXPORT": 5602,
    "REPORT_EXPORT": 5602,
    "FILE_SHARE_REPORT_EXPORT": 5602,
    "ACCOUNT_CHANGE_REPORT_EXPORT": 5602,
    "BACKUP_DOWNLOADED": 5602,
    "BACKUP_PULL_DOWNLOADED": 5602,
}


def _match_action_to_event_id(action_upper: str, source_upper: str) -> int:
    if action_upper in ACTION_TO_EVENT_ID:
        return ACTION_TO_EVENT_ID[action_upper]
    if action_upper.startswith("TELEGRAM_AD_") or action_upper.startswith("TELEGRAM_SAP_"):
        return 5502
    if action_upper.startswith("AGENT_CMD_"):
        suffix = action_upper.replace("AGENT_CMD_", "", 1)
        if suffix in ACTION_TO_EVENT_ID:
            return ACTION_TO_EVENT_ID[suffix]
        return 5301
    if "BREAK_GLASS" in action_upper:
        return 5601
    if source_upper and source_upper != "CIAM":
        return 5603
    return 5999


def normalize_severity(raw: Optional[str], fallback: str = "INFO") -> str:
    clean = (raw or "").strip().upper()
    if clean in SEVERITY_RANK:
        return clean
    if clean in ("WARN", "WARNING"):
        return "MEDIUM"
    if clean in ("ERROR", "ERR"):
        return "HIGH"
    if clean in ("FATAL", "EMERGENCY", "ALERT"):
        return "CRITICAL"
    return fallback if fallback in SEVERITY_RANK else "INFO"


def resolve_event_metadata(
    action_type: str,
    explicit_event_id: Optional[int] = None,
    status: Optional[str] = None,
    source_app_code: Optional[str] = None,
    explicit_category: Optional[str] = None,
    explicit_severity: Optional[str] = None,
) -> Dict[str, Any]:
    """Resolve canonical Event ID, category, severity, and display labels."""
    action_upper = (action_type or "").strip().upper()
    source_upper = (source_app_code or "CIAM").strip().upper()
    status_upper = (status or "").strip().upper()

    if explicit_event_id is not None and int(explicit_event_id) in EVENT_CATALOG:
        resolved_id = int(explicit_event_id)
    elif explicit_event_id is not None and int(explicit_event_id) > 0:
        resolved_id = int(explicit_event_id)
    else:
        resolved_id = _match_action_to_event_id(action_upper, source_upper)

    ev_def = EVENT_CATALOG.get(resolved_id)
    if ev_def:
        category = (explicit_category or "").strip().upper() or ev_def.category
        severity = (
            normalize_severity(explicit_severity, ev_def.default_severity)
            if explicit_severity
            else ev_def.default_severity
        )
        label_th = ev_def.label_th
        label_en = ev_def.label_en
        windows_ref = ev_def.windows_ref
    else:
        fallback_cat = "SPOKE_APP" if source_upper != "CIAM" else "GENERAL"
        category = (explicit_category or "").strip().upper() or fallback_cat
        severity = normalize_severity(explicit_severity, "INFO")
        label_th = f"เหตุการณ์รหัส {resolved_id}"
        label_en = action_upper or f"Event {resolved_id}"
        windows_ref = f"CUSTOM-{resolved_id}"

    # Escalate severity on FAILED outcomes for auth/identity/policy/sync actions
    if status_upper in ("FAILED", "ERROR", "PARTIAL_FAILED") and not explicit_severity:
        if SEVERITY_RANK.get(severity, 0) < SEVERITY_RANK["MEDIUM"]:
            if resolved_id in (4624, 4625, 4648, 4725, 4728, 4719, 5301, 5504):
                severity = "MEDIUM"
            elif resolved_id in (4740, 5203, 5303, 5403, 5601):
                severity = "HIGH"

    return {
        "event_id": resolved_id,
        "event_category": category,
        "severity": severity,
        "source_app_code": source_upper,
        "label_th": label_th,
        "label_en": label_en,
        "windows_ref": windows_ref,
    }


def get_event_definition(
    event_id: Optional[int],
    action_type: Optional[str] = None,
    source_app_code: Optional[str] = None,
) -> Dict[str, Any]:
    """Lookup display metadata for a persisted audit log record."""
    resolved_id = int(event_id) if event_id else _match_action_to_event_id(
        (action_type or "").strip().upper(),
        (source_app_code or "CIAM").strip().upper(),
    )
    ev_def = EVENT_CATALOG.get(resolved_id)
    if ev_def:
        return ev_def.to_dict()
    return {
        "event_id": resolved_id,
        "code": (action_type or f"EVENT_{resolved_id}").upper(),
        "category": "SPOKE_APP" if (source_app_code or "CIAM").upper() != "CIAM" else "GENERAL",
        "category_th": CATEGORY_LABELS["SPOKE_APP"] if (source_app_code or "CIAM").upper() != "CIAM" else CATEGORY_LABELS["GENERAL"],
        "label_th": f"เหตุการณ์รหัส {resolved_id}",
        "label_en": action_type or f"Event {resolved_id}",
        "default_severity": "INFO",
        "windows_ref": f"CUSTOM-{resolved_id}",
    }


def list_event_catalog() -> List[Dict[str, Any]]:
    return [EVENT_CATALOG[eid].to_dict() for eid in sorted(EVENT_CATALOG.keys())]


def list_event_categories() -> List[Dict[str, str]]:
    return [{"code": code, "label_th": label} for code, label in CATEGORY_LABELS.items()]


def scrub_sensitive_data(obj: Any, _depth: int = 0) -> Any:
    """Recursively redact sensitive keys from JSON details before persistence/SIEM forwarding."""
    if _depth > 8:
        return "***TRUNCATED***"
    if isinstance(obj, dict):
        cleaned: Dict[str, Any] = {}
        for k, v in obj.items():
            key_low = str(k).strip().lower()
            if any(marker in key_low for marker in SENSITIVE_KEY_MARKERS):
                cleaned[k] = "***REDACTED***"
            else:
                cleaned[k] = scrub_sensitive_data(v, _depth + 1)
        return cleaned
    if isinstance(obj, list):
        return [scrub_sensitive_data(item, _depth + 1) for item in obj]
    return obj
