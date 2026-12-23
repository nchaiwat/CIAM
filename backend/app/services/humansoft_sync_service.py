"""
HumanSoft Open API Shadow Read-Only HR Sync Service.

Zero-Risk Decoupled Architecture (Phase 1):
- Stores HumanSoft employee records in isolated `hr_employee_snapshots` table.
- NEVER auto-disables AD, SSO, or Spoke accounts during sync.
- NEVER overwrites core AD columns (`username`, `is_active_in_ad`, `full_name`, `email`, `department`, `ad_guid`).
- Strict 3-key matching (`company_id` + `hr_external_id` + `employee_code`) — never matches by name alone.
- Fail-closed: aborts run immediately on API error, HTTP 429 exhaustion, or incomplete `_TOTAL_RECORDS`.
- Encrypts `Ocp-Apim-Subscription-Key` at rest using Fernet derived from `settings.SECRET_KEY`.
"""
import base64
import hashlib
import html
import json
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import desc, func, or_
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.connectors.humansoft import (
    HumanSoftApiError,
    HumanSoftConnector,
    HumanSoftIncompleteDataError,
    HumanSoftRateLimitError,
    encode_company_id_base64,
    resolve_humansoft_base_url,
)
from app.core.config import settings
from app.models.application import ConnectedApplication
from app.models.audit import IamAuditLog
from app.models.hr_offboarding import HrApiSyncRun, HrEmployeeSnapshot
from app.models.identity import MasterIdentity
from app.models.mapping import AppAccountMapping
from app.models.setting import SystemSetting
from app.services.hr_offboarding_service import (
    _is_protected_identity,
    _normalize_emp_id,
    enforce_hr_resignation_for_identity,
    get_bangkok_now,
    normalize_thai_name,
    parse_flexible_date,
    send_hr_offboarding_notifications,
)

logger = logging.getLogger("ciam.humansoft_sync")

HUMANSOFT_CONFIG_KEY = "humansoft_api_config"
PROVIDER_HUMANSOFT = "HUMANSOFT"
INFO_CACHE_HOURS = 24
BANGKOK_TZ = timezone(timedelta(hours=7))

DEFAULT_HUMANSOFT_CONFIG: Dict[str, Any] = {
    "enabled": False,
    "schedule_enabled": False,
    "schedule_times": ["08:00", "16:00"],
    "environment": "PROD",
    "sync_mode": "SHADOW_NOTIFY_ONLY",
    "api_key_encrypted": "",
    "company_id": "",
    "identify_user_id": "",
    "language_code": "TH",
    "page_size": 100,
    "notify_telegram": True,
    "notify_web_push": True,
    "include_in_daily_digest": True,
    "alert_cooldown_hours": 24,
    "new_hire_lookback_days": 30,
    "baseline_completed": False,
    "last_run_at": None,
    "last_run_status": None,
    "last_run_summary": None,
    "last_scheduled_slots": {},
}


# ---------------------------------------------------------------------------
# Encryption & Secret Masking Helpers
# ---------------------------------------------------------------------------

def _get_fernet() -> Fernet:
    digest = hashlib.sha256((settings.SECRET_KEY or "ciam-fallback-secret").encode("utf-8")).digest()
    fernet_key = base64.urlsafe_b64encode(digest)
    return Fernet(fernet_key)


def _encrypt_api_key(plain: str) -> str:
    clean = (plain or "").strip()
    if not clean:
        return ""
    return _get_fernet().encrypt(clean.encode("utf-8")).decode("ascii")


def _decrypt_api_key(encrypted: str) -> str:
    clean = (encrypted or "").strip()
    if not clean:
        return ""
    try:
        return _get_fernet().decrypt(clean.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError, Exception) as exc:
        logger.warning("Failed to decrypt HumanSoft API key: %s", exc)
        return ""


def _mask_api_key(plain: str) -> str:
    clean = (plain or "").strip()
    if not clean:
        return ""
    if len(clean) <= 8:
        return "*" * len(clean)
    return f"{clean[:4]}{'*' * min(12, len(clean) - 8)}{clean[-4:]}"


# ---------------------------------------------------------------------------
# Config Validation & Persistence
# ---------------------------------------------------------------------------

def _sanitize_schedule_times(raw_times: Any) -> List[str]:
    if isinstance(raw_times, str):
        items = [t.strip() for t in raw_times.replace(";", ",").split(",") if t.strip()]
    elif isinstance(raw_times, list):
        items = [str(t).strip() for t in raw_times if str(t).strip()]
    else:
        items = ["08:00", "16:00"]

    valid: List[str] = []
    for item in items:
        parts = item.split(":")
        if len(parts) < 2:
            continue
        try:
            h, m = int(parts[0]), int(parts[1])
        except ValueError:
            continue
        if 0 <= h <= 23 and 0 <= m <= 59:
            fmt = f"{h:02d}:{m:02d}"
            if fmt not in valid:
                valid.append(fmt)
    return valid[:4] or ["08:00", "16:00"]


def _load_raw_config(db: Session) -> Dict[str, Any]:
    setting = db.query(SystemSetting).filter_by(setting_key=HUMANSOFT_CONFIG_KEY).first()
    if not setting or not isinstance(setting.setting_value, dict):
        return dict(DEFAULT_HUMANSOFT_CONFIG)
    merged = {**DEFAULT_HUMANSOFT_CONFIG, **setting.setting_value}
    merged["sync_mode"] = "SHADOW_NOTIFY_ONLY"  # Phase 1 locked read-only shadow mode
    return merged


def _save_raw_config(db: Session, cfg: Dict[str, Any]) -> None:
    cfg["sync_mode"] = "SHADOW_NOTIFY_ONLY"
    setting = db.query(SystemSetting).filter_by(setting_key=HUMANSOFT_CONFIG_KEY).first()
    if not setting:
        setting = SystemSetting(
            setting_key=HUMANSOFT_CONFIG_KEY,
            setting_value=dict(cfg),
            description="HumanSoft Open API Shadow Read-Only HR Sync configuration (encrypted API key)",
        )
        db.add(setting)
    else:
        setting.setting_value = dict(cfg)
        flag_modified(setting, "setting_value")


def get_humansoft_config(db: Session, include_decrypted_key: bool = False) -> Dict[str, Any]:
    cfg = _load_raw_config(db)
    plain_key = _decrypt_api_key(cfg.get("api_key_encrypted") or "")
    env_key = (cfg.get("environment") or "PROD").strip().upper()
    if env_key not in {"PROD", "UAT"}:
        env_key = "PROD"
    raw_company_id = (cfg.get("company_id") or "").strip()

    result: Dict[str, Any] = {
        "enabled": bool(cfg.get("enabled", False)),
        "schedule_enabled": bool(cfg.get("schedule_enabled", False)),
        "schedule_times": _sanitize_schedule_times(cfg.get("schedule_times")),
        "environment": env_key,
        "base_url": resolve_humansoft_base_url(env_key),
        "sync_mode": "SHADOW_NOTIFY_ONLY",
        "has_api_key": bool(plain_key),
        "api_key_masked": _mask_api_key(plain_key),
        "company_id": raw_company_id,
        "company_id_base64": encode_company_id_base64(raw_company_id),
        "identify_user_id": (cfg.get("identify_user_id") or "").strip(),
        "language_code": "EN" if str(cfg.get("language_code") or "TH").upper() == "EN" else "TH",
        "page_size": max(10, min(200, int(cfg.get("page_size") or 100))),
        "notify_telegram": bool(cfg.get("notify_telegram", True)),
        "notify_web_push": bool(cfg.get("notify_web_push", True)),
        "include_in_daily_digest": bool(cfg.get("include_in_daily_digest", True)),
        "alert_cooldown_hours": max(1, min(168, int(cfg.get("alert_cooldown_hours") or 24))),
        "new_hire_lookback_days": max(1, min(365, int(cfg.get("new_hire_lookback_days") or 30))),
        "baseline_completed": bool(cfg.get("baseline_completed", False)),
        "last_run_at": cfg.get("last_run_at"),
        "last_run_status": cfg.get("last_run_status"),
        "last_run_summary": cfg.get("last_run_summary"),
        "last_scheduled_slots": cfg.get("last_scheduled_slots") if isinstance(cfg.get("last_scheduled_slots"), dict) else {},
    }
    if include_decrypted_key:
        result["_decrypted_api_key"] = plain_key
    return result


