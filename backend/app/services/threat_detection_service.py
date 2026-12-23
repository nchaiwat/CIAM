"""
Suspicious Log Pattern & Anomaly Detection Engine (Sprint 90 / v2.20.x).

Analyzes committed CIAM + Spoke IamAuditLog events asynchronously (non-blocking)
to detect security threats across all connected systems, dispatch real-time
Telegram Group + Admin Web Push alerts with anti-spam cooldowns, and generate
a 24-hour threat summary for the 07:00 AM Daily Security Digest email.
"""
import asyncio
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import html
import json
import logging
import os
import queue
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import desc, func, or_
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.core.audit_events import SEVERITY_RANK
from app.models.audit import IamAuditLog
from app.models.setting import SystemSetting
from app.models.user import AdminUser

logger = logging.getLogger("ciam.threat_detection")

THREAT_CONFIG_SETTING_KEY = "threat_detection_config"
BANGKOK_TZ = timezone(timedelta(hours=7))

IGNORED_SYSTEM_IPS = {"", "-", "127.0.0.1 (system)", "system", "n/a", "none"}
SKIP_ACTION_TYPES = {
    "THREAT_PATTERN_DETECTED",
    "SIEM_TEST_DELIVERY",
    "SIEM_FORWARD_FAILED",
    "TELEGRAM_HEALTH_ALERT",
    "THREAT_CONFIG_UPDATED",
}
ADMIN_ROLES_CHECK = {"SUPER_ADMIN", "ADMIN"}

DEFAULT_THREAT_CONFIG: Dict[str, Any] = {
    "enabled": True,
    "notify_telegram": True,
    "notify_web_push": True,
    "include_in_daily_digest": True,
    "cooldown_minutes": 15,
    "brute_force_threshold": 5,
    "brute_force_window_minutes": 5,
    "password_spray_user_threshold": 3,
    "password_spray_window_minutes": 10,
    "enable_brute_force_then_success": True,
    "enable_critical_event_alerts": True,
    "enable_sensitive_admin_alerts": True,
    "enable_resigned_probing_alert": True,
    "enable_off_hours_admin_login": True,
    "business_hours_start": 6,
    "business_hours_end": 22,
}

# In-memory cache + cooldown tracker + bounded worker queue
_config_lock = threading.Lock()
_cached_config: Optional[Dict[str, Any]] = None
_cached_config_at: float = 0.0
_CONFIG_CACHE_TTL = 30.0

_cooldown_lock = threading.Lock()
_cooldown_map: Dict[str, float] = {}

_threat_queue: "queue.Queue[Dict[str, Any]]" = queue.Queue(maxsize=2000)
_worker_lock = threading.Lock()
_worker_started = False


