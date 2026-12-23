import html
import json
import re
import time
import asyncio
import logging
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Tuple, Optional
import httpx
from sqlalchemy.orm import Session
from sqlalchemy import text, func
from app.core.config import settings
from app.models.setting import SystemSetting
from app.models.application import ConnectedApplication
from app.models.identity import MasterIdentity
from app.models.user import AdminUser
from app.models.audit import IamAuditLog
from app.connectors.base import ConnectorHealth
from app.connectors.ad_proxy import (
    AdProxyConnector,
    get_ad_gateway_candidates,
    get_ad_gateway_cluster_config,
    probe_ad_gateway_cluster,
)

logger = logging.getLogger("ciam.telegram")

BANGKOK_TZ = timezone(timedelta(hours=7))

DEFAULT_HEALTH_MONITOR: Dict[str, Any] = {
    "enabled": False,
    "start_time": "08:00",
    "interval_hours": 4,
    "bot_token": "",
    "chat_id": "",
    "notify_admins_enabled": True,
    "last_run_at": None,
    "last_status": "IDLE",
    "last_summary": None,
    "last_error": None,
}

def get_bangkok_now() -> datetime:
    return datetime.now(timezone.utc).astimezone(BANGKOK_TZ)

def calculate_next_health_run(start_time_str: str, interval_hours: int, now_bkk: datetime) -> Optional[str]:
    """Calculate next run time based on start_time and interval_hours."""
    try:
        parts = start_time_str.split(":")
        start_h = int(parts[0])
        start_m = int(parts[1]) if len(parts) > 1 else 0

        # Calculate run points in a day: start_h, start_h + interval, ...
        interval = max(1, min(24, int(interval_hours)))
        today_runs = []
        for i in range(24 // interval + 1):
            h = (start_h + i * interval) % 24
            dt = now_bkk.replace(hour=h, minute=start_m, second=0, microsecond=0)
            today_runs.append(dt)

        # Sort today runs
        today_runs = sorted(list(set(today_runs)))

        # Find first run that is > now_bkk
        for run_dt in today_runs:
            if run_dt > now_bkk:
                return run_dt.isoformat()

        # If all today runs passed, next is first run tomorrow
        tomorrow_first = today_runs[0] + timedelta(days=1)
        return tomorrow_first.isoformat()
    except Exception as e:
        logger.warning("Error calculating next health run: %s", e)
        return None

def get_health_monitor_config(db: Session) -> Dict[str, Any]:
    setting = db.query(SystemSetting).filter_by(setting_key="health_monitor_schedule").first()
    if not setting:
        config = DEFAULT_HEALTH_MONITOR.copy()
        config["bot_token"] = getattr(settings, "TELEGRAM_BOT_TOKEN", "") or ""
        config["chat_id"] = getattr(settings, "TELEGRAM_CHAT_ID", "") or ""
    else:
        config = {**DEFAULT_HEALTH_MONITOR, **setting.setting_value}
        if not config.get("bot_token"):
            config["bot_token"] = getattr(settings, "TELEGRAM_BOT_TOKEN", "") or ""
        if not config.get("chat_id"):
            config["chat_id"] = getattr(settings, "TELEGRAM_CHAT_ID", "") or ""

    now_bkk = get_bangkok_now()
    config["next_run_at"] = calculate_next_health_run(
        config.get("start_time", "08:00"),
        int(config.get("interval_hours", 4)),
        now_bkk
    )
    return config

def save_health_monitor_config(db: Session, update_data: Dict[str, Any]) -> Dict[str, Any]:
    from sqlalchemy.orm.attributes import flag_modified
    setting = db.query(SystemSetting).filter_by(setting_key="health_monitor_schedule").first()
    current_val = dict(setting.setting_value) if (setting and setting.setting_value) else DEFAULT_HEALTH_MONITOR.copy()

    if "enabled" in update_data and update_data["enabled"] is not None:
        current_val["enabled"] = bool(update_data["enabled"])
    if "start_time" in update_data and update_data["start_time"]:
        parts = str(update_data["start_time"]).strip().split(":")
        if len(parts) >= 2 and 0 <= int(parts[0]) <= 23 and 0 <= int(parts[1]) <= 59:
            current_val["start_time"] = f"{int(parts[0]):02d}:{int(parts[1]):02d}"
    if "interval_hours" in update_data and update_data["interval_hours"] is not None:
        try:
            val = int(update_data["interval_hours"])
            if val in [1, 2, 4, 6, 8, 12, 24]:
                current_val["interval_hours"] = val
        except (ValueError, TypeError):
            pass
    if "bot_token" in update_data and update_data["bot_token"] is not None:
        current_val["bot_token"] = str(update_data["bot_token"]).strip()
    if "chat_id" in update_data and update_data["chat_id"] is not None:
        current_val["chat_id"] = str(update_data["chat_id"]).strip()
    if "notify_admins_enabled" in update_data and update_data["notify_admins_enabled"] is not None:
        current_val["notify_admins_enabled"] = bool(update_data["notify_admins_enabled"])

    if not setting:
        setting = SystemSetting(
            setting_key="health_monitor_schedule",
            setting_value=dict(current_val),
            description="Telegram Health Monitor and AD Sync Agent periodic alert configuration"
        )
        db.add(setting)
    else:
        setting.setting_value = dict(current_val)
        flag_modified(setting, "setting_value")

    db.commit()
    db.refresh(setting)
    return get_health_monitor_config(db)

def _get_active_admin_telegram_ids(db: Session) -> List[str]:
    """Return unique Telegram IDs for active administrator roles whose accounts are not disabled."""
    from app.services.daily_digest_service import ADMIN_NOTIFICATION_ROLES, is_identity_effectively_active

    admins = (
        db.query(AdminUser)
        .filter(
            AdminUser.is_active == True,
            AdminUser.role.in_(list(ADMIN_NOTIFICATION_ROLES)),
            AdminUser.telegram_id != None,
        )
        .all()
    )
    ids: List[str] = []
    for a in admins:
        tid = (a.telegram_id or "").strip()
        if not tid:
            continue
        uname_clean = (a.username or "").strip().lower()
        if uname_clean not in {"admin", "superadmin"}:
            linked_ident = (
                db.query(MasterIdentity)
                .filter(func.lower(MasterIdentity.username) == uname_clean)
                .first()
            )
            if linked_ident:
                ident_active, _ = is_identity_effectively_active(db, linked_ident)
                if not ident_active:
                    continue
        if tid not in ids:
            ids.append(tid)
    return ids


def _build_sap_b1_connector(db: Session) -> Tuple[Any, Optional[ConnectedApplication]]:
    """Instantiate SapB1Connector using ConnectedApplication('sap_b1') config or safe defaults."""
    from app.connectors.sap_b1 import SapB1Connector

    app_record = (
        db.query(ConnectedApplication)
        .filter(func.lower(ConnectedApplication.app_code) == "sap_b1")
        .first()
    )
    if app_record:
        connector = SapB1Connector(
            base_url=app_record.base_url or "https://sapb1.waapps.net",
            api_key=app_record.api_key or "",
            company_db=app_record.sap_company_db or "",
            sap_username=app_record.sap_username or "",
            sap_password=app_record.sap_password or "",
            app_code=app_record.app_code,
        )
    else:
        connector = SapB1Connector(
            base_url="https://sapb1.waapps.net",
            app_code="sap_b1",
        )
    return connector, app_record


async def check_full_system_health(db: Session) -> Dict[str, Any]:
    """Inspect Central IAM Engine, PostgreSQL DB, AD Sync Agent, SAP B1, and Connected Apps."""
    now_bkk = get_bangkok_now()

    # 1. PostgreSQL Database Check
    db_start = time.time()
    db_ok = False
    db_latency = 0
    try:
        db.execute(text("SELECT 1;"))
        db_latency = int((time.time() - db_start) * 1000)
        db_ok = True
    except Exception as exc:
        logger.error("DB health check error: %s", exc)

    # 2. AD Sync Agent / Multi-VPN Cluster & 3. SAP B1 concurrently
    sap_monitor_cfg = get_sap_monitor_status(db)
    sap_connector, _ = _build_sap_b1_connector(db)

    async def _safe_sap_check() -> ConnectorHealth:
        try:
            return await sap_connector.health_check()
        except Exception as exc:
            logger.error("SAP B1 health check error: %s", exc)
            return ConnectorHealth(
                is_online=False,
                latency_ms=0,
                message=f"SAP B1 Check Error: {str(exc)[:100]}",
            )

    ad_cluster, sap_health = await asyncio.gather(
        probe_ad_gateway_cluster(db),
        _safe_sap_check(),
    )
    active_ad_node = ad_cluster["active_node"]

    sap_monitor_enabled = bool(sap_monitor_cfg.get("enabled", True))
    sap_healthy_for_overall = bool(sap_health.is_online) if sap_monitor_enabled else True

    # 4. Connected Applications
    apps = db.query(ConnectedApplication).filter(ConnectedApplication.is_active == True).all()
    online_apps = [a for a in apps if a.health_status == "ONLINE"]

    all_healthy = db_ok and ad_cluster["all_online"] and sap_healthy_for_overall

    return {
        "timestamp_bkk": now_bkk.strftime("%Y-%m-%d %H:%M:%S"),
        "all_healthy": all_healthy,
        "database": {
            "is_connected": db_ok,
            "latency_ms": db_latency,
            "engine": "PostgreSQL / SQLite"
        },
        "ad_sync_agent": {
            "is_online": bool(ad_cluster["any_online"]),
            "all_online": bool(ad_cluster["all_online"]),
            "cluster_status": ad_cluster["cluster_status"],
            "online_count": int(ad_cluster["online_count"]),
            "total_count": int(ad_cluster["total_count"]),
            "latency_ms": int(active_ad_node.get("latency_ms") or 0),
            "message": ad_cluster["summary_message"],
            "base_url": active_ad_node.get("url") or "http://172.18.0.1:3100",
            "servers": ad_cluster["servers"],
        },
        "sap_b1": {
            "is_online": bool(sap_health.is_online),
            "latency_ms": sap_health.latency_ms,
            "message": sap_health.message,
            "base_url": sap_connector.base_url,
            "company_db": sap_connector.company_db or None,
            "monitor_enabled": sap_monitor_enabled,
        },
        "connected_apps": {
            "total": len(apps),
            "online": len(online_apps),
            "offline": len(apps) - len(online_apps)
        }
    }

_MIGRATED_RE = re.compile(r"auto-migrated to (-?\d+)")


def _parse_chat_target(raw_chat_id: str) -> Tuple[str, Optional[int]]:
    """Parse Telegram chat_id with optional Forum Topic thread_id (e.g. '-100123456:12' or '-100123456/12')."""
    raw = str(raw_chat_id or "").strip()
    if not raw:
        return "", None
    for sep in (":", "/"):
        if sep in raw:
            base, tail = raw.rsplit(sep, 1)
            base_clean = base.strip()
            tail_clean = tail.strip()
            if base_clean and tail_clean.isdigit() and int(tail_clean) > 0:
                return base_clean, int(tail_clean)
    return raw, None


def _split_chat_ids(raw: str) -> List[str]:
    """Split comma/semicolon/newline-separated Telegram chat IDs while preserving order and uniqueness."""
    if not raw:
        return []
    parts = re.split(r"[,;\n]+", str(raw))
    out: List[str] = []
    for p in parts:
        clean = p.strip()
        if clean and clean not in out:
            out.append(clean)
    return out


def _extract_migrated_chat_id(msg: str) -> Optional[str]:
    m = _MIGRATED_RE.search(msg or "")
    return m.group(1) if m else None


def _apply_auto_migrated_chat_id(db: Session, old_target: str, new_base_id: str) -> None:
    """Persist Telegram Supergroup migrated chat_id (-100...) into health_monitor_schedule.chat_id."""
    from sqlalchemy.orm.attributes import flag_modified

    old_base, old_thread = _parse_chat_target(old_target)
    if not old_base or not new_base_id or old_base == new_base_id:
        return
    new_target = f"{new_base_id}:{old_thread}" if old_thread else new_base_id
    setting = db.query(SystemSetting).filter_by(setting_key="health_monitor_schedule").first()
    if not setting or not isinstance(setting.setting_value, dict):
        return
    val = dict(setting.setting_value)
    raw_ids = _split_chat_ids(val.get("chat_id", ""))
    updated = False
    new_ids: List[str] = []
    for item in raw_ids:
        if item == old_target or _parse_chat_target(item)[0] == old_base:
            if new_target not in new_ids:
                new_ids.append(new_target)
            updated = True
        elif item not in new_ids:
            new_ids.append(item)
    if updated:
        val["chat_id"] = ", ".join(new_ids)
        setting.setting_value = val
        flag_modified(setting, "setting_value")
        db.commit()
        logger.info("Auto-migrated Telegram chat_id from '%s' to '%s'", old_target, new_target)


async def send_telegram_message(bot_token: str, chat_id: str, text: str, parse_mode: str = "HTML") -> Tuple[bool, str]:
    """Send message via Telegram Bot API with Forum Topic (thread_id) and Supergroup auto-migration retry."""
    target_chat_id, thread_id = _parse_chat_target(chat_id)
    if not bot_token or not target_chat_id:
        return False, "Bot token or Chat ID is missing"

    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload: Dict[str, Any] = {
        "chat_id": target_chat_id,
        "text": text,
        "parse_mode": parse_mode,
        "disable_web_page_preview": True,
    }
    if thread_id is not None:
        payload["message_thread_id"] = thread_id

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            res = await client.post(url, json=payload)
            if res.status_code == 200:
                return True, "Success"

            data = {}
            try:
                data = res.json() if res.text else {}
            except Exception:
                data = {}

            migrated_id = (data.get("parameters") or {}).get("migrate_to_chat_id")
            if res.status_code == 400 and migrated_id is not None:
                migrated_str = str(migrated_id)
                retry_payload = dict(payload)
                retry_payload["chat_id"] = migrated_str
                retry_res = await client.post(url, json=retry_payload)
                if retry_res.status_code == 200:
                    return True, f"Success (auto-migrated to {migrated_str})"
                try:
                    retry_data = retry_res.json() if retry_res.text else {}
                except Exception:
                    retry_data = {}
                retry_err = retry_data.get("description", (retry_res.text or "")[:150])
                return False, f"Telegram API Error after migrate to {migrated_str} (HTTP {retry_res.status_code}): {retry_err}"

            err = data.get("description", (res.text or "")[:150])
            return False, f"Telegram API Error (HTTP {res.status_code}): {err}"
    except Exception as exc:
        return False, f"HTTP request failed: {str(exc)}"

async def send_health_report(
    db: Session,
    triggered_by: str = "MANUAL_TEST",
    custom_bot_token: Optional[str] = None,
    custom_chat_id: Optional[str] = None
) -> Dict[str, Any]:
    """Run health check and send formatted alert to configured Telegram chat/admins."""
    config = get_health_monitor_config(db)
    bot_token = (custom_bot_token or config.get("bot_token") or getattr(settings, "TELEGRAM_BOT_TOKEN", "")).strip()
    primary_chat_id = (custom_chat_id or config.get("chat_id") or getattr(settings, "TELEGRAM_CHAT_ID", "")).strip()

    health = await check_full_system_health(db)
    now_str = health["timestamp_bkk"]

    # Build recipients list (supports comma-separated group/channel IDs + optional :thread_id)
    recipients: List[str] = _split_chat_ids(primary_chat_id)

    # Add AdminUsers with telegram_id if enabled and not already included
    if config.get("notify_admins_enabled", True):
        for tid in _get_active_admin_telegram_ids(db):
            if tid not in recipients:
                recipients.append(tid)

    # Dispatch hybrid PWA Web Push to Admin devices regardless of Telegram bot config
    if not bot_token:
        return {
            "success": False,
            "error": "Telegram Bot Token ยังไม่ได้กำหนด โปรดระบุในหน้าตั้งค่า",
            "health": health,
            "recipients_count": 0
        }

    if not recipients:
        return {
            "success": False,
            "error": "ไม่พบ Telegram Chat ID หรือ Telegram ID ของผู้รับ โปรดระบุอย่างน้อย 1 รายการ",
            "health": health,
            "recipients_count": 0
        }

    # Format Status Emojis & Titles
    overall_status_emoji = "🟢" if health["all_healthy"] else "🔴"
    overall_status_text = "ทุกระบบทำงานปกติ (ALL SYSTEMS HEALTHY)" if health["all_healthy"] else "พบความผิดปกติ กรุณาตรวจสอบ (ATTENTION REQUIRED)"

    ad_info = health.get("ad_sync_agent", {})
    ad_servers = ad_info.get("servers") or []
    ad_online_cnt = int(ad_info.get("online_count", 1 if ad_info.get("is_online") else 0))
    ad_total_cnt = int(ad_info.get("total_count", len(ad_servers) or 1))
    ad_cluster_status = ad_info.get("cluster_status") or ("ONLINE" if ad_info.get("is_online") else "OFFLINE")
    if ad_cluster_status == "ONLINE":
        ad_status_emoji = "🟢"
        ad_status_text = f"ONLINE ({ad_online_cnt}/{ad_total_cnt})"
    elif ad_cluster_status == "DEGRADED":
        ad_status_emoji = "🟡"
        ad_status_text = f"DEGRADED ({ad_online_cnt}/{ad_total_cnt} • ทำงานผ่าน Failover)"
    else:
        ad_status_emoji = "🔴"
        ad_status_text = f"OFFLINE (0/{ad_total_cnt})"

    if ad_servers:
        ad_lines = []
        for idx, srv in enumerate(ad_servers):
            s_emoji = "🟢" if srv.get("is_online") else "🔴"
            s_status = "ONLINE" if srv.get("is_online") else "OFFLINE"
            s_label = html.escape(str(srv.get("short_label") or f"AD{idx + 1}"))
            s_role = html.escape(str(srv.get("role_label") or ("PRIMARY" if idx == 0 else f"FAILOVER #{idx}")))
            s_url = html.escape(str(srv.get("url") or "-"))
            s_lat = srv.get("latency_ms", 0)
            s_line = f"• {s_emoji} <b>#{idx + 1} {s_role} ({s_label}):</b> <b>{s_status}</b> — <code>{s_url}</code> ({s_lat} ms)"
            if not srv.get("is_online") and srv.get("message"):
                s_line += f"\n   ↳ <i>{html.escape(str(srv.get('message')))}</i>"
            ad_lines.append(s_line)
        ad_servers_block = "\n".join(ad_lines)
    else:
        ad_msg = html.escape(str(ad_info.get("message") or "-"))
        ad_servers_block = (
            f"• Gateway Host: <code>{html.escape(str(ad_info.get('base_url') or '-'))}</code>\n"
            f"• Latency: <b>{ad_info.get('latency_ms', 0)} ms</b>\n"
            f"• รายละเอียด: <i>{ad_msg}</i>"
        )

    sap_info = health.get("sap_b1", {})
    sap_is_online = bool(sap_info.get("is_online", False))
    sap_status_emoji = "🟢" if sap_is_online else "🔴"
    sap_status_text = "ONLINE (ปกติ)" if sap_is_online else "OFFLINE (ขัดข้อง/ติดต่อไม่ได้)"
    sap_msg = html.escape(str(sap_info.get("message") or "-"))
    sap_base_url = html.escape(str(sap_info.get("base_url") or "https://sapb1.waapps.net"))
    sap_latency = sap_info.get("latency_ms", 0)

    db_status_emoji = "🟢" if health["database"]["is_connected"] else "🔴"
    db_status_text = f"CONNECTED ({health['database']['latency_ms']} ms)" if health["database"]["is_connected"] else "DISCONNECTED"

    # Construct HTML message
    message = (
        f"{overall_status_emoji} <b>[CIAM] System Health, AD Cluster &amp; SAP B1 Report</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🏢 <b>องค์กร:</b> Window Asia Public Company Limited\n"
        f"⏰ <b>เวลาตรวจสอบ:</b> {now_str} (Asia/Bangkok)\n"
        f"⚙️ <b>การทำงาน:</b> {html.escape(str(triggered_by))}\n"
        f"📊 <b>สถานะรวม:</b> <b>{overall_status_text}</b>\n\n"
        f"<b>1. Central IAM Core Engine</b>\n"
        f"• สถานะระบบ: 🟢 OPERATIONAL\n"
        f"• ฐานข้อมูล: {db_status_emoji} {db_status_text}\n\n"
        f"<b>2. AD Sync Agent Multi-VPN Cluster</b>\n"
        f"• สถานะคลัสเตอร์: {ad_status_emoji} <b>{ad_status_text}</b>\n"
        f"{ad_servers_block}\n\n"
        f"<b>3. SAP Business One (ERP Service Layer)</b>\n"
        f"• สถานะ: {sap_status_emoji} <b>{sap_status_text}</b>\n"
        f"• Service Layer: <code>{sap_base_url}</code>\n"
        f"• Latency: <b>{sap_latency} ms</b>\n"
        f"• รายละเอียด: <i>{sap_msg}</i>\n\n"
        f"<b>4. ระบบลูกที่เชื่อมต่อ (Connected Applications)</b>\n"
        f"• ออนไลน์: <b>{health['connected_apps']['online']} / {health['connected_apps']['total']}</b> ระบบ\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"<i>รายงานอัตโนมัติโดย Central IAM Governance Engine</i>"
    )

    success_deliveries = 0
    delivery_errors: List[str] = []
    deliveries: List[Dict[str, Any]] = []

    for r_id in recipients:
        ok, msg = await send_telegram_message(bot_token, r_id, message, parse_mode="HTML")
        migrated_id = _extract_migrated_chat_id(msg)
        if ok and migrated_id and not custom_chat_id:
            _apply_auto_migrated_chat_id(db, r_id, migrated_id)
        deliveries.append({
            "chat_id": r_id,
            "success": bool(ok),
            "message": msg,
            "migrated_to": migrated_id,
        })
        if ok:
            success_deliveries += 1
        else:
            delivery_errors.append(f"{r_id}: {msg}")

    if success_deliveries == len(recipients) and len(recipients) > 0:
        audit_status = "SUCCESS"
    elif success_deliveries > 0:
        audit_status = "PARTIAL_FAILED"
    else:
        audit_status = "FAILED"

    # Update system_settings last run
    setting = db.query(SystemSetting).filter_by(setting_key="health_monitor_schedule").first()
    summary_msg = f"ส่งแจ้งเตือนสำเร็จ {success_deliveries}/{len(recipients)} ช่องทาง ({overall_status_text})"
    if setting:
        val = dict(setting.setting_value) if setting.setting_value else {}
        val["last_run_at"] = get_bangkok_now().isoformat()
        val["last_status"] = audit_status
        val["last_summary"] = summary_msg
        val["last_error"] = "; ".join(delivery_errors) if delivery_errors else None
        setting.setting_value = val
        from sqlalchemy.orm.attributes import flag_modified
        flag_modified(setting, "setting_value")
        db.commit()

    # Record Audit Log with per-channel delivery breakdown so Group/DM errors are visible on expand
    db.add(IamAuditLog(
        actor_username="System-HealthMonitor",
        action_type="TELEGRAM_HEALTH_ALERT",
        target_username="TELEGRAM_ADMINS",
        affected_app_code="AD_SAP_CIAM",
        execution_mode=triggered_by,
        ip_address="127.0.0.1 (SYSTEM)",
        reason=summary_msg,
        status=audit_status,
        details=json.dumps({
            "recipients_count": len(recipients),
            "success_deliveries": success_deliveries,
            "failed_deliveries": len(delivery_errors),
            "deliveries": deliveries,
            "errors": delivery_errors,
        }, ensure_ascii=False),
    ))
    db.commit()

    # Also dispatch hybrid PWA Web Push to Admin devices (best-effort)
    try:
        from app.services.web_push_service import dispatch_admin_web_push

        wp_title = (
            "🟢 Central IAM Health: ทุกระบบปกติ"
            if health["all_healthy"]
            else "🔴 Central IAM Health: พบความผิดปกติ"
        )
        wp_body = (
            f"AD: {ad_online_cnt}/{ad_total_cnt} ONLINE | "
            f"SAP B1: {'ONLINE' if sap_is_online else 'OFFLINE'} | "
            f"Spokes: {health['connected_apps']['online']}/{health['connected_apps']['total']}"
        )
        await dispatch_admin_web_push(
            db=db,
            title=wp_title,
            body=wp_body,
            url="/settings",
            category="HEALTH_REPORT",
            severity="success" if health["all_healthy"] else "critical",
            urgency="high",
            persist_inbox=True,
            event_flag="notify_on_health_report",
        )
    except Exception as wp_err:
        logger.debug("Web Push health report dispatch skipped: %s", wp_err)

    return {
        "success": success_deliveries > 0,
        "partial_failed": 0 < success_deliveries < len(recipients),
        "summary": summary_msg,
        "health": health,
        "recipients_count": len(recipients),
        "success_deliveries": success_deliveries,
        "deliveries": deliveries,
        "errors": delivery_errors,
        "timestamp": now_str
    }


# =========================================================
# Real-Time AD Sync Agent Status Monitoring & Hourly Alerts
# =========================================================

DEFAULT_AD_MONITOR: Dict[str, Any] = {
    "current_status": "ONLINE",
    "is_online": True,
    "offline_since": None,
    "last_notified_at": None,
    "total_offline_alerts_sent": 0,
    "last_check_at": None,
    "last_latency_ms": 0,
    "last_message": "พร้อมใช้งาน",
    "check_interval_seconds": 60,  # ค่าเริ่มต้น 1 นาที (60 วินาที) สามารถตั้งค่าได้โดย Admin
}

def format_duration(seconds: float) -> str:
    """Format elapsed seconds into readable Thai string (e.g., '1 ชั่วโมง 15 นาที')."""
    secs = int(max(0, seconds))
    days = secs // 86400
    hours = (secs % 86400) // 3600
    minutes = (secs % 3600) // 60
    parts = []
    if days > 0:
        parts.append(f"{days} วัน")
    if hours > 0:
        parts.append(f"{hours} ชั่วโมง")
    if minutes > 0 or not parts:
        parts.append(f"{minutes} นาที")
    return " ".join(parts)

def get_ad_monitor_status(db: Session) -> Dict[str, Any]:
    """Retrieve current AD Sync Agent monitor state."""
    setting = db.query(SystemSetting).filter_by(setting_key="ad_status_monitor").first()
    if not setting or not setting.setting_value:
        return DEFAULT_AD_MONITOR.copy()
    return {**DEFAULT_AD_MONITOR, **setting.setting_value}

def save_ad_monitor_config(db: Session, update_data: Dict[str, Any]) -> Dict[str, Any]:
    """Save configurable AD Monitor settings (such as check_interval_seconds)."""
    from sqlalchemy.orm.attributes import flag_modified
    setting = db.query(SystemSetting).filter_by(setting_key="ad_status_monitor").first()
    if not setting:
        state = DEFAULT_AD_MONITOR.copy()
        setting = SystemSetting(
            setting_key="ad_status_monitor",
            setting_value=state,
            description="Real-time Active Directory status monitor and hourly alert tracker"
        )
        db.add(setting)
    else:
        state = {**DEFAULT_AD_MONITOR, **(setting.setting_value or {})}

    if "check_interval_seconds" in update_data and update_data["check_interval_seconds"] is not None:
        try:
            val = int(update_data["check_interval_seconds"])
            if 15 <= val <= 3600:
                state["check_interval_seconds"] = val
        except (ValueError, TypeError):
            pass

    setting.setting_value = dict(state)
    flag_modified(setting, "setting_value")
    db.commit()
    db.refresh(setting)
    return get_ad_monitor_status(db)

async def send_ad_status_alert(
    db: Session,
    alert_type: str,  # "OFFLINE_IMMEDIATE", "OFFLINE_REMINDER", "ONLINE_RECOVERED"
    ad_health_message: str = "",
    ad_base_url: str = "http://172.18.0.1:3100",
    latency_ms: int = 0,
    downtime_str: str = "",
    total_alerts_sent: int = 1,
    custom_bot_token: Optional[str] = None,
    custom_chat_id: Optional[str] = None,
    server_name: Optional[str] = None,
    server_role: Optional[str] = None,
    cluster_online_count: Optional[int] = None,
    cluster_total_count: Optional[int] = None,
) -> Tuple[bool, str, int]:
    """Send dedicated Telegram alert for AD Sync Agent / VPN Gateway status changes and hourly reminders."""
    config = get_health_monitor_config(db)
    bot_token = (custom_bot_token or config.get("bot_token") or getattr(settings, "TELEGRAM_BOT_TOKEN", "")).strip()
    primary_chat_id = (custom_chat_id or config.get("chat_id") or getattr(settings, "TELEGRAM_CHAT_ID", "")).strip()

    recipients: List[str] = _split_chat_ids(primary_chat_id)

    if config.get("notify_admins_enabled", True):
        for tid in _get_active_admin_telegram_ids(db):
            if tid not in recipients:
                recipients.append(tid)

    node_display = (
        f"{server_role} — {server_name}"
        if (server_role and server_name)
        else (server_name or server_role or "AD Sync Agent")
    )
    resilience_note = ""
    if cluster_total_count is not None and cluster_online_count is not None:
        if cluster_online_count == 0:
            resilience_note = f"🚨 ทุกช่องทาง AD Gateway ขัดข้องทั้งหมด (0/{cluster_total_count} ออนไลน์)!"
        elif cluster_total_count > 1 and cluster_online_count < cluster_total_count:
            resilience_note = f"⚡ ระบบยังล็อกอินได้ผ่านช่องทางสำรอง ({cluster_online_count}/{cluster_total_count} ออนไลน์)"
        elif cluster_total_count > 1 and cluster_online_count == cluster_total_count:
            resilience_note = f"✅ ทุกช่องทาง AD Gateway ออนไลน์ครบแล้ว ({cluster_online_count}/{cluster_total_count})"

    safe_node_display = html.escape(node_display)
    safe_base_url = html.escape(str(ad_base_url))
    safe_msg = html.escape(str(ad_health_message or ""))

    # Dispatch hybrid PWA Web Push to Admin devices regardless of Telegram bot config
    try:
        from app.services.web_push_service import dispatch_admin_web_push

        if alert_type == "OFFLINE_IMMEDIATE":
            wp_title = f"🚨 {node_display} หลุดการเชื่อมต่อ (OFFLINE)"
            wp_body = f"{ad_base_url}: {ad_health_message or 'Unreachable'}"
            if resilience_note:
                wp_body = f"{wp_body} • {resilience_note}"
            wp_sev = "critical"
        elif alert_type == "OFFLINE_REMINDER":
            wp_title = f"⚠️ {node_display} ยังคง OFFLINE (รอบที่ {total_alerts_sent})"
            wp_body = f"ขัดข้องต่อเนื่องแล้ว {downtime_str} • {ad_base_url}"
            if resilience_note:
                wp_body = f"{wp_body} • {resilience_note}"
            wp_sev = "warning"
        elif alert_type == "ONLINE_RECOVERED":
            wp_title = f"✅ {node_display} กลับมา ONLINE แล้ว"
            wp_body = f"กู้คืนสำเร็จ (รวมเวลาขัดข้อง {downtime_str}, Latency {latency_ms}ms)"
            if resilience_note:
                wp_body = f"{wp_body} • {resilience_note}"
            wp_sev = "success"
        else:
            wp_title = f"ℹ️ ทดสอบแจ้งเตือน {node_display} ({alert_type})"
            wp_body = f"ทดสอบการแจ้งเตือนสถานะ {node_display} ({ad_base_url})"
            wp_sev = "info"

        await dispatch_admin_web_push(
            db=db,
            title=wp_title,
            body=wp_body,
            url="/settings",
            category="AD_ALERT",
            severity=wp_sev,
            urgency="high",
            persist_inbox=True,
            event_flag="notify_on_ad_alert",
        )
    except Exception as wp_err:
        logger.debug("Web Push AD alert dispatch skipped: %s", wp_err)

    if not bot_token:
        return False, "Bot token missing", 0
    if not recipients:
        return False, "No recipient chat IDs configured", 0

    now_str = get_bangkok_now().strftime("%d/%m/%Y %H:%M:%S")
    resilience_html_line = f"\n🛡️ <b>สถานะ Failover:</b> {html.escape(resilience_note)}" if resilience_note else ""

    if alert_type == "OFFLINE_IMMEDIATE":
        title = f"🚨 <b>[CIAM ALERT] {safe_node_display} หลุดการเชื่อมต่อ (OFFLINE)</b>"
        body = (
            f"{title}\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"🏢 <b>องค์กร:</b> Window Asia Public Company Limited\n"
            f"⏰ <b>เวลาตรวจพบ:</b> {now_str} (Asia/Bangkok)\n"
            f"🖥️ <b>โหนด/ช่องทาง:</b> <b>{safe_node_display}</b>\n"
            f"🔌 <b>สถานะ:</b> 🔴 <b>OFFLINE (ตัดการเชื่อมต่อทันที)</b>\n"
            f"🌐 <b>Gateway Host:</b> <code>{safe_base_url}</code>\n"
            f"⚠️ <b>สาเหตุ/ข้อผิดพลาด:</b> <i>{safe_msg or 'ไม่สามารถเชื่อมต่อ AD Proxy ได้'}</i>"
            f"{resilience_html_line}\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"📢 <b>หมายเหตุระบบ:</b> Central IAM จะส่งการแจ้งเตือนเตือนซ้ำทุกๆ 1 ชั่วโมง จนกว่าโหนดนี้จะกลับมา ONLINE"
        )
    elif alert_type == "OFFLINE_REMINDER":
        title = f"⚠️ <b>[CIAM REMINDER] {safe_node_display} ยังคง OFFLINE (เตือนรอบที่ {total_alerts_sent})</b>"
        body = (
            f"{title}\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"🏢 <b>องค์กร:</b> Window Asia Public Company Limited\n"
            f"⏰ <b>เวลาแจ้งเตือน:</b> {now_str} (Asia/Bangkok)\n"
            f"🖥️ <b>โหนด/ช่องทาง:</b> <b>{safe_node_display}</b>\n"
            f"⏱️ <b>ขัดข้องต่อเนื่องแล้ว:</b> <b>{downtime_str}</b>\n"
            f"🔌 <b>สถานะ:</b> 🔴 <b>OFFLINE (ยังไม่สามารถติดต่อได้)</b>\n"
            f"🌐 <b>Gateway Host:</b> <code>{safe_base_url}</code>\n"
            f"⚠️ <b>ข้อความล่าสุด:</b> <i>{safe_msg or 'Unreachable'}</i>"
            f"{resilience_html_line}\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"📢 <i>ระบบจะยังคงแจ้งเตือนทุก 1 ชั่วโมง จนกว่าโหนดนี้จะกลับมาเชื่อมต่อได้ตามปกติ</i>"
        )
    elif alert_type == "ONLINE_RECOVERED":
        title = f"✅ <b>[CIAM RECOVERY] {safe_node_display} กลับมา ONLINE ปกติแล้ว</b>"
        body = (
            f"{title}\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"🏢 <b>องค์กร:</b> Window Asia Public Company Limited\n"
            f"⏰ <b>เวลากู้คืนสำเร็จ:</b> {now_str} (Asia/Bangkok)\n"
            f"🖥️ <b>โหนด/ช่องทาง:</b> <b>{safe_node_display}</b>\n"
            f"⏱️ <b>รวมระยะเวลาที่ขัดข้อง:</b> <b>{downtime_str}</b>\n"
            f"🔌 <b>สถานะปัจจุบัน:</b> 🟢 <b>ONLINE (เชื่อมต่อสำเร็จ)</b>\n"
            f"⚡ <b>Latency:</b> <b>{latency_ms} ms</b>\n"
            f"🌐 <b>Gateway Host:</b> <code>{safe_base_url}</code>"
            f"{resilience_html_line}\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"👍 <i>โหนดนี้กลับสู่สภาวะปกติแล้ว</i>"
        )
    else:
        title = f"ℹ️ <b>[CIAM] การทดสอบระบบแจ้งเตือน {safe_node_display} ({html.escape(alert_type)})</b>"
        body = f"{title}\n⏰ <b>เวลา:</b> {now_str}\n<i>ทดสอบการส่งสัญญาณแจ้งเตือนระบบ AD สำเร็จ</i>"

    success_deliveries = 0
    delivery_errors: List[str] = []
    deliveries: List[Dict[str, Any]] = []
    for r_id in recipients:
        ok, msg = await send_telegram_message(bot_token, r_id, body, parse_mode="HTML")
        migrated_id = _extract_migrated_chat_id(msg)
        if ok and migrated_id and not custom_chat_id:
            _apply_auto_migrated_chat_id(db, r_id, migrated_id)
        deliveries.append({
            "chat_id": r_id,
            "success": bool(ok),
            "message": msg,
            "migrated_to": migrated_id,
        })
        if ok:
            success_deliveries += 1
        else:
            delivery_errors.append(f"{r_id}: {msg}")

    if success_deliveries == len(recipients) and len(recipients) > 0:
        audit_status = "SUCCESS"
    elif success_deliveries > 0:
        audit_status = "PARTIAL_FAILED"
    else:
        audit_status = "FAILED"

    # Record Audit Log with per-channel delivery breakdown
    db.add(IamAuditLog(
        actor_username="System-AdMonitor",
        action_type=f"TELEGRAM_AD_{alert_type}",
        target_username="TELEGRAM_ADMINS",
        affected_app_code="AD",
        execution_mode="REALTIME_MONITOR",
        ip_address="127.0.0.1 (SYSTEM)",
        reason=f"ส่งแจ้งเตือนสถานะ {node_display} ({alert_type}) สำเร็จ {success_deliveries}/{len(recipients)} ช่องทาง",
        status=audit_status,
        details=json.dumps({
            "recipients_count": len(recipients),
            "success_deliveries": success_deliveries,
            "failed_deliveries": len(delivery_errors),
            "deliveries": deliveries,
            "errors": delivery_errors,
        }, ensure_ascii=False),
    ))
    db.commit()

    return success_deliveries > 0, f"Delivered to {success_deliveries}/{len(recipients)}", success_deliveries

async def check_and_notify_ad_status(db: Session, force_check: bool = False) -> Dict[str, Any]:
    """
    Core Real-Time Multi-VPN AD Monitor Engine:
    - Concurrently probes EVERY enabled AD Gateway / VPN node in the cluster
    - Tracks per-node state machines independently (OFFLINE_IMMEDIATE, OFFLINE_REMINDER every 1h, ONLINE_RECOVERED)
    - Reports aggregate cluster status: ONLINE (all up), DEGRADED (failover active), OFFLINE (all down)
    - Persists state in SystemSetting: 'ad_status_monitor'
    """
    from sqlalchemy.orm.attributes import flag_modified
    now_bkk = get_bangkok_now()
    now_iso = now_bkk.isoformat()

    setting = db.query(SystemSetting).filter_by(setting_key="ad_status_monitor").first()
    if not setting:
        state = DEFAULT_AD_MONITOR.copy()
        setting = SystemSetting(
            setting_key="ad_status_monitor",
            setting_value=state,
            description="Real-time Active Directory status monitor and hourly alert tracker"
        )
        db.add(setting)
        db.commit()
        db.refresh(setting)
    else:
        state = {**DEFAULT_AD_MONITOR, **(setting.setting_value or {})}

    # Check if configured interval has elapsed (unless forced check)
    check_interval = int(state.get("check_interval_seconds", 60))
    last_check_iso = state.get("last_check_at")
    if not force_check and last_check_iso:
        try:
            last_check_dt = datetime.fromisoformat(last_check_iso).astimezone(BANGKOK_TZ)
            elapsed_since_last_check = (now_bkk - last_check_dt).total_seconds()
            if elapsed_since_last_check < (check_interval - 2):
                return {
                    "status": state.get("current_status", "ONLINE"),
                    "is_online": state.get("is_online", True),
                    "all_online": state.get("all_online", state.get("is_online", True)),
                    "online_count": state.get("online_count", 1 if state.get("is_online", True) else 0),
                    "total_count": state.get("total_count", 1),
                    "alert_sent": False,
                    "alert_type": None,
                    "node_alerts": [],
                    "skipped": True,
                    "state": state,
                }
        except Exception:
            pass

    ad_cluster = await probe_ad_gateway_cluster(db)
    nodes = ad_cluster["servers"]
    online_count = int(ad_cluster["online_count"])
    total_count = int(ad_cluster["total_count"])

    prev_servers_state = dict(state.get("servers") or {})
    new_servers_state: Dict[str, Dict[str, Any]] = {}
    servers_list: List[Dict[str, Any]] = []
    node_alerts: List[Dict[str, Any]] = []

    for node in nodes:
        node_id = str(node.get("id") or node.get("url"))
        node_online = bool(node.get("is_online"))
        existing_node = prev_servers_state.get(node_id)
        if existing_node and isinstance(existing_node, dict):
            n_state = dict(existing_node)
        elif len(nodes) == 1:
            n_state = {
                "current_status": state.get("current_status", "ONLINE"),
                "is_online": bool(state.get("is_online", True)),
                "offline_since": state.get("offline_since"),
                "last_notified_at": state.get("last_notified_at"),
                "total_offline_alerts_sent": int(state.get("total_offline_alerts_sent", 0)),
            }
        else:
            n_state = {
                "current_status": "ONLINE",
                "is_online": True,
                "offline_since": None,
                "last_notified_at": None,
                "total_offline_alerts_sent": 0,
            }

        # Backward compatibility: single-node tests may edit top-level last_notified_at directly in DB
        if (
            len(nodes) == 1
            and state.get("last_notified_at")
            and state.get("last_notified_at") != n_state.get("last_notified_at")
        ):
            n_state["last_notified_at"] = state.get("last_notified_at")

        prev_n_status = n_state.get("current_status", "ONLINE")
        prev_n_offline_since = n_state.get("offline_since")
        prev_n_last_notified = n_state.get("last_notified_at")
        n_total_alerts = int(n_state.get("total_offline_alerts_sent", 0))
        node_role_display = f"{node.get('role_label', 'NODE')} ({node.get('short_label', 'AD')})"
        node_alert_type: Optional[str] = None

        if not node_online:
            if prev_n_status != "OFFLINE":
                n_state["current_status"] = "OFFLINE"
                n_state["is_online"] = False
                n_state["offline_since"] = now_iso
                n_state["last_notified_at"] = now_iso
                n_state["total_offline_alerts_sent"] = 1
                node_alert_type = "OFFLINE_IMMEDIATE"

                logger.warning("AD node %s (%s) transitioned to OFFLINE! Sending immediate alert...", node_role_display, node.get("url"))
                await send_ad_status_alert(
                    db=db,
                    alert_type="OFFLINE_IMMEDIATE",
                    ad_health_message=node.get("message") or "",
                    ad_base_url=node.get("url") or "http://172.18.0.1:3100",
                    latency_ms=int(node.get("latency_ms") or 0),
                    downtime_str="เพิ่งเริ่มขัดข้อง",
                    total_alerts_sent=1,
                    server_name=node.get("name"),
                    server_role=node_role_display,
                    cluster_online_count=online_count,
                    cluster_total_count=total_count,
                )
            else:
                should_remind = False
                if prev_n_last_notified:
                    try:
                        last_notified_dt = datetime.fromisoformat(prev_n_last_notified).astimezone(BANGKOK_TZ)
                        if (now_bkk - last_notified_dt).total_seconds() >= 3600:
                            should_remind = True
                    except Exception:
                        should_remind = True
                else:
                    should_remind = True

                if should_remind:
                    n_total_alerts += 1
                    n_state["last_notified_at"] = now_iso
                    n_state["total_offline_alerts_sent"] = n_total_alerts
                    node_alert_type = "OFFLINE_REMINDER"

                    downtime_secs = 0.0
                    if prev_n_offline_since:
                        try:
                            off_dt = datetime.fromisoformat(prev_n_offline_since).astimezone(BANGKOK_TZ)
                            downtime_secs = (now_bkk - off_dt).total_seconds()
                        except Exception:
                            pass
                    downtime_str = format_duration(downtime_secs) if downtime_secs > 0 else "1 ชั่วโมง"

                    logger.warning("AD node %s remains OFFLINE (Round %d). Sending hourly reminder...", node_role_display, n_total_alerts)
                    await send_ad_status_alert(
                        db=db,
                        alert_type="OFFLINE_REMINDER",
                        ad_health_message=node.get("message") or "",
                        ad_base_url=node.get("url") or "http://172.18.0.1:3100",
                        latency_ms=int(node.get("latency_ms") or 0),
                        downtime_str=downtime_str,
                        total_alerts_sent=n_total_alerts,
                        server_name=node.get("name"),
                        server_role=node_role_display,
                        cluster_online_count=online_count,
                        cluster_total_count=total_count,
                    )
        else:
            if prev_n_status == "OFFLINE":
                downtime_secs = 0.0
                if prev_n_offline_since:
                    try:
                        off_dt = datetime.fromisoformat(prev_n_offline_since).astimezone(BANGKOK_TZ)
                        downtime_secs = (now_bkk - off_dt).total_seconds()
                    except Exception:
                        pass
                downtime_str = format_duration(downtime_secs) if downtime_secs > 0 else "ไม่เกิน 1 นาที"

                n_state["current_status"] = "ONLINE"
                n_state["is_online"] = True
                n_state["offline_since"] = None
                n_state["last_notified_at"] = now_iso
                n_state["total_offline_alerts_sent"] = 0
                node_alert_type = "ONLINE_RECOVERED"

                logger.info("AD node %s RECOVERED to ONLINE! Downtime: %s.", node_role_display, downtime_str)
                await send_ad_status_alert(
                    db=db,
                    alert_type="ONLINE_RECOVERED",
                    ad_health_message=node.get("message") or "",
                    ad_base_url=node.get("url") or "http://172.18.0.1:3100",
                    latency_ms=int(node.get("latency_ms") or 0),
                    downtime_str=downtime_str,
                    total_alerts_sent=0,
                    server_name=node.get("name"),
                    server_role=node_role_display,
                    cluster_online_count=online_count,
                    cluster_total_count=total_count,
                )
            else:
                n_state["current_status"] = "ONLINE"
                n_state["is_online"] = True

        n_state.update({
            "id": node_id,
            "name": node.get("name"),
            "short_label": node.get("short_label"),
            "role_label": node.get("role_label"),
            "priority": node.get("priority"),
            "is_primary": node.get("is_primary"),
            "url": node.get("url"),
            "channel_type": node.get("channel_type"),
            "last_check_at": now_iso,
            "last_latency_ms": int(node.get("latency_ms") or 0),
            "last_message": node.get("message") or "",
        })
        new_servers_state[node_id] = n_state
        servers_list.append(n_state)
        if node_alert_type:
            node_alerts.append({
                "id": node_id,
                "short_label": node.get("short_label"),
                "name": node.get("name"),
                "url": node.get("url"),
                "alert_type": node_alert_type,
            })

    offline_nodes = [ns for ns in servers_list if not ns.get("is_online")]
    state["servers"] = new_servers_state
    state["servers_list"] = servers_list
    state["current_status"] = ad_cluster["cluster_status"]
    state["is_online"] = bool(ad_cluster["any_online"])
    state["all_online"] = bool(ad_cluster["all_online"])
    state["online_count"] = online_count
    state["total_count"] = total_count
    state["last_check_at"] = now_iso
    state["last_latency_ms"] = int(ad_cluster["active_node"].get("latency_ms") or 0)
    state["last_message"] = ad_cluster["summary_message"]

    if offline_nodes:
        earliest_since = min(
            (ns["offline_since"] for ns in offline_nodes if ns.get("offline_since")),
            default=now_iso,
        )
        latest_notified = max(
            (ns["last_notified_at"] for ns in offline_nodes if ns.get("last_notified_at")),
            default=None,
        )
        state["offline_since"] = earliest_since
        state["last_notified_at"] = latest_notified
        state["total_offline_alerts_sent"] = max(int(ns.get("total_offline_alerts_sent", 0)) for ns in offline_nodes)
    else:
        state["offline_since"] = None
        state["total_offline_alerts_sent"] = 0
        if node_alerts:
            state["last_notified_at"] = now_iso

    setting.setting_value = dict(state)
    flag_modified(setting, "setting_value")
    db.commit()

    alert_sent = len(node_alerts) > 0
    alert_type = node_alerts[0]["alert_type"] if node_alerts else None

    return {
        "status": state["current_status"],
        "is_online": bool(ad_cluster["any_online"]),
        "all_online": bool(ad_cluster["all_online"]),
        "online_count": online_count,
        "total_count": total_count,
        "alert_sent": alert_sent,
        "alert_type": alert_type,
        "node_alerts": node_alerts,
        "state": state,
    }

async def trigger_test_ad_alert(
    db: Session,
    alert_type: str = "OFFLINE_IMMEDIATE",
    custom_bot_token: Optional[str] = None,
    custom_chat_id: Optional[str] = None
) -> Dict[str, Any]:
    """Manually test AD status alert format and delivery to Telegram."""
    cluster_cfg = get_ad_gateway_cluster_config(db)
    enabled_servers = [s for s in cluster_cfg.get("servers", []) if s.get("enabled")]
    primary_srv = enabled_servers[0] if enabled_servers else (cluster_cfg.get("servers") or [{}])[0]
    total_cnt = len(enabled_servers) or 1
    online_cnt = max(0, total_cnt - 1) if alert_type in ("OFFLINE_IMMEDIATE", "OFFLINE_REMINDER") else total_cnt
    ok, msg, count = await send_ad_status_alert(
        db=db,
        alert_type=alert_type,
        ad_health_message="[ทดสอบ] การจำลองสถานะการขัดข้อง AD Sync Agent",
        ad_base_url=primary_srv.get("url") or "http://172.18.0.1:3100",
        latency_ms=12,
        downtime_str="1 ชั่วโมง 0 นาที",
        total_alerts_sent=1,
        custom_bot_token=custom_bot_token,
        custom_chat_id=custom_chat_id,
        server_name=primary_srv.get("name") or "Primary AD Gateway",
        server_role="PRIMARY (AD1)",
        cluster_online_count=online_cnt,
        cluster_total_count=total_cnt,
    )
    return {
        "success": ok,
        "message": msg,
        "recipients_delivered": count,
        "alert_type": alert_type
    }


# =========================================================
# Real-Time SAP Business One Status Monitoring & Alerts
# =========================================================

DEFAULT_SAP_MONITOR: Dict[str, Any] = {
    "enabled": True,
    "current_status": "ONLINE",
    "is_online": True,
    "offline_since": None,
    "last_notified_at": None,
    "total_offline_alerts_sent": 0,
    "last_check_at": None,
    "last_latency_ms": 0,
    "last_message": "พร้อมใช้งาน",
    "check_interval_seconds": 300,  # ค่าเริ่มต้น 5 นาที (300 วินาที) ปรับแต่งได้ตามต้องการ
}


def get_sap_monitor_status(db: Session) -> Dict[str, Any]:
    """Retrieve current SAP Business One monitor state."""
    setting = db.query(SystemSetting).filter_by(setting_key="sap_status_monitor").first()
    if not setting or not setting.setting_value:
        return DEFAULT_SAP_MONITOR.copy()
    return {**DEFAULT_SAP_MONITOR, **setting.setting_value}


def save_sap_monitor_config(db: Session, update_data: Dict[str, Any]) -> Dict[str, Any]:
    """Save configurable SAP Monitor settings (enabled, check_interval_seconds)."""
    from sqlalchemy.orm.attributes import flag_modified
    setting = db.query(SystemSetting).filter_by(setting_key="sap_status_monitor").first()
    if not setting:
        state = DEFAULT_SAP_MONITOR.copy()
        setting = SystemSetting(
            setting_key="sap_status_monitor",
            setting_value=state,
            description="Real-time SAP Business One Service Layer status monitor and alerts"
        )
        db.add(setting)
    else:
        state = {**DEFAULT_SAP_MONITOR, **(setting.setting_value or {})}

    if "enabled" in update_data and update_data["enabled"] is not None:
        state["enabled"] = bool(update_data["enabled"])

    if "check_interval_seconds" in update_data and update_data["check_interval_seconds"] is not None:
        try:
            val = int(update_data["check_interval_seconds"])
            # Allow 15s to 3600s (e.g. 60s=1m, 300s=5m, 600s=10m, etc.)
            if 15 <= val <= 3600:
                state["check_interval_seconds"] = val
        except (ValueError, TypeError):
            pass

    setting.setting_value = dict(state)
    flag_modified(setting, "setting_value")
    db.commit()
    db.refresh(setting)
    return get_sap_monitor_status(db)


async def send_sap_status_alert(
    db: Session,
    alert_type: str,  # "OFFLINE_IMMEDIATE", "OFFLINE_REMINDER", "ONLINE_RECOVERED"
    sap_health_message: str = "",
    sap_base_url: str = "https://sapb1.waapps.net",
    latency_ms: int = 0,
    downtime_str: str = "",
    total_alerts_sent: int = 1,
    custom_bot_token: Optional[str] = None,
    custom_chat_id: Optional[str] = None
) -> Tuple[bool, str, int]:
    """Send dedicated Telegram alert for SAP B1 Service Layer status changes and hourly reminders."""
    config = get_health_monitor_config(db)
    bot_token = (custom_bot_token or config.get("bot_token") or getattr(settings, "TELEGRAM_BOT_TOKEN", "")).strip()
    primary_chat_id = (custom_chat_id or config.get("chat_id") or getattr(settings, "TELEGRAM_CHAT_ID", "")).strip()

    recipients: List[str] = _split_chat_ids(primary_chat_id)

    if config.get("notify_admins_enabled", True):
        for tid in _get_active_admin_telegram_ids(db):
            if tid not in recipients:
                recipients.append(tid)

    # Dispatch hybrid PWA Web Push to Admin devices regardless of Telegram bot config
    try:
        from app.services.web_push_service import dispatch_admin_web_push

        if alert_type == "OFFLINE_IMMEDIATE":
            wp_title = "🚨 SAP Business One (ERP) ขัดข้อง (OFFLINE)"
            wp_body = f"Service Layer {sap_base_url} ไม่ตอบสนอง: {sap_health_message or 'Unreachable'}"
            wp_sev = "critical"
        elif alert_type == "OFFLINE_REMINDER":
            wp_title = f"⚠️ SAP Business One ยังคง OFFLINE (รอบที่ {total_alerts_sent})"
            wp_body = f"ขัดข้องต่อเนื่องแล้ว {downtime_str} • {sap_base_url}"
            wp_sev = "warning"
        elif alert_type == "ONLINE_RECOVERED":
            wp_title = "✅ SAP Business One กลับมา ONLINE แล้ว"
            wp_body = f"กู้คืนสำเร็จ (รวมเวลาขัดข้อง {downtime_str}, Latency {latency_ms}ms)"
            wp_sev = "success"
        else:
            wp_title = f"ℹ️ ทดสอบแจ้งเตือน SAP Business One ({alert_type})"
            wp_body = f"ทดสอบการแจ้งเตือนสถานะ SAP B1 ({sap_base_url})"
            wp_sev = "info"

        await dispatch_admin_web_push(
            db=db,
            title=wp_title,
            body=wp_body,
            url="/settings",
            category="SAP_ALERT",
            severity=wp_sev,
            urgency="high",
            persist_inbox=True,
            event_flag="notify_on_sap_alert",
        )
    except Exception as wp_err:
        logger.debug("Web Push SAP B1 alert dispatch skipped: %s", wp_err)

    if not bot_token:
        return False, "Bot token missing", 0
    if not recipients:
        return False, "No recipient chat IDs configured", 0

    now_str = get_bangkok_now().strftime("%d/%m/%Y %H:%M:%S")

    if alert_type == "OFFLINE_IMMEDIATE":
        title = "🚨 <b>[CIAM CRITICAL] SAP Business One (ERP) ขัดข้อง (OFFLINE)</b>"
        body = (
            f"{title}\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"🏢 <b>องค์กร:</b> Window Asia Public Company Limited\n"
            f"⏰ <b>เวลาตรวจพบ:</b> {now_str} (Asia/Bangkok)\n"
            f"🔌 <b>สถานะ:</b> 🔴 <b>OFFLINE (ตรวจพบการขัดข้อง)</b>\n"
            f"🌐 <b>Service Layer:</b> <code>{sap_base_url}</code>\n"
            f"⚡ <b>Latency:</b> <b>{latency_ms} ms</b>\n"
            f"⚠️ <b>สาเหตุ/ข้อผิดพลาด:</b> <i>{sap_health_message or 'ไม่สามารถเชื่อมต่อ Service Layer ได้'}</i>\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"💡 <b>คำแนะนำสำหรับทีม IT/ERP:</b>\n"
            f"1. ตรวจสอบสถานะ Service Layer บนเซิร์ฟเวอร์ SAP (<code>systemctl status b1s</code>)\n"
            f"2. ตรวจสอบสถานะ Cloudflare Tunnel (<code>sapb1.waapps.net</code>)\n"
            f"3. ตรวจสอบการเชื่อมต่อเครือข่ายและพอร์ต 50000 / HTTPS\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"📢 <b>หมายเหตุระบบ:</b> Central IAM จะส่งการแจ้งเตือนเตือนซ้ำทุกๆ 1 ชั่วโมง จนกว่า SAP B1 จะกลับมา ONLINE"
        )
    elif alert_type == "OFFLINE_REMINDER":
        title = f"⚠️ <b>[CIAM REMINDER] SAP Business One (ERP) ยังคง OFFLINE (เตือนรอบที่ {total_alerts_sent})</b>"
        body = (
            f"{title}\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"🏢 <b>องค์กร:</b> Window Asia Public Company Limited\n"
            f"⏰ <b>เวลาแจ้งเตือน:</b> {now_str} (Asia/Bangkok)\n"
            f"⏱️ <b>ขัดข้องต่อเนื่องแล้ว:</b> <b>{downtime_str}</b>\n"
            f"🔌 <b>สถานะ:</b> 🔴 <b>OFFLINE (ยังไม่สามารถติดต่อได้)</b>\n"
            f"🌐 <b>Service Layer:</b> <code>{sap_base_url}</code>\n"
            f"⚠️ <b>ข้อความล่าสุด:</b> <i>{sap_health_message or 'Unreachable'}</i>\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"📢 <i>ระบบจะยังคงแจ้งเตือนทุก 1 ชั่วโมง จนกว่า SAP B1 จะกลับมาเชื่อมต่อได้ตามปกติ</i>"
        )
    elif alert_type == "ONLINE_RECOVERED":
        title = "✅ <b>[CIAM RECOVERY] SAP Business One (ERP) กลับมา ONLINE ปกติแล้ว</b>"
        body = (
            f"{title}\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"🏢 <b>องค์กร:</b> Window Asia Public Company Limited\n"
            f"⏰ <b>เวลากู้คืนสำเร็จ:</b> {now_str} (Asia/Bangkok)\n"
            f"⏱️ <b>รวมระยะเวลาที่ขัดข้อง:</b> <b>{downtime_str}</b>\n"
            f"🔌 <b>สถานะปัจจุบัน:</b> 🟢 <b>ONLINE (เชื่อมต่อสำเร็จ)</b>\n"
            f"⚡ <b>Latency:</b> <b>{latency_ms} ms</b>\n"
            f"🌐 <b>Service Layer:</b> <code>{sap_base_url}</code>\n"
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"👍 <i>ระบบกลับสู่สภาวะปกติ เซอร์วิส SAP B1 และการซิงก์ข้อมูลพร้อมใช้งานแล้ว</i>"
        )
    else:
        title = f"ℹ️ <b>[CIAM] การทดสอบระบบแจ้งเตือน SAP B1 ({alert_type})</b>"
        body = f"{title}\n⏰ <b>เวลา:</b> {now_str}\n<i>ทดสอบการส่งสัญญาณแจ้งเตือนระบบ SAP Business One สำเร็จ</i>"

    success_deliveries = 0
    delivery_errors: List[str] = []
    deliveries: List[Dict[str, Any]] = []
    for r_id in recipients:
        ok, msg = await send_telegram_message(bot_token, r_id, body, parse_mode="HTML")
        migrated_id = _extract_migrated_chat_id(msg)
        if ok and migrated_id and not custom_chat_id:
            _apply_auto_migrated_chat_id(db, r_id, migrated_id)
        deliveries.append({
            "chat_id": r_id,
            "success": bool(ok),
            "message": msg,
            "migrated_to": migrated_id,
        })
        if ok:
            success_deliveries += 1
        else:
            delivery_errors.append(f"{r_id}: {msg}")

    if success_deliveries == len(recipients) and len(recipients) > 0:
        audit_status = "SUCCESS"
    elif success_deliveries > 0:
        audit_status = "PARTIAL_FAILED"
    else:
        audit_status = "FAILED"

    # Record Audit Log with per-channel delivery breakdown
    db.add(IamAuditLog(
        actor_username="System-SapMonitor",
        action_type=f"TELEGRAM_SAP_{alert_type}",
        target_username="TELEGRAM_ADMINS",
        affected_app_code="sap_b1",
        execution_mode="REALTIME_MONITOR",
        ip_address="127.0.0.1 (SYSTEM)",
        reason=f"ส่งแจ้งเตือนสถานะ SAP B1 ({alert_type}) สำเร็จ {success_deliveries}/{len(recipients)} ช่องทาง",
        status=audit_status,
        details=json.dumps({
            "recipients_count": len(recipients),
            "success_deliveries": success_deliveries,
            "failed_deliveries": len(delivery_errors),
            "deliveries": deliveries,
            "errors": delivery_errors,
        }, ensure_ascii=False),
    ))
    db.commit()

    return success_deliveries > 0, f"Delivered to {success_deliveries}/{len(recipients)}", success_deliveries


async def check_and_notify_sap_status(db: Session, force_check: bool = False) -> Dict[str, Any]:
    """
    Core Real-Time SAP Business One Monitor Engine:
    - Probes SAP B1 Service Layer health via configured SapB1Connector
    - Anti-flapping: immediately retries once on failure before triggering OFFLINE alert
    - If status changes to OFF -> Immediately notify Telegram
    - If status remains OFF -> Remind every 1 hour (3600 seconds)
    - If status recovers to ON -> Immediately notify recovery with downtime summary
    - Configurable probe interval (default 300s = 5 minutes)
    - Persists state in SystemSetting: 'sap_status_monitor'
    """
    from sqlalchemy.orm.attributes import flag_modified

    now_bkk = get_bangkok_now()
    now_iso = now_bkk.isoformat()

    setting = db.query(SystemSetting).filter_by(setting_key="sap_status_monitor").first()
    if not setting:
        state = DEFAULT_SAP_MONITOR.copy()
        setting = SystemSetting(
            setting_key="sap_status_monitor",
            setting_value=state,
            description="Real-time SAP Business One Service Layer status monitor and alerts"
        )
        db.add(setting)
        db.commit()
        db.refresh(setting)
    else:
        state = {**DEFAULT_SAP_MONITOR, **(setting.setting_value or {})}

    # Check if monitor is enabled
    if not state.get("enabled", True):
        return {
            "status": state.get("current_status", "ONLINE"),
            "is_online": state.get("is_online", True),
            "alert_sent": False,
            "alert_type": None,
            "skipped": True,
            "reason": "Monitor is disabled",
            "state": state
        }

    # Check if configured interval has elapsed (unless forced check)
    check_interval = int(state.get("check_interval_seconds", 300))
    last_check_iso = state.get("last_check_at")
    if not force_check and last_check_iso:
        try:
            last_check_dt = datetime.fromisoformat(last_check_iso).astimezone(BANGKOK_TZ)
            elapsed_since_last_check = (now_bkk - last_check_dt).total_seconds()
            if elapsed_since_last_check < (check_interval - 2):
                return {
                    "status": state.get("current_status", "ONLINE"),
                    "is_online": state.get("is_online", True),
                    "alert_sent": False,
                    "alert_type": None,
                    "skipped": True,
                    "state": state
                }
        except Exception:
            pass

    # Instantiate connector from ConnectedApplication or default
    sap_connector, _ = _build_sap_b1_connector(db)

    sap_health = await sap_connector.health_check()
    is_online = bool(sap_health.is_online)

    prev_status = state.get("current_status", "ONLINE")
    prev_offline_since = state.get("offline_since")
    prev_last_notified = state.get("last_notified_at")
    total_alerts = int(state.get("total_offline_alerts_sent", 0))

    # Anti-Flapping check: If failed and transitioning from ONLINE, do an immediate retry after 2.5s
    if not is_online and prev_status != "OFFLINE":
        await asyncio.sleep(2.5)
        retry_health = await sap_connector.health_check()
        if retry_health.is_online:
            is_online = True
            sap_health = retry_health
            logger.info("SAP B1 initial probe failed but immediate retry succeeded (anti-flapping absorbed transient glitch)")

    alert_sent = False
    alert_type = None

    if not is_online:
        # Case 1: Just transitioned to OFFLINE
        if prev_status != "OFFLINE":
            state["current_status"] = "OFFLINE"
            state["is_online"] = False
            state["offline_since"] = now_iso
            state["last_notified_at"] = now_iso
            state["total_offline_alerts_sent"] = 1
            alert_type = "OFFLINE_IMMEDIATE"

            logger.warning("SAP B1 Service Layer transitioned to OFFLINE! Sending immediate Telegram alert...")
            await send_sap_status_alert(
                db=db,
                alert_type="OFFLINE_IMMEDIATE",
                sap_health_message=sap_health.message,
                sap_base_url=sap_connector.base_url,
                latency_ms=sap_health.latency_ms,
                downtime_str="เพิ่งเริ่มขัดข้อง",
                total_alerts_sent=1
            )
            alert_sent = True
        else:
            # Case 2: Still OFFLINE - check 1-hour interval (3,600s)
            should_remind = False
            if prev_last_notified:
                try:
                    last_notified_dt = datetime.fromisoformat(prev_last_notified).astimezone(BANGKOK_TZ)
                    elapsed_secs = (now_bkk - last_notified_dt).total_seconds()
                    if elapsed_secs >= 3600:
                        should_remind = True
                except Exception:
                    should_remind = True
            else:
                should_remind = True

            if should_remind:
                total_alerts += 1
                state["last_notified_at"] = now_iso
                state["total_offline_alerts_sent"] = total_alerts
                alert_type = "OFFLINE_REMINDER"

                # Calculate cumulative downtime
                downtime_secs = 0
                if prev_offline_since:
                    try:
                        off_dt = datetime.fromisoformat(prev_offline_since).astimezone(BANGKOK_TZ)
                        downtime_secs = (now_bkk - off_dt).total_seconds()
                    except Exception:
                        pass
                downtime_str = format_duration(downtime_secs) if downtime_secs > 0 else "1 ชั่วโมง"

                logger.warning("SAP B1 Service Layer remains OFFLINE (Round %d). Sending hourly reminder...", total_alerts)
                await send_sap_status_alert(
                    db=db,
                    alert_type="OFFLINE_REMINDER",
                    sap_health_message=sap_health.message,
                    sap_base_url=sap_connector.base_url,
                    latency_ms=sap_health.latency_ms,
                    downtime_str=downtime_str,
                    total_alerts_sent=total_alerts
                )
                alert_sent = True

    else:
        # Case 3: Transitioned back to ONLINE from OFFLINE
        if prev_status == "OFFLINE":
            downtime_secs = 0
            if prev_offline_since:
                try:
                    off_dt = datetime.fromisoformat(prev_offline_since).astimezone(BANGKOK_TZ)
                    downtime_secs = (now_bkk - off_dt).total_seconds()
                except Exception:
                    pass
            downtime_str = format_duration(downtime_secs) if downtime_secs > 0 else "ไม่เกิน 1 นาที"

            state["current_status"] = "ONLINE"
            state["is_online"] = True
            state["offline_since"] = None
            state["last_notified_at"] = now_iso
            state["total_offline_alerts_sent"] = 0
            alert_type = "ONLINE_RECOVERED"

            logger.info("SAP B1 Service Layer RECOVERED to ONLINE! Downtime: %s. Sending recovery notification...", downtime_str)
            await send_sap_status_alert(
                db=db,
                alert_type="ONLINE_RECOVERED",
                sap_health_message=sap_health.message,
                sap_base_url=sap_connector.base_url,
                latency_ms=sap_health.latency_ms,
                downtime_str=downtime_str,
                total_alerts_sent=0
            )
            alert_sent = True
        else:
            state["current_status"] = "ONLINE"
            state["is_online"] = True

    state["last_check_at"] = now_iso
    state["last_latency_ms"] = sap_health.latency_ms
    state["last_message"] = sap_health.message

    setting.setting_value = dict(state)
    flag_modified(setting, "setting_value")
    db.commit()

    return {
        "status": state["current_status"],
        "is_online": is_online,
        "alert_sent": alert_sent,
        "alert_type": alert_type,
        "state": state
    }


async def trigger_test_sap_alert(
    db: Session,
    alert_type: str = "OFFLINE_IMMEDIATE",
    custom_bot_token: Optional[str] = None,
    custom_chat_id: Optional[str] = None
) -> Dict[str, Any]:
    """Manually test SAP B1 status alert format and delivery to Telegram."""
    ok, msg, count = await send_sap_status_alert(
        db=db,
        alert_type=alert_type,
        sap_health_message="[ทดสอบ] การจำลองสถานะการขัดข้อง SAP Business One Service Layer (HTTP 502 Bad Gateway)",
        sap_base_url="https://sapb1.waapps.net",
        latency_ms=2500,
        downtime_str="45 นาที",
        total_alerts_sent=1,
        custom_bot_token=custom_bot_token,
        custom_chat_id=custom_chat_id
    )
    return {
        "success": ok,
        "message": msg,
        "recipients_delivered": count,
        "alert_type": alert_type
    }


async def discover_telegram_chats(
    db: Session,
    custom_bot_token: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Query Telegram Bot API (getMe + getUpdates) to help Admins discover valid Group /
    Supergroup / Channel / Forum Topic Chat IDs that this exact bot has joined.
    """
    config = get_health_monitor_config(db)
    bot_token = (custom_bot_token or config.get("bot_token") or getattr(settings, "TELEGRAM_BOT_TOKEN", "")).strip()
    if not bot_token:
        return {
            "success": False,
            "error": "กรุณาระบุ Telegram Bot Token ก่อนค้นหา Group Chat ID",
            "bot_username": None,
            "bot_name": None,
            "bot_id": None,
            "chats": [],
        }

    base_url = f"https://api.telegram.org/bot{bot_token}"
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            me_res = await client.get(f"{base_url}/getMe")
            me_data = me_res.json() if me_res.text else {}
            if me_res.status_code != 200 or not me_data.get("ok"):
                err_desc = me_data.get("description", (me_res.text or "")[:150])
                return {
                    "success": False,
                    "error": f"ไม่สามารถตรวจสอบ Bot Token ได้ (HTTP {me_res.status_code}): {err_desc}",
                    "bot_username": None,
                    "bot_name": None,
                    "bot_id": None,
                    "chats": [],
                }
            bot_info = me_data.get("result") or {}
            bot_username = bot_info.get("username")
            bot_name = bot_info.get("first_name")
            bot_id = bot_info.get("id")

            upd_res = await client.get(f"{base_url}/getUpdates", params={"limit": 50})
            upd_data = upd_res.json() if upd_res.text else {}
            if upd_res.status_code == 409:
                return {
                    "success": False,
                    "error": "Bot นี้มีการตั้งค่า Webhook ไว้จึงไม่สามารถดึง getUpdates ได้ กรุณาใช้ @userinfobot หรือปิด Webhook ชั่วคราวเพื่อดู Group Chat ID",
                    "bot_username": bot_username,
                    "bot_name": bot_name,
                    "bot_id": bot_id,
                    "chats": [],
                }
            if upd_res.status_code != 200 or not upd_data.get("ok"):
                err_desc = upd_data.get("description", (upd_res.text or "")[:150])
                return {
                    "success": False,
                    "error": f"ดึงรายการแชทล่าสุดจาก Telegram ไม่สำเร็จ (HTTP {upd_res.status_code}): {err_desc}",
                    "bot_username": bot_username,
                    "bot_name": bot_name,
                    "bot_id": bot_id,
                    "chats": [],
                }

            updates = upd_data.get("result") or []
            seen: Dict[str, Dict[str, Any]] = {}
            for upd in updates:
                if not isinstance(upd, dict):
                    continue
                for key in ("message", "edited_message", "channel_post", "my_chat_member", "chat_member"):
                    obj = upd.get(key)
                    if not isinstance(obj, dict):
                        continue
                    chat = obj.get("chat")
                    if not isinstance(chat, dict) or chat.get("id") is None:
                        continue
                    raw_chat_id = str(obj.get("migrate_to_chat_id") or chat.get("id"))
                    chat_type = str(chat.get("type") or "unknown").lower()
                    if obj.get("migrate_to_chat_id"):
                        chat_type = "supergroup"
                    title = (
                        chat.get("title")
                        or " ".join(
                            p for p in (chat.get("first_name"), chat.get("last_name")) if p
                        ).strip()
                        or chat.get("username")
                        or raw_chat_id
                    )
                    thread_id = obj.get("message_thread_id") if obj.get("is_topic_message") else None
                    suggested = f"{raw_chat_id}:{thread_id}" if thread_id else raw_chat_id
                    dedupe_key = suggested
                    seen[dedupe_key] = {
                        "chat_id": raw_chat_id,
                        "title": str(title),
                        "type": chat_type,
                        "username": chat.get("username"),
                        "thread_id": int(thread_id) if thread_id else None,
                        "suggested_target": suggested,
                    }

            type_order = {"supergroup": 0, "group": 1, "channel": 2, "private": 3}
            chats = sorted(
                seen.values(),
                key=lambda c: (type_order.get(c["type"], 9), c["title"].lower()),
            )
            return {
                "success": True,
                "bot_username": bot_username,
                "bot_name": bot_name,
                "bot_id": bot_id,
                "chats": chats,
                "message": (
                    f"พบ {len(chats)} ห้องแชทล่าสุดจาก @{bot_username}"
                    if chats
                    else f"ยังไม่พบข้อความหรือกลุ่มล่าสุดของ @{bot_username} กรุณาเพิ่ม @{bot_username} เข้ากลุ่ม แล้วพิมพ์ข้อความ 1 ครั้งในกลุ่มแล้วกดค้นหาอีกครั้ง"
                ),
            }
    except Exception as exc:
        return {
            "success": False,
            "error": f"ไม่สามารถเชื่อมต่อ Telegram API ได้: {str(exc)[:180]}",
            "bot_username": None,
            "bot_name": None,
            "bot_id": None,
            "chats": [],
        }