def save_humansoft_config(
    db: Session,
    payload: Dict[str, Any],
    actor_username: str,
    client_ip: str = "127.0.0.1 (SYSTEM)",
) -> Dict[str, Any]:
    cfg = _load_raw_config(db)
    changed_fields: List[str] = []

    if "enabled" in payload and payload["enabled"] is not None:
        cfg["enabled"] = bool(payload["enabled"])
        changed_fields.append("enabled")
    if "schedule_enabled" in payload and payload["schedule_enabled"] is not None:
        cfg["schedule_enabled"] = bool(payload["schedule_enabled"])
        changed_fields.append("schedule_enabled")
    if "schedule_times" in payload and payload["schedule_times"] is not None:
        cfg["schedule_times"] = _sanitize_schedule_times(payload["schedule_times"])
        changed_fields.append("schedule_times")
    if "environment" in payload and payload["environment"] is not None:
        env_val = str(payload["environment"]).strip().upper()
        resolve_humansoft_base_url(env_val)  # validates PROD / UAT
        cfg["environment"] = env_val
        changed_fields.append("environment")
    if payload.get("clear_api_key"):
        cfg["api_key_encrypted"] = ""
        changed_fields.append("api_key_cleared")
    elif payload.get("api_key") is not None and str(payload["api_key"]).strip():
        raw_new_key = str(payload["api_key"]).strip()
        if "*" not in raw_new_key:  # guard against re-saving masked value
            cfg["api_key_encrypted"] = _encrypt_api_key(raw_new_key)
            changed_fields.append("api_key_rotated")
    if "company_id" in payload and payload["company_id"] is not None:
        cfg["company_id"] = str(payload["company_id"]).strip()
        changed_fields.append("company_id")
    if "identify_user_id" in payload and payload["identify_user_id"] is not None:
        cfg["identify_user_id"] = str(payload["identify_user_id"]).strip()
        changed_fields.append("identify_user_id")
    if "language_code" in payload and payload["language_code"] is not None:
        cfg["language_code"] = "EN" if str(payload["language_code"]).strip().upper() == "EN" else "TH"
        changed_fields.append("language_code")
    if "page_size" in payload and payload["page_size"] is not None:
        cfg["page_size"] = max(10, min(200, int(payload["page_size"])))
        changed_fields.append("page_size")
    if "notify_telegram" in payload and payload["notify_telegram"] is not None:
        cfg["notify_telegram"] = bool(payload["notify_telegram"])
        changed_fields.append("notify_telegram")
    if "notify_web_push" in payload and payload["notify_web_push"] is not None:
        cfg["notify_web_push"] = bool(payload["notify_web_push"])
        changed_fields.append("notify_web_push")
    if "include_in_daily_digest" in payload and payload["include_in_daily_digest"] is not None:
        cfg["include_in_daily_digest"] = bool(payload["include_in_daily_digest"])
        changed_fields.append("include_in_daily_digest")
    if "alert_cooldown_hours" in payload and payload["alert_cooldown_hours"] is not None:
        cfg["alert_cooldown_hours"] = max(1, min(168, int(payload["alert_cooldown_hours"])))
        changed_fields.append("alert_cooldown_hours")
    if "new_hire_lookback_days" in payload and payload["new_hire_lookback_days"] is not None:
        cfg["new_hire_lookback_days"] = max(1, min(365, int(payload["new_hire_lookback_days"])))
        changed_fields.append("new_hire_lookback_days")

    cfg["sync_mode"] = "SHADOW_NOTIFY_ONLY"
    _save_raw_config(db, cfg)

    db.add(IamAuditLog(
        actor_username=actor_username,
        action_type="HUMANSOFT_CONFIG_UPDATED",
        target_username="HUMANSOFT_OPEN_API",
        affected_app_code="HR_WATCHTOWER",
        execution_mode="CONFIG",
        ip_address=client_ip,
        status="SUCCESS",
        reason=f"อัปเดตการตั้งค่า HumanSoft Open API ({', '.join(changed_fields) or 'no changes'})",
        details=json.dumps({
            "enabled": cfg["enabled"],
            "schedule_enabled": cfg["schedule_enabled"],
            "schedule_times": cfg["schedule_times"],
            "environment": cfg["environment"],
            "company_id": cfg["company_id"],
            "sync_mode": cfg["sync_mode"],
            "changed_fields": changed_fields,
        }, ensure_ascii=False),
    ))
    db.commit()
    return get_humansoft_config(db)


def mark_scheduled_slot_executed(db: Session, slot_key: str) -> None:
    cfg = _load_raw_config(db)
    slots = cfg.get("last_scheduled_slots")
    if not isinstance(slots, dict):
        slots = {}
    slots[slot_key] = datetime.now(timezone.utc).isoformat()
    # Keep only the latest 16 slot keys
    if len(slots) > 16:
        for old_k in sorted(slots.keys())[:-16]:
            slots.pop(old_k, None)
    cfg["last_scheduled_slots"] = slots
    _save_raw_config(db, cfg)
    db.commit()


def _build_connector_from_config(cfg: Dict[str, Any], override_api_key: Optional[str] = None) -> HumanSoftConnector:
    api_key = (override_api_key or cfg.get("_decrypted_api_key") or "").strip()
    if not api_key:
        raise ValueError("ยังไม่ได้ตั้งค่า HumanSoft API Key (Ocp-Apim-Subscription-Key)")
    return HumanSoftConnector(
        api_key=api_key,
        environment=cfg.get("environment") or "PROD",
        company_id=cfg.get("company_id") or "",
        identify_user_id=cfg.get("identify_user_id") or "",
        language_code=cfg.get("language_code") or "TH",
        page_size=int(cfg.get("page_size") or 100),
    )


async def test_humansoft_connection(
    db: Session,
    override_payload: Optional[Dict[str, Any]] = None,
    connector_override: Optional[HumanSoftConnector] = None,
) -> Dict[str, Any]:
    cfg = get_humansoft_config(db, include_decrypted_key=True)
    ov = override_payload or {}
    if ov.get("environment"):
        cfg["environment"] = str(ov["environment"]).strip().upper()
        resolve_humansoft_base_url(cfg["environment"])
    if ov.get("company_id") is not None:
        cfg["company_id"] = str(ov["company_id"]).strip()
    if ov.get("identify_user_id") is not None:
        cfg["identify_user_id"] = str(ov["identify_user_id"]).strip()
    override_key = None
    if ov.get("api_key") and "*" not in str(ov["api_key"]):
        override_key = str(ov["api_key"]).strip()

    connector = connector_override or _build_connector_from_config(cfg, override_api_key=override_key)
    keyword = (ov.get("keyword") or "").strip() or None
    return await connector.test_connection(keyword=keyword)