def _merge_threat_config(raw: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    cfg = dict(DEFAULT_THREAT_CONFIG)
    if isinstance(raw, dict):
        for k in DEFAULT_THREAT_CONFIG:
            if k in raw and raw[k] is not None:
                cfg[k] = raw[k]

    def _clamp_int(val: Any, default: int, lo: int, hi: int) -> int:
        try:
            return max(lo, min(hi, int(val)))
        except (TypeError, ValueError):
            return default

    cfg["cooldown_minutes"] = _clamp_int(cfg["cooldown_minutes"], 15, 1, 120)
    cfg["brute_force_threshold"] = _clamp_int(cfg["brute_force_threshold"], 5, 3, 50)
    cfg["brute_force_window_minutes"] = _clamp_int(cfg["brute_force_window_minutes"], 5, 1, 60)
    cfg["password_spray_user_threshold"] = _clamp_int(cfg["password_spray_user_threshold"], 3, 2, 30)
    cfg["password_spray_window_minutes"] = _clamp_int(cfg["password_spray_window_minutes"], 10, 1, 60)
    cfg["business_hours_start"] = _clamp_int(cfg["business_hours_start"], 6, 0, 23)
    cfg["business_hours_end"] = _clamp_int(cfg["business_hours_end"], 22, 0, 23)
    for bkey in (
        "enabled",
        "notify_telegram",
        "notify_web_push",
        "include_in_daily_digest",
        "enable_brute_force_then_success",
        "enable_critical_event_alerts",
        "enable_sensitive_admin_alerts",
        "enable_resigned_probing_alert",
        "enable_off_hours_admin_login",
    ):
        cfg[bkey] = bool(cfg.get(bkey, DEFAULT_THREAT_CONFIG[bkey]))
    return cfg


def load_threat_config(db: Session, *, use_cache: bool = False) -> Dict[str, Any]:
    global _cached_config, _cached_config_at
    now = time.monotonic()
    if use_cache:
        with _config_lock:
            if _cached_config is not None and (now - _cached_config_at) < _CONFIG_CACHE_TTL:
                return dict(_cached_config)

    row = db.query(SystemSetting).filter(SystemSetting.setting_key == THREAT_CONFIG_SETTING_KEY).first()
    merged = _merge_threat_config(row.setting_value if row else None)
    with _config_lock:
        _cached_config = dict(merged)
        _cached_config_at = now
    return merged


def save_threat_config(db: Session, updates: Dict[str, Any]) -> Dict[str, Any]:
    current = load_threat_config(db, use_cache=False)
    for k, v in updates.items():
        if k in DEFAULT_THREAT_CONFIG and v is not None:
            current[k] = v
    validated = _merge_threat_config(current)
    row = db.query(SystemSetting).filter(SystemSetting.setting_key == THREAT_CONFIG_SETTING_KEY).first()
    if not row:
        row = SystemSetting(
            setting_key=THREAT_CONFIG_SETTING_KEY,
            setting_value=validated,
            description="Suspicious log pattern & threat alert configuration",
        )
        db.add(row)
    else:
        row.setting_value = validated
        flag_modified(row, "setting_value")
    db.commit()
    invalidate_threat_config_cache()
    return validated


def invalidate_threat_config_cache() -> None:
    global _cached_config, _cached_config_at
    with _config_lock:
        _cached_config = None
        _cached_config_at = 0.0


def reset_threat_cooldowns() -> None:
    with _cooldown_lock:
        _cooldown_map.clear()


def _check_and_mark_cooldown(rule_id: str, scope_key: str, cooldown_minutes: int) -> bool:
    """Return True if alert is allowed to fire (not in cooldown), False if suppressed."""
    key = f"{rule_id}:{scope_key}".lower()
    now = time.monotonic()
    cooldown_sec = max(60.0, float(cooldown_minutes) * 60.0)
    with _cooldown_lock:
        last_ts = _cooldown_map.get(key)
        if last_ts is not None and (now - last_ts) < cooldown_sec:
            return False
        _cooldown_map[key] = now
        # Opportunistic pruning
        if len(_cooldown_map) > 500:
            cutoff = now - 7200.0
            stale = [k for k, ts in _cooldown_map.items() if ts < cutoff]
            for k in stale:
                _cooldown_map.pop(k, None)
        return True


def _is_valid_external_ip(ip: Optional[str]) -> bool:
    if not ip:
        return False
    clean = str(ip).strip().lower()
    return clean not in IGNORED_SYSTEM_IPS


def _to_utc_aware(dt: Any) -> datetime:
    if isinstance(dt, datetime):
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    if isinstance(dt, str) and dt.strip():
        try:
            parsed = datetime.fromisoformat(dt.strip().replace("Z", "+00:00"))
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    return datetime.now(timezone.utc)


def _format_threat_telegram_html(finding: Dict[str, Any]) -> str:
    sev = str(finding.get("severity") or "HIGH").upper()
    emoji = "🚨" if sev == "CRITICAL" else "⚠️" if sev == "HIGH" else "🟡"
    title = html.escape(str(finding.get("title_th") or "ตรวจพบพฤติกรรมต้องสงสัย"))
    summary = html.escape(str(finding.get("summary_th") or "-"))
    rule_id = html.escape(str(finding.get("rule_id") or "-"))
    source_app = html.escape(str(finding.get("source_app_code") or "CIAM"))
    ip_addr = html.escape(str(finding.get("ip_address") or "-"))
    target_user = html.escape(str(finding.get("target_username") or "-"))
    ev_id = finding.get("trigger_event_id") or "-"
    ts_bkk = _to_utc_aware(finding.get("detected_at")).astimezone(BANGKOK_TZ).strftime("%d/%m/%Y %H:%M:%S")
    count_val = finding.get("match_count")
    count_line = f"\n🔢 <b>จำนวนครั้งที่พบ:</b> <b>{count_val}</b>" if count_val else ""

    return (
        f"{emoji} <b>[CIAM SECURITY ALERT • {sev}]</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🛡️ <b>{title}</b>\n"
        f"• <b>Rule:</b> <code>{rule_id}</code> (Trigger Event ID: <code>{ev_id}</code>)\n"
        f"• <b>แหล่งที่มา:</b> <b>{source_app}</b>\n"
        f"• <b>IP Address:</b> <code>{ip_addr}</code>\n"
        f"• <b>บัญชีเป้าหมาย:</b> <code>{target_user}</code>"
        f"{count_line}\n"
        f"• <b>รายละเอียด:</b> {summary}\n"
        f"• <b>เวลา (Asia/Bangkok):</b> {ts_bkk}\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"<i>ตรวจสอบเพิ่มเติมได้ที่หน้า Audit Logs (Event ID 5505)</i>"
    )


async def _dispatch_threat_notifications_async(
    db: Session,
    finding: Dict[str, Any],
    cfg: Dict[str, Any],
) -> Dict[str, Any]:
    """Dispatch real-time threat finding to Telegram Group (+ active Admins) and Web Push."""
    result: Dict[str, Any] = {
        "recipients_count": 0,
        "success_deliveries": 0,
        "deliveries": [],
        "errors": [],
    }

    if cfg.get("notify_telegram", True):
        try:
            from app.core.config import settings
            from app.services.telegram_service import (
                _get_active_admin_telegram_ids,
                _split_chat_ids,
                get_health_monitor_config,
                send_telegram_message,
            )

            tg_cfg = get_health_monitor_config(db)
            bot_token = (tg_cfg.get("bot_token") or getattr(settings, "TELEGRAM_BOT_TOKEN", "") or "").strip()
            primary_chat_id = (tg_cfg.get("chat_id") or getattr(settings, "TELEGRAM_CHAT_ID", "") or "").strip()
            recipients = _split_chat_ids(primary_chat_id)
            if tg_cfg.get("notify_admins_enabled", True):
                for tid in _get_active_admin_telegram_ids(db):
                    if tid not in recipients:
                        recipients.append(tid)

            result["recipients_count"] = len(recipients)
            if bot_token and recipients:
                html_msg = _format_threat_telegram_html(finding)
                for r_id in recipients:
                    ok, msg = await send_telegram_message(bot_token, r_id, html_msg, parse_mode="HTML")
                    result["deliveries"].append({"chat_id": r_id, "success": bool(ok), "message": msg})
                    if ok:
                        result["success_deliveries"] += 1
                    else:
                        result["errors"].append(f"{r_id}: {msg}")
        except Exception as tg_err:
            result["errors"].append(f"Telegram dispatch error: {tg_err}")
            logger.warning("Threat alert Telegram dispatch failed: %s", tg_err)

    if cfg.get("notify_web_push", True):
        try:
            from app.services.web_push_service import dispatch_admin_web_push

            sev_raw = str(finding.get("severity") or "HIGH").upper()
            wp_sev = "critical" if sev_raw == "CRITICAL" else "warning"
            await dispatch_admin_web_push(
                db=db,
                title=f"🛡️ {finding.get('title_th') or 'Threat Detected'}",
                body=str(finding.get("summary_th") or "")[:180],
                url="/audit-logs",
                category="THREAT_ALERT",
                severity=wp_sev,
                urgency="high",
                persist_inbox=True,
                event_flag="notify_on_ad_alert",
            )
        except Exception as wp_err:
            logger.debug("Threat alert Web Push skipped: %s", wp_err)

    return result


def _is_admin_username(db: Session, raw_username: str) -> bool:
    clean = str(raw_username or "").strip()
    if clean.lower().startswith("admin:"):
        clean = clean.split(":", 1)[1].strip()
    elif clean.lower().startswith("user:"):
        clean = clean.split(":", 1)[1].strip()
    if not clean:
        return False
    row = (
        db.query(AdminUser.role)
        .filter(func.lower(AdminUser.username) == clean.lower(), AdminUser.is_active == True)
        .first()
    )
    if not row:
        return False
    return str(row[0] or "").upper() in ADMIN_ROLES_CHECK


def evaluate_event_for_threats(
    db: Session,
    event: Dict[str, Any],
    cfg: Optional[Dict[str, Any]] = None,
    *,
    send_notifications: bool = True,
    persist_audit: bool = True,
    respect_cooldown: bool = True,
) -> List[Dict[str, Any]]:
    """
    Evaluate a single audit log snapshot against all configured threat patterns.
    Returns the list of triggered findings (after cooldown filtering).
    """
    active_cfg = _merge_threat_config(cfg) if cfg is not None else load_threat_config(db, use_cache=False)
    if not active_cfg.get("enabled", True):
        return []

    action_type = str(event.get("action_type") or "").strip().upper()
    try:
        event_id = int(event.get("event_id") or 0)
    except (TypeError, ValueError):
        event_id = 0

    if action_type in SKIP_ACTION_TYPES or event_id == 5505:
        return []

    source_app = str(event.get("source_app_code") or "CIAM").strip().upper()
    ip_addr = str(event.get("ip_address") or "").strip()
    target_user = str(event.get("target_username") or event.get("actor_username") or "-").strip()
    actor_user = str(event.get("actor_username") or "-").strip()
    event_dt = _to_utc_aware(event.get("created_at"))
    has_ip = _is_valid_external_ip(ip_addr)

    candidates: List[Dict[str, Any]] = []

    def _add_finding(
        rule_id: str,
        severity: str,
        title_th: str,
        summary_th: str,
        scope_key: str,
        match_count: Optional[int] = None,
        extra: Optional[Dict[str, Any]] = None,
    ) -> None:
        item = {
            "rule_id": rule_id,
            "severity": severity,
            "title_th": title_th,
            "summary_th": summary_th,
            "scope_key": scope_key,
            "source_app_code": source_app,
            "ip_address": ip_addr or "-",
            "actor_username": actor_user,
            "target_username": target_user,
            "trigger_event_id": event_id,
            "trigger_action_type": action_type,
            "match_count": match_count,
            "detected_at": event_dt.isoformat(),
        }
        if extra:
            item.update(extra)
        candidates.append(item)

    # Rule 1 & Rule 2: Brute-Force IP & Password Spraying (4625 across CIAM + Spokes)
    if event_id == 4625 and has_ip:
        bf_win = active_cfg["brute_force_window_minutes"]
        bf_thr = active_cfg["brute_force_threshold"]
        bf_since = event_dt - timedelta(minutes=bf_win)
        bf_count = (
            db.query(IamAuditLog.id)
            .filter(
                IamAuditLog.event_id == 4625,
                IamAuditLog.ip_address == ip_addr,
                IamAuditLog.created_at >= bf_since,
            )
            .count()
        )
        if bf_count >= bf_thr:
            _add_finding(
                "BRUTE_FORCE_IP",
                "HIGH",
                "ตรวจพบการเดารหัสผ่านซ้ำ (Brute-Force Attack)",
                f"IP {ip_addr} พยายามเข้าสู่ระบบล้มเหลว (4625) จำนวน {bf_count} ครั้งภายใน {bf_win} นาที (ล่าสุดที่ {source_app})",
                scope_key=ip_addr,
                match_count=bf_count,
                extra={"window_minutes": bf_win},
            )

        sp_win = active_cfg["password_spray_window_minutes"]
        sp_thr = active_cfg["password_spray_user_threshold"]
        sp_since = event_dt - timedelta(minutes=sp_win)
        spray_rows = (
            db.query(IamAuditLog.target_username)
            .filter(
                IamAuditLog.event_id == 4625,
                IamAuditLog.ip_address == ip_addr,
                IamAuditLog.created_at >= sp_since,
            )
            .all()
        )
        distinct_users = sorted({str(r[0] or "").strip().lower() for r in spray_rows if r[0]})
        if len(distinct_users) >= sp_thr:
            _add_finding(
                "PASSWORD_SPRAY_IP",
                "CRITICAL",
                "ตรวจพบการลองรหัสผ่านหลายบัญชี (Password Spraying)",
                f"IP {ip_addr} ลองเข้าสู่ระบบล้มเหลวข้าม {len(distinct_users)} บัญชีภายใน {sp_win} นาที: {', '.join(distinct_users[:5])}",
                scope_key=ip_addr,
                match_count=len(distinct_users),
                extra={"distinct_users": distinct_users[:10], "window_minutes": sp_win},
            )

    # Rule 3: Brute-Force Followed by Success (4624 after >=3 failures from same IP in 10 min)
    if active_cfg.get("enable_brute_force_then_success", True) and event_id == 4624 and has_ip:
        since_10m = event_dt - timedelta(minutes=10)
        prior_fails = (
            db.query(IamAuditLog.id)
            .filter(
                IamAuditLog.event_id == 4625,
                IamAuditLog.ip_address == ip_addr,
                IamAuditLog.created_at >= since_10m,
                IamAuditLog.created_at <= event_dt,
            )
            .count()
        )
        if prior_fails >= 3:
            _add_finding(
                "BRUTE_FORCE_THEN_SUCCESS",
                "CRITICAL",
                "ล็อกอินสำเร็จหลังเดารหัสผ่านหลายครั้ง (Suspected Compromise)",
                f"บัญชี {target_user} ล็อกอินสำเร็จ (4624) ที่ {source_app} จาก IP {ip_addr} หลังพบการล็อกอินล้มเหลว {prior_fails} ครั้งใน 10 นาที",
                scope_key=f"{ip_addr}:{target_user}",
                match_count=prior_fails,
            )

    # Rule 4: Critical Security Events
    if active_cfg.get("enable_critical_event_alerts", True):
        if event_id == 5601:
            _add_finding(
                "CRITICAL_BREAK_GLASS",
                "CRITICAL",
                "เปิด/ปิดโหมดฉุกเฉิน Break-Glass บนระบบลูก",
                f"พบเหตุการณ์ Break-Glass (5601) ที่ระบบ {source_app} โดย {actor_user}: {event.get('reason') or action_type}",
                scope_key=f"{source_app}:5601",
            )
        elif event_id == 5203:
            _add_finding(
                "CRITICAL_PASSKEY_CLONE",
                "CRITICAL",
                "ตรวจพบความผิดปกติ / โคลน Passkey (5203)",
                f"บัญชี {target_user} ตรวจพบลายเซ็น Passkey ผิดปกติจาก IP {ip_addr or '-'}",
                scope_key=f"{target_user}:5203",
            )
        elif event_id in (5303, 5403):
            label = "AD Mass-Disable Guard" if event_id == 5303 else "HR Mass-Block Circuit Breaker"
            _add_finding(
                "CRITICAL_SAFETY_GUARD",
                "CRITICAL",
                f"ระบบป้องกัน {label} ทำงาน ({event_id})",
                f"ระงับการเปลี่ยนแปลงบัญชีจำนวนมากอัตโนมัติ: {event.get('reason') or action_type}",
                scope_key=f"{event_id}",
            )
        elif event_id == 4740:
            _add_finding(
                "ACCOUNT_LOCKOUT_OR_BOT",
                "HIGH",
                "บัญชีถูกล็อก / บล็อกบอทหรือ Rate Limit (4740)",
                f"พบเหตุการณ์ {action_type} ที่ {source_app} (IP: {ip_addr or '-'}, Target: {target_user})",
                scope_key=f"{ip_addr or target_user}:4740",
            )

    # Rule 5: Resigned Employee Probing
    if active_cfg.get("enable_resigned_probing_alert", True) and action_type == "HR_RESIGNED_LOGIN_BLOCKED":
        _add_finding(
            "RESIGNED_ACCOUNT_PROBING",
            "HIGH",
            "บัญชีพนักงานลาออกพยายามเข้าสู่ระบบ",
            f"บล็อกการเข้าสู่ระบบของบัญชี {target_user} (HR RESIGNED) ที่ {source_app} จาก IP {ip_addr or '-'}",
            scope_key=f"{target_user}:{ip_addr or 'noip'}",
        )

    # Rule 6: Sensitive Admin Actions & Off-Hours Admin Login
    if active_cfg.get("enable_sensitive_admin_alerts", True):
        if event_id == 5104:
            _add_finding(
                "SENSITIVE_CREDENTIAL_VIEW",
                "HIGH",
                "มีการเปิดดู API Key / Secret ระบบลูก (5104)",
                f"{actor_user} เปิดดูข้อมูลลับของระบบ {event.get('affected_app_code') or '-'} จาก IP {ip_addr or '-'}",
                scope_key=f"{actor_user}:{event.get('affected_app_code') or 'app'}",
            )
        elif event_id == 4728:
            _add_finding(
                "ADMIN_ROLE_CHANGED",
                "HIGH",
                "เปลี่ยนแปลงบทบาท / สิทธิ์ผู้ดูแลระบบ (4728)",
                f"{actor_user} เปลี่ยนสิทธิ์ของ {target_user}: {event.get('reason') or ''}",
                scope_key=f"{actor_user}:{target_user}:4728",
            )
        elif event_id == 4719 and action_type in ("SIEM_CONFIG_UPDATED", "UPDATE_AD_CLUSTER", "UPDATE_SYSTEM_SETTING"):
            _add_finding(
                "SECURITY_POLICY_CHANGED",
                "MEDIUM",
                "แก้ไขนโยบายความปลอดภัย / SIEM / AD Cluster (4719)",
                f"{actor_user} แก้ไข {action_type}: {event.get('reason') or ''}",
                scope_key=f"{actor_user}:{action_type}",
            )

    if active_cfg.get("enable_off_hours_admin_login", True) and event_id == 4624:
        bkk_hour = event_dt.astimezone(BANGKOK_TZ).hour
        start_h = active_cfg["business_hours_start"]
        end_h = active_cfg["business_hours_end"]
        is_off_hours = (bkk_hour < start_h or bkk_hour >= end_h) if start_h < end_h else (end_h <= bkk_hour < start_h)
        if is_off_hours and _is_admin_username(db, target_user):
            _add_finding(
                "OFF_HOURS_ADMIN_LOGIN",
                "MEDIUM",
                "ผู้ดูแลระบบล็อกอินนอกเวลาทำการ",
                f"บัญชีผู้ดูแล {target_user} ล็อกอินที่ {source_app} เวลา {event_dt.astimezone(BANGKOK_TZ).strftime('%H:%M น.')} (นอกช่วง {start_h:02d}:00–{end_h:02d}:00) จาก IP {ip_addr or '-'}",
                scope_key=f"{target_user}:{ip_addr or 'noip'}",
            )

    triggered: List[Dict[str, Any]] = []
    for finding in candidates:
        if respect_cooldown and not _check_and_mark_cooldown(
            finding["rule_id"],
            finding["scope_key"],
            active_cfg["cooldown_minutes"],
        ):
            continue

        if send_notifications:
            try:
                delivery_info = asyncio.run(_dispatch_threat_notifications_async(db, finding, active_cfg))
                finding["notification_delivery"] = delivery_info
            except RuntimeError:
                # Already inside an event loop: run in a helper thread safely
                holder: Dict[str, Any] = {}

                def _runner():
                    holder["res"] = asyncio.run(_dispatch_threat_notifications_async(db, finding, active_cfg))

                t = threading.Thread(target=_runner, daemon=True)
                t.start()
                t.join(timeout=15.0)
                if "res" in holder:
                    finding["notification_delivery"] = holder["res"]

        if persist_audit:
            db.add(
                IamAuditLog(
                    event_id=5505,
                    event_category="SYSTEM_ALERT",
                    severity=finding["severity"],
                    source_app_code="CIAM",
                    source_app_name="Central IAM",
                    actor_username="System-ThreatDetector",
                    action_type="THREAT_PATTERN_DETECTED",
                    target_username=str(finding["target_username"])[:100],
                    affected_app_code=str(finding["source_app_code"])[:50],
                    execution_mode="THREAT_ENGINE",
                    ip_address=str(finding["ip_address"])[:50] if finding["ip_address"] != "-" else None,
                    status="SUCCESS",
                    reason=finding["summary_th"],
                    details=json.dumps(finding, ensure_ascii=False),
                )
            )
            db.commit()

        triggered.append(finding)

    return triggered


def _threat_worker_loop() -> None:
    from app.core.database import SessionLocal

    while True:
        event = _threat_queue.get()
        db = SessionLocal()
        try:
            evaluate_event_for_threats(db, event, send_notifications=True, persist_audit=True, respect_cooldown=True)
        except Exception as exc:
            logger.warning("Threat detection worker error: %s", exc)
            try:
                db.rollback()
            except Exception:
                pass
        finally:
            db.close()
            _threat_queue.task_done()


def _ensure_worker_started() -> None:
    global _worker_started
    if _worker_started:
        return
    with _worker_lock:
        if not _worker_started:
            t = threading.Thread(target=_threat_worker_loop, name="ciam-threat-detector", daemon=True)
            t.start()
            _worker_started = True


def enqueue_threat_detection(events: List[Dict[str, Any]]) -> int:
    """Non-blocking enqueue of committed audit events for real-time threat evaluation."""
    if not events:
        return 0
    # Keep unit tests deterministic and fast; dedicated tests invoke evaluate_event_for_threats directly.
    if os.getenv("PYTEST_CURRENT_TEST"):
        return 0

    _ensure_worker_started()
    enqueued = 0
    for ev in events:
        act = str(ev.get("action_type") or "").upper()
        if act in SKIP_ACTION_TYPES or ev.get("event_id") == 5505:
            continue
        try:
            _threat_queue.put_nowait(ev)
            enqueued += 1
        except queue.Full:
            logger.warning("Threat detection queue full; dropping event_id=%s", ev.get("event_id"))
            break
    return enqueued


async def send_test_threat_alert(db: Session, triggered_by: str = "admin") -> Dict[str, Any]:
    """Send a synthetic HIGH Threat Alert to Telegram Group + Admin Web Push to verify alerting."""
    cfg = load_threat_config(db, use_cache=False)
    sample = {
        "rule_id": "BRUTE_FORCE_IP_TEST",
        "severity": "HIGH",
        "title_th": "[ทดสอบ] ตรวจพบการเดารหัสผ่านซ้ำ (Brute-Force Attack)",
        "summary_th": f"ข้อความทดสอบระบบแจ้งเตือนภัยคุกคามอัตโนมัติ (สั่งทดสอบโดย {triggered_by})",
        "source_app_code": "CIAM",
        "ip_address": "203.0.113.99",
        "actor_username": f"admin:{triggered_by}",
        "target_username": "test.target",
        "trigger_event_id": 4625,
        "trigger_action_type": "ADMIN_LOGIN_FAILED",
        "match_count": cfg["brute_force_threshold"],
        "detected_at": datetime.now(timezone.utc).isoformat(),
    }
    res = await _dispatch_threat_notifications_async(db, sample, cfg)
    ok_cnt = int(res["success_deliveries"])
    total_cnt = int(res["recipients_count"])
    return {
        "success": ok_cnt > 0,
        "partial_failed": 0 < ok_cnt < total_cnt,
        "summary": f"ส่ง Threat Alert ทดสอบสำเร็จ {ok_cnt}/{total_cnt} ช่องทาง",
        "recipients_count": total_cnt,
        "success_deliveries": ok_cnt,
        "deliveries": res["deliveries"],
        "errors": res["errors"],
    }


def collect_24h_threat_summary(db: Session, hours: int = 24) -> Dict[str, Any]:
    """Aggregate suspicious patterns and security metrics across BOTH CIAM and Spoke logs."""
    now_utc = datetime.now(timezone.utc)
    since_dt = now_utc - timedelta(hours=hours)
    cfg = load_threat_config(db, use_cache=False)

    logs = (
        db.query(IamAuditLog)
        .filter(IamAuditLog.created_at >= since_dt)
        .order_by(desc(IamAuditLog.created_at))
        .limit(5000)
        .all()
    )

    def _fmt_bkk(dt: Optional[datetime]) -> str:
        if not dt:
            return "-"
        return _to_utc_aware(dt).astimezone(BANGKOK_TZ).strftime("%d/%m %H:%M")

    failed_logins = 0
    lockouts_bot = 0
    break_glass_events = 0
    resigned_probing = 0
    sensitive_admin_ops = 0
    spoke_security_events = 0

    ip_fail_counts: Counter = Counter()
    ip_fail_users: Dict[str, set] = defaultdict(set)
    ip_fail_sources: Dict[str, set] = defaultdict(set)
    user_fail_counts: Counter = Counter()
    user_fail_ips: Dict[str, set] = defaultdict(set)

    ip_fail_times: Dict[str, List[datetime]] = defaultdict(list)
    ip_success_after_fail: List[Tuple[str, str, str, datetime, int]] = []

    recorded_patterns: List[Dict[str, Any]] = []
    seen_pattern_keys = set()

    for log in logs:
        ev_id = int(log.event_id or 0)
        act = str(log.action_type or "").upper()
        sev = str(log.severity or "INFO").upper()
        src = str(log.source_app_code or "CIAM").upper()
        ip = str(log.ip_address or "").strip()
        target = str(log.target_username or "-").strip()
        log_dt = _to_utc_aware(log.created_at)

        if src != "CIAM" and (sev in ("MEDIUM", "HIGH", "CRITICAL") or str(log.status or "").upper() == "FAILED"):
            spoke_security_events += 1

        if ev_id == 5505 or act == "THREAT_PATTERN_DETECTED":
            parsed: Dict[str, Any] = {}
            if log.details:
                try:
                    parsed = json.loads(log.details)
                except Exception:
                    parsed = {}
            rule_id = str(parsed.get("rule_id") or "THREAT_PATTERN_DETECTED")
            dedupe_k = f"{rule_id}:{ip or '-'}:{target}"
            if dedupe_k not in seen_pattern_keys:
                seen_pattern_keys.add(dedupe_k)
                recorded_patterns.append({
                    "rule_id": rule_id,
                    "severity": str(parsed.get("severity") or sev).upper(),
                    "title_th": str(parsed.get("title_th") or "ตรวจพบพฤติกรรมต้องสงสัย"),
                    "summary_th": str(log.reason or parsed.get("summary_th") or "-"),
                    "source_app_code": str(parsed.get("source_app_code") or log.affected_app_code or src),
                    "ip_address": ip or "-",
                    "target_username": target,
                    "match_count": parsed.get("match_count"),
                    "timestamp": _fmt_bkk(log_dt),
                })
            continue

        if ev_id == 4625:
            failed_logins += 1
            if _is_valid_external_ip(ip):
                ip_fail_counts[ip] += 1
                ip_fail_users[ip].add(target.lower())
                ip_fail_sources[ip].add(src)
                ip_fail_times[ip].append(log_dt)
            if target and target != "-":
                user_fail_counts[target] += 1
                if _is_valid_external_ip(ip):
                    user_fail_ips[target].add(ip)

        if ev_id == 4740:
            lockouts_bot += 1
            if _is_valid_external_ip(ip):
                ip_fail_counts[ip] += 1
                ip_fail_sources[ip].add(src)

        if ev_id == 5601:
            break_glass_events += 1
            k = f"CRITICAL_BREAK_GLASS:{src}"
            if k not in seen_pattern_keys:
                seen_pattern_keys.add(k)
                recorded_patterns.append({
                    "rule_id": "CRITICAL_BREAK_GLASS",
                    "severity": "CRITICAL",
                    "title_th": "เปิด/ปิดโหมดฉุกเฉิน Break-Glass",
                    "summary_th": str(log.reason or act),
                    "source_app_code": src,
                    "ip_address": ip or "-",
                    "target_username": target,
                    "match_count": 1,
                    "timestamp": _fmt_bkk(log_dt),
                })

        if ev_id == 5203:
            k = f"CRITICAL_PASSKEY_CLONE:{target}"
            if k not in seen_pattern_keys:
                seen_pattern_keys.add(k)
                recorded_patterns.append({
                    "rule_id": "CRITICAL_PASSKEY_CLONE",
                    "severity": "CRITICAL",
                    "title_th": "ตรวจพบความผิดปกติ / โคลน Passkey",
                    "summary_th": str(log.reason or act),
                    "source_app_code": src,
                    "ip_address": ip or "-",
                    "target_username": target,
                    "match_count": 1,
                    "timestamp": _fmt_bkk(log_dt),
                })

        if ev_id in (5303, 5403):
            k = f"CRITICAL_SAFETY_GUARD:{ev_id}"
            if k not in seen_pattern_keys:
                seen_pattern_keys.add(k)
                recorded_patterns.append({
                    "rule_id": "CRITICAL_SAFETY_GUARD",
                    "severity": "CRITICAL",
                    "title_th": "AD Mass-Disable Guard" if ev_id == 5303 else "HR Mass-Block Circuit Breaker",
                    "summary_th": str(log.reason or act),
                    "source_app_code": src,
                    "ip_address": ip or "-",
                    "target_username": target,
                    "match_count": 1,
                    "timestamp": _fmt_bkk(log_dt),
                })

        if act == "HR_RESIGNED_LOGIN_BLOCKED":
            resigned_probing += 1
            k = f"RESIGNED_ACCOUNT_PROBING:{target}"
            if k not in seen_pattern_keys:
                seen_pattern_keys.add(k)
                recorded_patterns.append({
                    "rule_id": "RESIGNED_ACCOUNT_PROBING",
                    "severity": "HIGH",
                    "title_th": "บัญชีพนักงานลาออกพยายามเข้าสู่ระบบ",
                    "summary_th": str(log.reason or act),
                    "source_app_code": src,
                    "ip_address": ip or "-",
                    "target_username": target,
                    "match_count": 1,
                    "timestamp": _fmt_bkk(log_dt),
                })

        if ev_id in (5104, 4728, 4719) and act not in ("THREAT_CONFIG_UPDATED",):
            sensitive_admin_ops += 1

    # Retrospective brute-force & password spray synthesis across the 24h window
    for ip, cnt in ip_fail_counts.most_common(10):
        distinct_u = len(ip_fail_users[ip])
        srcs_str = ", ".join(sorted(ip_fail_sources[ip])) or "CIAM"
        if distinct_u >= cfg["password_spray_user_threshold"]:
            k = f"PASSWORD_SPRAY_IP:{ip}"
            if k not in seen_pattern_keys:
                seen_pattern_keys.add(k)
                recorded_patterns.append({
                    "rule_id": "PASSWORD_SPRAY_IP",
                    "severity": "CRITICAL",
                    "title_th": "ลองรหัสผ่านข้ามหลายบัญชี (Password Spraying)",
                    "summary_th": f"IP {ip} ลองเข้าสู่ระบบล้มเหลวข้าม {distinct_u} บัญชี ({cnt} ครั้ง)",
                    "source_app_code": srcs_str,
                    "ip_address": ip,
                    "target_username": f"{distinct_u} accounts",
                    "match_count": cnt,
                    "timestamp": "ในรอบ 24 ชม.",
                })
        elif cnt >= cfg["brute_force_threshold"]:
            k = f"BRUTE_FORCE_IP:{ip}"
            if k not in seen_pattern_keys:
                seen_pattern_keys.add(k)
                recorded_patterns.append({
                    "rule_id": "BRUTE_FORCE_IP",
                    "severity": "HIGH",
                    "title_th": "เดารหัสผ่านซ้ำ (Brute-Force IP)",
                    "summary_th": f"IP {ip} ล็อกอินล้มเหลว/ถูกล็อก {cnt} ครั้งใน 24 ชม.",
                    "source_app_code": srcs_str,
                    "ip_address": ip,
                    "target_username": ", ".join(sorted(ip_fail_users[ip])[:3]) or "-",
                    "match_count": cnt,
                    "timestamp": "ในรอบ 24 ชม.",
                })

    # Retrospective Brute-Force-then-Success check
    for log in logs:
        if int(log.event_id or 0) == 4624:
            ip = str(log.ip_address or "").strip()
            if _is_valid_external_ip(ip) and ip in ip_fail_times:
                succ_dt = _to_utc_aware(log.created_at)
                prior = [t for t in ip_fail_times[ip] if succ_dt - timedelta(minutes=10) <= t <= succ_dt]
                if len(prior) >= 3:
                    ip_success_after_fail.append((ip, str(log.target_username or "-"), str(log.source_app_code or "CIAM"), succ_dt, len(prior)))

    for ip, target, src, succ_dt, prior_cnt in ip_success_after_fail[:5]:
        k = f"BRUTE_FORCE_THEN_SUCCESS:{ip}:{target}"
        if k not in seen_pattern_keys:
            seen_pattern_keys.add(k)
            recorded_patterns.append({
                "rule_id": "BRUTE_FORCE_THEN_SUCCESS",
                "severity": "CRITICAL",
                "title_th": "ล็อกอินสำเร็จหลังเดารหัสผ่านหลายครั้ง",
                "summary_th": f"{target} ล็อกอินสำเร็จจาก {ip} หลังพลาด {prior_cnt} ครั้งใน 10 นาที",
                "source_app_code": src,
                "ip_address": ip,
                "target_username": target,
                "match_count": prior_cnt,
                "timestamp": _fmt_bkk(succ_dt),
            })

    recorded_patterns.sort(key=lambda p: (-SEVERITY_RANK.get(p["severity"], 0), p.get("timestamp") or ""))
    critical_count = sum(1 for p in recorded_patterns if p["severity"] == "CRITICAL")
    high_count = sum(1 for p in recorded_patterns if p["severity"] == "HIGH")
    medium_count = sum(1 for p in recorded_patterns if p["severity"] == "MEDIUM")

    top_suspicious_ips = [
        {
            "ip": ip,
            "failed_count": cnt,
            "distinct_users": len(ip_fail_users[ip]),
            "sources": sorted(ip_fail_sources[ip]),
        }
        for ip, cnt in ip_fail_counts.most_common(5)
    ]
    top_targeted_users = [
        {
            "username": uname,
            "failed_count": cnt,
            "distinct_ips": len(user_fail_ips[uname]),
        }
        for uname, cnt in user_fail_counts.most_common(5)
    ]

    return {
        "window_hours": hours,
        "total_alerts": len(recorded_patterns),
        "critical_count": critical_count,
        "high_count": high_count,
        "medium_count": medium_count,
        "failed_logins_24h": failed_logins,
        "lockouts_bot_24h": lockouts_bot,
        "break_glass_24h": break_glass_events,
        "resigned_probing_24h": resigned_probing,
        "sensitive_admin_ops_24h": sensitive_admin_ops,
        "spoke_security_events_24h": spoke_security_events,
        "top_suspicious_ips": top_suspicious_ips,
        "top_targeted_users": top_targeted_users,
        "detected_patterns": recorded_patterns[:15],
    }