# ---------------------------------------------------------------------------
# Identity Lookup & Active State Helpers
# ---------------------------------------------------------------------------

def _get_active_spokes_map(db: Session, ident_ids: List[int]) -> Dict[int, List[str]]:
    if not ident_ids:
        return {}
    rows = (
        db.query(AppAccountMapping, ConnectedApplication)
        .join(ConnectedApplication, AppAccountMapping.application_id == ConnectedApplication.id)
        .filter(
            AppAccountMapping.identity_id.in_(ident_ids),
            AppAccountMapping.is_active_in_app == True,
            ConnectedApplication.is_active == True,
        )
        .all()
    )
    out: Dict[int, List[str]] = {}
    for m, app in rows:
        if (app.app_code or "").strip().lower() == "ad":
            continue
        out.setdefault(m.identity_id, []).append(app.app_name)
    return out


def _is_identity_currently_active(ident: MasterIdentity, active_spokes: List[str]) -> bool:
    if getattr(ident, "hr_status", "ACTIVE") == "RESIGNED":
        return False
    return bool(ident.is_active_in_ad or active_spokes)


def _match_snapshot_to_identity(
    company_id: str,
    hr_ext_id: str,
    emp_code_norm: str,
    existing_snapshot: Optional[HrEmployeeSnapshot],
    ident_by_id: Dict[int, MasterIdentity],
    ident_by_three_key: Dict[Tuple[str, str, str], List[MasterIdentity]],
    ident_by_emp_code: Dict[str, List[MasterIdentity]],
) -> Tuple[Optional[MasterIdentity], str]:
    """
    Strict 3-key matching (`company_id + hr_external_id + employee_code`).
    NEVER matches by name alone.
    """
    if existing_snapshot and existing_snapshot.link_status == "CONFIRMED" and existing_snapshot.matched_identity_id:
        existing_ident = ident_by_id.get(existing_snapshot.matched_identity_id)
        if existing_ident:
            return existing_ident, "CONFIRMED"

    if existing_snapshot and existing_snapshot.link_status == "IGNORED":
        return None, "IGNORED"

    # 1. Exact 3-key match on MasterIdentity
    if company_id and hr_ext_id and emp_code_norm:
        matches_3 = ident_by_three_key.get((company_id.upper(), hr_ext_id.upper(), emp_code_norm), [])
        if len(matches_3) == 1:
            return matches_3[0], "CONFIRMED"

    # 2. Candidate suggestion by normalized employee_code only (requires IT confirmation)
    if emp_code_norm:
        emp_candidates = ident_by_emp_code.get(emp_code_norm, [])
        non_conflicting = [
            ident for ident in emp_candidates
            if (not ident.hr_company_id or ident.hr_company_id.strip().upper() == company_id.upper())
            and (not ident.hr_external_id or ident.hr_external_id.strip().upper() == hr_ext_id.upper())
        ]
        if len(non_conflicting) == 1:
            return non_conflicting[0], "NEEDS_REVIEW"

    return None, "UNLINKED"


# ---------------------------------------------------------------------------
# Notifications (Deduped Telegram + Admin Web Push)
# ---------------------------------------------------------------------------

async def _dispatch_humansoft_alerts(
    db: Session,
    cfg: Dict[str, Any],
    run_code: str,
    pending_items: List[HrEmployeeSnapshot],
    new_hire_items: List[HrEmployeeSnapshot],
    rehire_items: List[HrEmployeeSnapshot],
    sync_error: Optional[str] = None,
) -> Dict[str, Any]:
    results: Dict[str, Any] = {"telegram_sent": False, "web_push_sent": False}
    cooldown = timedelta(hours=int(cfg.get("alert_cooldown_hours") or 24))
    now_utc = datetime.now(timezone.utc)

    def _is_alertable(snap: HrEmployeeSnapshot) -> bool:
        if not snap.last_alerted_at:
            return True
        la = snap.last_alerted_at if snap.last_alerted_at.tzinfo else snap.last_alerted_at.replace(tzinfo=timezone.utc)
        return (now_utc - la) >= cooldown

    alert_pending = [s for s in pending_items if _is_alertable(s)]
    alert_new = [s for s in new_hire_items if _is_alertable(s)]
    alert_rehire = [s for s in rehire_items if _is_alertable(s)]

    if not sync_error and not alert_pending and not alert_new and not alert_rehire:
        return results

    lines: List[str] = []
    if sync_error:
        lines.append("⚠️ <b>HumanSoft Open API Shadow Sync ล้มเหลว</b>")
        lines.append(f"• รอบ: <code>{html.escape(run_code)}</code>")
        lines.append(f"• สาเหตุ: {html.escape(sync_error[:280])}")
        lines.append("• สถานะความปลอดภัย: <b>ยกเลิกรอบนี้แล้ว — ไม่มีการปิดบัญชีใดๆ</b>")
        push_title = "HumanSoft HR Sync ล้มเหลว"
        push_body = f"ยกเลิกรอบ {run_code} โดยไม่มีการเปลี่ยนแปลงบัญชี: {sync_error[:120]}"
        push_severity = "warning"
    else:
        lines.append("👥 <b>HumanSoft HR Shadow Sync (โหมดแจ้งเตือนอย่างเดียว)</b>")
        lines.append(f"• รอบ: <code>{html.escape(run_code)}</code>")
        if alert_pending:
            lines.append(f"• ⚠️ พบผู้ลาออกที่บัญชี IT ยัง Active: <b>{len(alert_pending)} ราย</b>")
            for s in alert_pending[:5]:
                sd = s.signout_dt.isoformat() if s.signout_dt else "ยังไม่ระบุ"
                lines.append(f"   - {html.escape(s.employee_code)} {html.escape(s.full_name_th or '')} (ออก: {sd})")
        if alert_rehire:
            lines.append(f"• 🔁 ข้อมูลซ้อน Active+Resigned (Re-hire): <b>{len(alert_rehire)} ราย</b>")
        if alert_new:
            lines.append(f"• 🆕 พนักงานใหม่ (ยังไม่สร้างสิทธิ์อัตโนมัติ): <b>{len(alert_new)} ราย</b>")
        lines.append("• กรุณาตรวจสอบและยืนยันที่ <code>/offboarding?tab=hr</code>")
        push_title = f"HumanSoft: รอตรวจปิดสิทธิ์ {len(alert_pending)} ราย"
        push_body = f"พบผู้ลาออกค้าง {len(alert_pending)} • พนักงานใหม่ {len(alert_new)} • Re-hire {len(alert_rehire)}"
        push_severity = "critical" if alert_pending else "info"

    message_html = "\n".join(lines)

    if cfg.get("notify_telegram", True):
        try:
            from app.services.telegram_service import (
                _get_active_admin_telegram_ids,
                _split_chat_ids,
                get_health_monitor_config,
                send_telegram_message,
            )
            tg_cfg = get_health_monitor_config(db)
            bot_token = (tg_cfg.get("bot_token") or "").strip()
            if bot_token:
                targets: List[str] = []
                for cid in _split_chat_ids(tg_cfg.get("chat_id") or ""):
                    if cid not in targets:
                        targets.append(cid)
                if tg_cfg.get("notify_admins_enabled", True):
                    for adm_cid in _get_active_admin_telegram_ids(db):
                        if adm_cid not in targets:
                            targets.append(adm_cid)
                any_ok = False
                for tid in targets:
                    ok, _msg = await send_telegram_message(bot_token, tid, message_html, parse_mode="HTML")
                    if ok:
                        any_ok = True
                results["telegram_sent"] = any_ok
        except Exception as exc:
            logger.debug("HumanSoft Telegram alert skipped: %s", exc)

    if cfg.get("notify_web_push", True):
        try:
            from app.services.web_push_service import dispatch_admin_web_push
            wp_res = await dispatch_admin_web_push(
                db=db,
                title=push_title,
                body=push_body,
                url="/offboarding?tab=hr",
                severity=push_severity,
                category="hr_humansoft",
            )
            results["web_push_sent"] = bool(wp_res and (wp_res.get("sent", 0) > 0 or wp_res.get("inbox_created", 0) > 0))
        except Exception as exc:
            logger.debug("HumanSoft Web Push alert skipped: %s", exc)

    if not sync_error:
        for snap in (alert_pending + alert_new + alert_rehire):
            snap.last_alerted_at = now_utc
        db.commit()

    return results


# ---------------------------------------------------------------------------
# Core Shadow Read-Only Sync Orchestrator
# ---------------------------------------------------------------------------

async def run_humansoft_sync(
    db: Session,
    triggered_by: str = "MANUAL",
    client_ip: str = "127.0.0.1 (SYSTEM)",
    connector_override: Optional[HumanSoftConnector] = None,
) -> Dict[str, Any]:
    """
    Execute a fail-closed, Shadow Read-Only synchronization against HumanSoft Open API.
    NEVER modifies `MasterIdentity.is_active_in_ad`, `username`, `email`, or any Spoke account.
    """
    started_at = datetime.now(timezone.utc)
    cfg = get_humansoft_config(db, include_decrypted_key=True)
    run_code = f"HS-{get_bangkok_now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4].upper()}"
    is_baseline = not bool(cfg.get("baseline_completed", False))
    env_key = cfg.get("environment") or "PROD"

    run_record = HrApiSyncRun(
        run_code=run_code,
        provider=PROVIDER_HUMANSOFT,
        environment=env_key,
        triggered_by=triggered_by,
        status="FAILED",
        is_baseline=is_baseline,
        started_at=started_at,
    )

    try:
        connector = connector_override or _build_connector_from_config(cfg)
    except Exception as exc:
        err_msg = str(exc)
        run_record.status = "FAILED"
        run_record.error_message = err_msg
        run_record.finished_at = datetime.now(timezone.utc)
        db.add(run_record)
        _update_config_run_status(db, run_record.status, f"เริ่มซิงก์ไม่สำเร็จ: {err_msg}")
        db.add(IamAuditLog(
            actor_username=triggered_by,
            action_type="HUMANSOFT_SYNC_FAILED",
            target_username="HUMANSOFT_OPEN_API",
            affected_app_code="HR_WATCHTOWER",
            execution_mode="SHADOW_API",
            ip_address=client_ip,
            status="FAILED",
            reason=err_msg,
        ))
        db.commit()
        return _sync_run_to_out(run_record)

    # 1. Fetch ACTIVE (N) and RESIGNED (Y) completely — fail-closed before touching any snapshot
    try:
        active_res = await connector.fetch_all_employees("N")
        resigned_res = await connector.fetch_all_employees("Y")
    except HumanSoftRateLimitError as exc:
        return await _record_failed_run(
            db, cfg, run_record, "RATE_LIMITED", str(exc), exc.rate_limits, triggered_by, client_ip
        )
    except HumanSoftIncompleteDataError as exc:
        return await _record_failed_run(
            db, cfg, run_record, "ABORTED_INCOMPLETE", str(exc), exc.rate_limits, triggered_by, client_ip
        )
    except (HumanSoftApiError, Exception) as exc:
        rate_limits = getattr(exc, "rate_limits", {}) if isinstance(exc, HumanSoftApiError) else {}
        return await _record_failed_run(
            db, cfg, run_record, "FAILED", str(exc), rate_limits, triggered_by, client_ip
        )

    active_records: List[Dict[str, Any]] = active_res.get("records") or []
    resigned_records: List[Dict[str, Any]] = resigned_res.get("records") or []
    latest_rate_limits: Dict[str, str] = resigned_res.get("rate_limits") or active_res.get("rate_limits") or {}

    # 2. Index existing MasterIdentities & Snapshots
    all_identities = db.query(MasterIdentity).all()
    ident_by_id: Dict[int, MasterIdentity] = {i.id: i for i in all_identities}
    ident_by_three_key: Dict[Tuple[str, str, str], List[MasterIdentity]] = {}
    ident_by_emp_code: Dict[str, List[MasterIdentity]] = {}
    for ident in all_identities:
        emp_n = _normalize_emp_id(ident.employee_id)
        if emp_n:
            ident_by_emp_code.setdefault(emp_n, []).append(ident)
            c_id = (ident.hr_company_id or "").strip().upper()
            ext_id = (ident.hr_external_id or "").strip().upper()
            if c_id and ext_id:
                ident_by_three_key.setdefault((c_id, ext_id, emp_n), []).append(ident)

    active_spokes_map = _get_active_spokes_map(db, list(ident_by_id.keys()))

    existing_snaps = db.query(HrEmployeeSnapshot).filter_by(provider=PROVIDER_HUMANSOFT).all()
    snap_by_key: Dict[Tuple[str, str, str], HrEmployeeSnapshot] = {
        ((s.company_id or "").upper(), (s.hr_external_id or "").upper(), _normalize_emp_id(s.employee_code)): s
        for s in existing_snaps
    }

    # Build lookup sets to detect Re-hire conflict (same company_id + employee_code in BOTH N and Y)
    active_comp_code = set()
    for r in active_records:
        cid = (r.get("company_id") or cfg.get("company_id") or "UNKNOWN").strip().upper()
        ecode = _normalize_emp_id(r.get("employee_code"))
        if ecode:
            active_comp_code.add((cid, ecode))

    resigned_comp_code = set()
    for r in resigned_records:
        cid = (r.get("company_id") or cfg.get("company_id") or "UNKNOWN").strip().upper()
        ecode = _normalize_emp_id(r.get("employee_code"))
        if ecode:
            resigned_comp_code.add((cid, ecode))

    conflict_pairs = active_comp_code.intersection(resigned_comp_code)

    now_utc = datetime.now(timezone.utc)
    today_bkk = get_bangkok_now().date()
    lookback_cutoff = today_bkk - timedelta(days=int(cfg.get("new_hire_lookback_days") or 30))

    info_calls_count = 0
    pending_disable_snaps: List[HrEmployeeSnapshot] = []
    new_hire_snaps: List[HrEmployeeSnapshot] = []
    rehire_conflict_snaps: List[HrEmployeeSnapshot] = []
    exception_exempt_count = 0
    needs_review_count = 0

    # Combine deduplicated rows per (company_id, hr_external_id, employee_code); Y overwrites only if not conflict
    combined: List[Tuple[str, Dict[str, Any]]] = []
    seen_keys = set()
    for flag, rec_list in (("N", active_records), ("Y", resigned_records)):
        for rec in rec_list:
            emp_code_raw = str(rec.get("employee_code") or "").strip()
            emp_code_norm = _normalize_emp_id(emp_code_raw)
            hr_ext_id = str(rec.get("employee_id") or emp_code_raw).strip()
            comp_id = str(rec.get("company_id") or cfg.get("company_id") or "UNKNOWN").strip()
            if not emp_code_norm:
                continue
            key = (comp_id.upper(), hr_ext_id.upper(), emp_code_norm)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            combined.append((flag, {**rec, "_comp_id": comp_id, "_ext_id": hr_ext_id, "_code_raw": emp_code_raw, "_code_norm": emp_code_norm}))

    for flag, rec in combined:
        comp_id = rec["_comp_id"]
        hr_ext_id = rec["_ext_id"]
        emp_code_raw = rec["_code_raw"]
        emp_code_norm = rec["_code_norm"]
        key = (comp_id.upper(), hr_ext_id.upper(), emp_code_norm)
        is_conflict = (comp_id.upper(), emp_code_norm) in conflict_pairs

        snap = snap_by_key.get(key)
        is_new_snapshot = snap is None
        if not snap:
            snap = HrEmployeeSnapshot(
                provider=PROVIDER_HUMANSOFT,
                company_id=comp_id,
                hr_external_id=hr_ext_id,
                employee_code=emp_code_raw,
                first_seen_at=now_utc,
            )
            db.add(snap)
            snap_by_key[key] = snap

        snap.first_name_th = rec.get("first_name_th")
        snap.last_name_th = rec.get("last_name_th")
        snap.full_name_th = rec.get("full_name_th")
        snap.sys_del_flag = flag
        if rec.get("begin_dt"):
            parsed_begin = parse_flexible_date(rec.get("begin_dt"))
            if parsed_begin:
                snap.begin_dt = parsed_begin
        if rec.get("effective_dt"):
            parsed_eff = parse_flexible_date(rec.get("effective_dt"))
            if parsed_eff:
                snap.effective_dt = parsed_eff
        if rec.get("signout_dt"):
            parsed_out = parse_flexible_date(rec.get("signout_dt"))
            if parsed_out:
                snap.signout_dt = parsed_out
        snap.last_synced_at = now_utc
        snap.raw_payload_json = json.dumps({
            "employee_id": hr_ext_id,
            "employee_code": emp_code_raw,
            "company_id": comp_id,
            "full_name_th": rec.get("full_name_th"),
            "begin_dt": str(rec.get("begin_dt") or ""),
            "sys_del_flag": flag,
        }, ensure_ascii=False)

        matched_ident, link_status = _match_snapshot_to_identity(
            company_id=comp_id,
            hr_ext_id=hr_ext_id,
            emp_code_norm=emp_code_norm,
            existing_snapshot=None if is_new_snapshot else snap,
            ident_by_id=ident_by_id,
            ident_by_three_key=ident_by_three_key,
            ident_by_emp_code=ident_by_emp_code,
        )
        snap.matched_identity_id = matched_ident.id if matched_ident else None
        snap.link_status = link_status
        if link_status == "NEEDS_REVIEW":
            needs_review_count += 1

        # Evaluate anomaly status (NEVER mutates AD or Spoke accounts)
        if snap.link_status == "IGNORED":
            snap.anomaly_status = "DISMISSED"
            snap.anomaly_reason = "IT ปฏิเสธการติดตามรายการนี้"
            continue

        if is_conflict:
            snap.anomaly_status = "REHIRE_CONFLICT"
            snap.anomaly_reason = "พบรหัสพนักงานเดียวกันทั้งฝั่ง Active (N) และ Resigned (Y) — อาจกลับเข้าทำงานใหม่"
            rehire_conflict_snaps.append(snap)
            continue

        if flag == "Y":
            if matched_ident and _is_protected_identity(matched_ident):
                snap.anomaly_status = "EXCEPTION_EXEMPT"
                snap.anomaly_reason = f"บัญชี '{matched_ident.username}' ได้รับการยกเว้นตามนโยบาย ({matched_ident.exception_type or 'SYSTEM'})"
                exception_exempt_count += 1
                continue

            if matched_ident:
                active_spokes = active_spokes_map.get(matched_ident.id, [])
                still_active = _is_identity_currently_active(matched_ident, active_spokes)
                if still_active:
                    if snap.anomaly_status == "DISMISSED":
                        continue
                    # Fetch get-employee-info ONLY when needed (missing signout_dt or cache > 24h)
                    need_info = snap.signout_dt is None or snap.info_fetched_at is None
                    if not need_info and snap.info_fetched_at:
                        fetched_aware = (
                            snap.info_fetched_at
                            if snap.info_fetched_at.tzinfo
                            else snap.info_fetched_at.replace(tzinfo=timezone.utc)
                        )
                        if (now_utc - fetched_aware) > timedelta(hours=INFO_CACHE_HOURS):
                            need_info = True
                    if need_info:
                        try:
                            info = await connector.get_employee_info(emp_code_raw)
                            info_calls_count += 1
                            latest_rate_limits = info.get("rate_limits") or latest_rate_limits
                            if info.get("signout_dt"):
                                snap.signout_dt = parse_flexible_date(info.get("signout_dt"))
                            if info.get("begin_dt"):
                                snap.begin_dt = parse_flexible_date(info.get("begin_dt")) or snap.begin_dt
                            if info.get("effective_dt"):
                                snap.effective_dt = parse_flexible_date(info.get("effective_dt")) or snap.effective_dt
                            snap.info_fetched_at = now_utc
                        except HumanSoftRateLimitError as rl_exc:
                            logger.warning("HumanSoft rate-limited during get-employee-info for %s: %s", emp_code_raw, rl_exc)
                        except HumanSoftApiError as info_exc:
                            logger.warning("HumanSoft get-employee-info failed for %s: %s", emp_code_raw, info_exc)

                    snap.anomaly_status = "PENDING_DISABLE"
                    sd_text = snap.signout_dt.isoformat() if snap.signout_dt else "ยังไม่ยืนยันวันที่"
                    link_note = " (รอยืนยันผูก 3-key)" if link_status == "NEEDS_REVIEW" else ""
                    snap.anomaly_reason = f"HumanSoft ลาออก ({sd_text}) แต่บัญชี '{matched_ident.username}' ยัง Active{link_note}"
                    pending_disable_snaps.append(snap)
                else:
                    if snap.anomaly_status == "PENDING_DISABLE":
                        snap.anomaly_status = "RESOLVED"
                        snap.anomaly_reason = "บัญชี IT ถูกระงับแล้ว"
                    else:
                        snap.anomaly_status = "NONE"
                        snap.anomaly_reason = None
            else:
                if snap.anomaly_status not in ("DISMISSED", "RESOLVED"):
                    snap.anomaly_status = "NONE"
                    snap.anomaly_reason = "ยังไม่ได้ผูกกับบัญชี IT"
        else:
            # sys_del_flag == 'N' (Active)
            if matched_ident:
                if snap.anomaly_status in ("NEW_HIRE", "PENDING_DISABLE", "REHIRE_CONFLICT"):
                    snap.anomaly_status = "RESOLVED"
                    snap.anomaly_reason = "ผูกกับบัญชี IT เรียบร้อยแล้ว"
                else:
                    snap.anomaly_status = "NONE"
                    snap.anomaly_reason = None
            else:
                if snap.anomaly_status == "DISMISSED":
                    continue
                is_recent_hire = bool(snap.begin_dt and snap.begin_dt >= lookback_cutoff)
                if (not is_baseline and is_new_snapshot) or (is_baseline and is_recent_hire) or snap.anomaly_status == "NEW_HIRE":
                    snap.anomaly_status = "NEW_HIRE"
                    b_text = snap.begin_dt.isoformat() if snap.begin_dt else "ไม่ระบุวันเริ่มงาน"
                    snap.anomaly_reason = f"พนักงานใหม่จาก HumanSoft ({b_text}) — แจ้งเตือนเท่านั้น ไม่สร้างสิทธิ์อัตโนมัติ"
                    new_hire_snaps.append(snap)
                else:
                    snap.anomaly_status = "NONE"
                    snap.anomaly_reason = None

    db.flush()

    summary_text = (
        f"Active {len(active_records)} • Resigned {len(resigned_records)} • "
        f"รอตรวจปิดสิทธิ์ {len(pending_disable_snaps)} • พนักงานใหม่ {len(new_hire_snaps)} • "
        f"Re-hire {len(rehire_conflict_snaps)} • Info Calls {info_calls_count}"
    )

    run_record.status = "SUCCESS"
    run_record.active_fetched = len(active_records)
    run_record.resigned_fetched = len(resigned_records)
    run_record.info_calls_count = info_calls_count
    run_record.pending_disable_count = len(pending_disable_snaps)
    run_record.new_hire_count = len(new_hire_snaps)
    run_record.rehire_conflict_count = len(rehire_conflict_snaps)
    run_record.exception_exempt_count = exception_exempt_count
    run_record.needs_review_count = needs_review_count
    run_record.rate_limit_json = json.dumps(latest_rate_limits, ensure_ascii=False) if latest_rate_limits else None
    run_record.summary_json = json.dumps({
        "summary": summary_text,
        "sync_mode": "SHADOW_NOTIFY_ONLY",
        "is_baseline": is_baseline,
    }, ensure_ascii=False)
    run_record.finished_at = datetime.now(timezone.utc)
    db.add(run_record)

    raw_cfg = _load_raw_config(db)
    raw_cfg["baseline_completed"] = True
    raw_cfg["last_run_at"] = run_record.finished_at.isoformat()
    raw_cfg["last_run_status"] = "SUCCESS"
    raw_cfg["last_run_summary"] = summary_text
    _save_raw_config(db, raw_cfg)

    db.add(IamAuditLog(
        actor_username=triggered_by,
        action_type="HUMANSOFT_SYNC_COMPLETED",
        target_username="HUMANSOFT_OPEN_API",
        affected_app_code="HR_WATCHTOWER",
        execution_mode="SHADOW_API",
        ip_address=client_ip,
        status="SUCCESS",
        reason=summary_text,
        details=json.dumps({
            "run_code": run_code,
            "environment": env_key,
            "active_fetched": len(active_records),
            "resigned_fetched": len(resigned_records),
            "info_calls_count": info_calls_count,
            "pending_disable_count": len(pending_disable_snaps),
            "new_hire_count": len(new_hire_snaps),
            "rehire_conflict_count": len(rehire_conflict_snaps),
            "is_baseline": is_baseline,
        }, ensure_ascii=False),
    ))
    db.commit()

    await _dispatch_humansoft_alerts(
        db=db,
        cfg=raw_cfg,
        run_code=run_code,
        pending_items=pending_disable_snaps,
        new_hire_items=new_hire_snaps,
        rehire_items=rehire_conflict_snaps,
    )

    return _sync_run_to_out(run_record)


async def _record_failed_run(
    db: Session,
    cfg: Dict[str, Any],
    run_record: HrApiSyncRun,
    status_code: str,
    err_msg: str,
    rate_limits: Dict[str, str],
    triggered_by: str,
    client_ip: str,
) -> Dict[str, Any]:
    run_record.status = status_code
    run_record.error_message = err_msg[:1000]
    run_record.rate_limit_json = json.dumps(rate_limits, ensure_ascii=False) if rate_limits else None
    run_record.finished_at = datetime.now(timezone.utc)
    db.add(run_record)

    summary = f"ยกเลิกรอบ ({status_code}): {err_msg[:180]} — ไม่มีการปิดบัญชีใดๆ"
    _update_config_run_status(db, status_code, summary)

    db.add(IamAuditLog(
        actor_username=triggered_by,
        action_type="HUMANSOFT_SYNC_FAILED",
        target_username="HUMANSOFT_OPEN_API",
        affected_app_code="HR_WATCHTOWER",
        execution_mode="SHADOW_API",
        ip_address=client_ip,
        status="FAILED",
        reason=summary,
        details=json.dumps({
            "run_code": run_record.run_code,
            "error_status": status_code,
            "rate_limits": rate_limits,
        }, ensure_ascii=False),
    ))
    db.commit()

    await _dispatch_humansoft_alerts(
        db=db,
        cfg=cfg,
        run_code=run_record.run_code,
        pending_items=[],
        new_hire_items=[],
        rehire_items=[],
        sync_error=err_msg,
    )
    return _sync_run_to_out(run_record)


def _update_config_run_status(db: Session, status_str: str, summary: str) -> None:
    raw_cfg = _load_raw_config(db)
    raw_cfg["last_run_at"] = datetime.now(timezone.utc).isoformat()
    raw_cfg["last_run_status"] = status_str
    raw_cfg["last_run_summary"] = summary[:300]
    _save_raw_config(db, raw_cfg)


# ---------------------------------------------------------------------------
# IT Governance Actions (Explicit Confirmation Only)
# ---------------------------------------------------------------------------

def confirm_humansoft_snapshot_link(
    db: Session,
    snapshot_id: int,
    identity_id: int,
    actor_username: str,
    client_ip: str = "127.0.0.1 (SYSTEM)",
) -> Dict[str, Any]:
    snap = db.query(HrEmployeeSnapshot).filter_by(id=snapshot_id).first()
    if not snap:
        raise ValueError(f"ไม่พบรายการ Snapshot ID {snapshot_id}")
    ident = db.query(MasterIdentity).filter_by(id=identity_id).first()
    if not ident:
        raise ValueError(f"ไม่พบตัวตนพนักงาน ID {identity_id}")

    now_utc = datetime.now(timezone.utc)
    snap.matched_identity_id = ident.id
    snap.link_status = "CONFIRMED"
    snap.link_confirmed_by = actor_username
    snap.link_confirmed_at = now_utc

    # Persist HR linkage keys ONLY (never modify is_active_in_ad / username / email / department)
    ident.hr_company_id = snap.company_id
    ident.hr_external_id = snap.hr_external_id
    if not ident.employee_id:
        ident.employee_id = _normalize_emp_id(snap.employee_code)
    if snap.begin_dt and not ident.hr_hire_date:
        ident.hr_hire_date = snap.begin_dt
    if snap.full_name_th and not ident.full_name_th:
        ident.full_name_th = normalize_thai_name(snap.full_name_th) or snap.full_name_th

    # Recalculate snapshot anomaly status safely (NO auto-disable)
    active_spokes = _get_active_spokes_map(db, [ident.id]).get(ident.id, [])
    if snap.sys_del_flag == "Y":
        if _is_protected_identity(ident):
            snap.anomaly_status = "EXCEPTION_EXEMPT"
            snap.anomaly_reason = f"บัญชี '{ident.username}' ได้รับการยกเว้นตามนโยบาย"
        elif _is_identity_currently_active(ident, active_spokes):
            if snap.anomaly_status != "REHIRE_CONFLICT":
                snap.anomaly_status = "PENDING_DISABLE"
                sd_text = snap.signout_dt.isoformat() if snap.signout_dt else "ยังไม่ยืนยันวันที่"
                snap.anomaly_reason = f"ยืนยันผูกบัญชีแล้ว — HumanSoft ลาออก ({sd_text}) รอ IT กดระงับสิทธิ์"
        else:
            snap.anomaly_status = "RESOLVED"
            snap.anomaly_reason = "บัญชี IT ถูกระงับแล้ว"
    else:
        snap.anomaly_status = "RESOLVED"
        snap.anomaly_reason = f"ผูกกับบัญชี '{ident.username}' เรียบร้อยแล้ว"

    db.add(IamAuditLog(
        actor_username=actor_username,
        action_type="HUMANSOFT_SNAPSHOT_LINKED",
        target_username=ident.username,
        affected_app_code="HR_WATCHTOWER",
        execution_mode="MANUAL_ACTION",
        ip_address=client_ip,
        status="SUCCESS",
        reason=f"ยืนยันผูก 3-key HumanSoft ({snap.company_id}/{snap.hr_external_id}/{snap.employee_code}) กับ '{ident.username}'",
    ))
    db.commit()
    db.refresh(snap)
    return _snapshot_to_out(snap, ident, active_spokes)


async def enforce_humansoft_pending_disable(
    db: Session,
    snapshot_id: int,
    actor_username: str,
    client_ip: str = "127.0.0.1 (SYSTEM)",
) -> Dict[str, Any]:
    snap = db.query(HrEmployeeSnapshot).filter_by(id=snapshot_id).first()
    if not snap:
        raise ValueError(f"ไม่พบรายการ Snapshot ID {snapshot_id}")
    if snap.sys_del_flag != "Y":
        raise ValueError("ไม่สามารถระงับสิทธิ์จากรายการพนักงานที่ยัง Active (sys_del_flag=N) ได้")
    if snap.anomaly_status == "REHIRE_CONFLICT":
        raise ValueError("รายการนี้มีข้อมูลซ้อน Active+Resigned (Re-hire) กรุณาตรวจสอบกับ HR ก่อนดำเนินการ")
    if not snap.matched_identity_id:
        raise ValueError("กรุณายืนยันผูกบัญชี IT ก่อนกดระงับสิทธิ์")

    ident = db.query(MasterIdentity).filter_by(id=snap.matched_identity_id).first()
    if not ident:
        raise ValueError("ไม่พบตัวตนพนักงานที่ผูกไว้")
    if _is_protected_identity(ident):
        raise ValueError(f"บัญชี '{ident.username}' เป็นบัญชีที่ได้รับการยกเว้นตามนโยบาย ไม่สามารถระงับอัตโนมัติได้")

    res = await enforce_hr_resignation_for_identity(
        db=db,
        identity=ident,
        resignation_date=snap.signout_dt,
        actor_username=actor_username,
        client_ip=client_ip,
        source_type="HUMANSOFT_API",
        employee_id_from_hr=snap.employee_code,
        full_name_th_from_hr=snap.full_name_th,
        force_immediate=True,
    )
    if res.get("status") == "AUTO_BLOCKED":
        snap.anomaly_status = "RESOLVED"
        snap.anomaly_reason = f"IT ยืนยันระงับสิทธิ์แล้วโดย {actor_username}"
        db.commit()
        await send_hr_offboarding_notifications(
            db=db,
            batch_code="HUMANSOFT-API-CONFIRM",
            enforced_items=[{
                "username": ident.username,
                "full_name_th": ident.full_name_th or ident.full_name,
                "spokes_disabled": res.get("spokes_disabled", 0),
                "spokes_queued": res.get("spokes_queued", 0),
                "ad_still_active": bool(res.get("ad_still_active")),
            }],
            scheduled_items=[],
        )
    return res


def dismiss_humansoft_snapshot(
    db: Session,
    snapshot_id: int,
    actor_username: str,
    client_ip: str = "127.0.0.1 (SYSTEM)",
    reason: str = "",
) -> Dict[str, Any]:
    snap = db.query(HrEmployeeSnapshot).filter_by(id=snapshot_id).first()
    if not snap:
        raise ValueError(f"ไม่พบรายการ Snapshot ID {snapshot_id}")

    snap.anomaly_status = "DISMISSED"
    snap.anomaly_reason = (reason or "รับทราบ / ข้ามรายการโดย IT")[:255]
    ident = db.query(MasterIdentity).filter_by(id=snap.matched_identity_id).first() if snap.matched_identity_id else None

    db.add(IamAuditLog(
        actor_username=actor_username,
        action_type="HR_RECORD_DISMISSED",
        target_username=ident.username if ident else snap.employee_code,
        affected_app_code="HR_WATCHTOWER",
        execution_mode="MANUAL_ACTION",
        ip_address=client_ip,
        status="SUCCESS",
        reason=f"ข้ามรายการ HumanSoft {snap.employee_code}: {snap.anomaly_reason}",
    ))
    db.commit()
    db.refresh(snap)
    active_spokes = _get_active_spokes_map(db, [ident.id]).get(ident.id, []) if ident else []
    return _snapshot_to_out(snap, ident, active_spokes)


async def refresh_humansoft_snapshot_info(
    db: Session,
    snapshot_id: int,
    actor_username: str,
    connector_override: Optional[HumanSoftConnector] = None,
) -> Dict[str, Any]:
    snap = db.query(HrEmployeeSnapshot).filter_by(id=snapshot_id).first()
    if not snap:
        raise ValueError(f"ไม่พบรายการ Snapshot ID {snapshot_id}")

    cfg = get_humansoft_config(db, include_decrypted_key=True)
    connector = connector_override or _build_connector_from_config(cfg)
    info = await connector.get_employee_info(snap.employee_code)
    if info.get("signout_dt"):
        snap.signout_dt = parse_flexible_date(info.get("signout_dt"))
    if info.get("begin_dt"):
        snap.begin_dt = parse_flexible_date(info.get("begin_dt")) or snap.begin_dt
    if info.get("effective_dt"):
        snap.effective_dt = parse_flexible_date(info.get("effective_dt")) or snap.effective_dt
    snap.info_fetched_at = datetime.now(timezone.utc)
    if snap.anomaly_status == "PENDING_DISABLE" and snap.signout_dt:
        ident_label = snap.employee_code
        if snap.matched_identity_id:
            ident_obj = db.query(MasterIdentity).filter_by(id=snap.matched_identity_id).first()
            if ident_obj:
                ident_label = ident_obj.username
        snap.anomaly_reason = f"HumanSoft ลาออก ({snap.signout_dt.isoformat()}) แต่บัญชี '{ident_label}' ยัง Active"
    db.commit()
    db.refresh(snap)

    ident = db.query(MasterIdentity).filter_by(id=snap.matched_identity_id).first() if snap.matched_identity_id else None
    active_spokes = _get_active_spokes_map(db, [ident.id]).get(ident.id, []) if ident else []
    return _snapshot_to_out(snap, ident, active_spokes)


# ---------------------------------------------------------------------------
# Read / Overview / Digest Helpers
# ---------------------------------------------------------------------------

def _sync_run_to_out(run: HrApiSyncRun) -> Dict[str, Any]:
    rate_limits = None
    if run.rate_limit_json:
        try:
            rate_limits = json.loads(run.rate_limit_json)
        except Exception:
            rate_limits = None
    summary_text = None
    if run.summary_json:
        try:
            parsed = json.loads(run.summary_json)
            summary_text = parsed.get("summary")
        except Exception:
            summary_text = None
    return {
        "id": run.id,
        "run_code": run.run_code,
        "provider": run.provider,
        "environment": run.environment,
        "triggered_by": run.triggered_by,
        "status": run.status,
        "active_fetched": run.active_fetched,
        "resigned_fetched": run.resigned_fetched,
        "info_calls_count": run.info_calls_count,
        "pending_disable_count": run.pending_disable_count,
        "new_hire_count": run.new_hire_count,
        "rehire_conflict_count": run.rehire_conflict_count,
        "exception_exempt_count": run.exception_exempt_count,
        "needs_review_count": run.needs_review_count,
        "is_baseline": bool(run.is_baseline),
        "error_message": run.error_message,
        "rate_limits": rate_limits,
        "summary": summary_text,
        "started_at": run.started_at,
        "finished_at": run.finished_at,
    }


def _snapshot_to_out(
    snap: HrEmployeeSnapshot,
    ident: Optional[MasterIdentity],
    active_spokes: List[str],
) -> Dict[str, Any]:
    return {
        "id": snap.id,
        "provider": snap.provider,
        "company_id": snap.company_id,
        "hr_external_id": snap.hr_external_id,
        "employee_code": snap.employee_code,
        "first_name_th": snap.first_name_th,
        "last_name_th": snap.last_name_th,
        "full_name_th": snap.full_name_th,
        "sys_del_flag": snap.sys_del_flag,
        "begin_dt": snap.begin_dt,
        "effective_dt": snap.effective_dt,
        "signout_dt": snap.signout_dt,
        "info_fetched_at": snap.info_fetched_at,
        "matched_identity_id": snap.matched_identity_id,
        "matched_username": ident.username if ident else None,
        "matched_full_name": ident.full_name if ident else None,
        "matched_department": ident.department if ident else None,
        "matched_is_active_in_ad": bool(ident.is_active_in_ad) if ident else None,
        "matched_hr_status": getattr(ident, "hr_status", None) if ident else None,
        "active_spokes": active_spokes,
        "link_status": snap.link_status,
        "link_confirmed_by": snap.link_confirmed_by,
        "link_confirmed_at": snap.link_confirmed_at,
        "anomaly_status": snap.anomaly_status,
        "anomaly_reason": snap.anomaly_reason,
        "last_synced_at": snap.last_synced_at,
    }


def list_humansoft_snapshots(
    db: Session,
    anomaly_status: Optional[str] = None,
    sys_del_flag: Optional[str] = None,
    link_status: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = 100,
) -> List[Dict[str, Any]]:
    query = db.query(HrEmployeeSnapshot).filter(HrEmployeeSnapshot.provider == PROVIDER_HUMANSOFT)
    if anomaly_status:
        statuses = [s.strip().upper() for s in anomaly_status.split(",") if s.strip()]
        if statuses:
            query = query.filter(HrEmployeeSnapshot.anomaly_status.in_(statuses))
    if sys_del_flag:
        query = query.filter(HrEmployeeSnapshot.sys_del_flag == sys_del_flag.strip().upper())
    if link_status:
        query = query.filter(HrEmployeeSnapshot.link_status == link_status.strip().upper())
    if search and search.strip():
        like = f"%{search.strip()}%"
        query = query.filter(or_(
            HrEmployeeSnapshot.employee_code.ilike(like),
            HrEmployeeSnapshot.hr_external_id.ilike(like),
            HrEmployeeSnapshot.full_name_th.ilike(like),
            HrEmployeeSnapshot.company_id.ilike(like),
        ))

    snaps = (
        query.order_by(
            HrEmployeeSnapshot.signout_dt.desc().nullslast(),
            HrEmployeeSnapshot.last_synced_at.desc(),
        )
        .limit(max(1, min(300, int(limit or 100))))
        .all()
    )
    ident_ids = list({s.matched_identity_id for s in snaps if s.matched_identity_id})
    ident_map: Dict[int, MasterIdentity] = {}
    if ident_ids:
        for i in db.query(MasterIdentity).filter(MasterIdentity.id.in_(ident_ids)).all():
            ident_map[i.id] = i
    active_spokes_map = _get_active_spokes_map(db, ident_ids)
    return [
        _snapshot_to_out(s, ident_map.get(s.matched_identity_id), active_spokes_map.get(s.matched_identity_id, []))
        for s in snaps
    ]


def get_humansoft_overview(db: Session) -> Dict[str, Any]:
    cfg = get_humansoft_config(db, include_decrypted_key=False)
    base_q = db.query(HrEmployeeSnapshot).filter(HrEmployeeSnapshot.provider == PROVIDER_HUMANSOFT)
    pending_disable = base_q.filter(HrEmployeeSnapshot.anomaly_status == "PENDING_DISABLE").count()
    new_hire = base_q.filter(HrEmployeeSnapshot.anomaly_status == "NEW_HIRE").count()
    rehire_conflict = base_q.filter(HrEmployeeSnapshot.anomaly_status == "REHIRE_CONFLICT").count()
    exception_exempt = base_q.filter(HrEmployeeSnapshot.anomaly_status == "EXCEPTION_EXEMPT").count()
    needs_review = base_q.filter(HrEmployeeSnapshot.link_status == "NEEDS_REVIEW").count()
    total_snapshots = base_q.count()

    runs = (
        db.query(HrApiSyncRun)
        .filter(HrApiSyncRun.provider == PROVIDER_HUMANSOFT)
        .order_by(desc(HrApiSyncRun.started_at))
        .limit(10)
        .all()
    )
    return {
        "enabled": cfg["enabled"],
        "schedule_enabled": cfg["schedule_enabled"],
        "schedule_times": cfg["schedule_times"],
        "environment": cfg["environment"],
        "sync_mode": cfg["sync_mode"],
        "has_api_key": cfg["has_api_key"],
        "company_id": cfg["company_id"],
        "last_run_at": cfg["last_run_at"],
        "last_run_status": cfg["last_run_status"],
        "last_run_summary": cfg["last_run_summary"],
        "counts": {
            "total_snapshots": total_snapshots,
            "pending_disable": pending_disable,
            "new_hire": new_hire,
            "rehire_conflict": rehire_conflict,
            "exception_exempt": exception_exempt,
            "needs_review": needs_review,
        },
        "recent_runs": [_sync_run_to_out(r) for r in runs],
    }


def get_humansoft_digest_summary(db: Session) -> Optional[Dict[str, Any]]:
    """Return compact HumanSoft Shadow Sync summary for the 07:00 Daily Digest Email (only when enabled)."""
    cfg = get_humansoft_config(db, include_decrypted_key=False)
    if not cfg.get("enabled") or not cfg.get("include_in_daily_digest", True):
        return None
    overview = get_humansoft_overview(db)
    pending_items = list_humansoft_snapshots(db, anomaly_status="PENDING_DISABLE", limit=5)
    return {
        "enabled": True,
        "environment": cfg["environment"],
        "last_run_at": cfg.get("last_run_at"),
        "last_run_status": cfg.get("last_run_status") or "IDLE",
        "counts": overview["counts"],
        "top_pending_disable": [
            {
                "employee_code": p["employee_code"],
                "full_name_th": p.get("full_name_th") or "",
                "matched_username": p.get("matched_username") or "-",
                "signout_dt": p["signout_dt"].isoformat() if p.get("signout_dt") else None,
            }
            for p in pending_items
        ],
    }
