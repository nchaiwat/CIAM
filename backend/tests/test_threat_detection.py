import asyncio
from datetime import datetime, timezone
import uuid
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models.audit import IamAuditLog
from app.models.setting import SystemSetting
from app.models.user import AdminUser
from app.services.daily_digest_service import collect_daily_digest_metrics, render_daily_digest_html
from app.services.threat_detection_service import (
    THREAT_CONFIG_SETTING_KEY,
    collect_24h_threat_summary,
    evaluate_event_for_threats,
    invalidate_threat_config_cache,
    reset_threat_cooldowns,
)

client = TestClient(app)


def _get_super_admin_headers() -> dict:
    res = client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_threat_detection_brute_force_spray_success_and_cooldown():
    """Verify Brute-Force (HIGH), Password Spray (CRITICAL), Brute-Force-then-Success (CRITICAL), and cooldown."""
    db = SessionLocal()
    reset_threat_cooldowns()
    uid = uuid.uuid4().hex[:6]
    test_ip = f"198.51.100.{int(uid[:2], 16) % 200 + 10}"
    orig_tg = None
    orig_tg_val = None
    try:
        orig_tg = db.query(SystemSetting).filter_by(setting_key="health_monitor_schedule").first()
        if orig_tg and isinstance(orig_tg.setting_value, dict):
            orig_tg_val = dict(orig_tg.setting_value)
            orig_tg.setting_value = {
                **orig_tg_val,
                "bot_token": "fake-token",
                "chat_id": "-100111222333",
                "notify_admins_enabled": False,
            }
        else:
            db.add(SystemSetting(
                setting_key="health_monitor_schedule",
                setting_value={"bot_token": "fake-token", "chat_id": "-100111222333", "notify_admins_enabled": False},
                description="test",
            ))
        db.commit()

        # Seed 5 failed logins (4625) across CIAM + IRM from same IP across 3 distinct usernames
        now_utc = datetime.now(timezone.utc)
        rows = [
            ("CIAM", f"u1_{uid}"),
            ("CIAM", f"u1_{uid}"),
            ("IRM", f"u1_{uid}"),
            ("IRM", f"u2_{uid}"),
            ("QMS", f"u3_{uid}"),
        ]
        for src, target in rows:
            db.add(IamAuditLog(
                actor_username=f"user:{target}",
                action_type="ADMIN_LOGIN_FAILED" if src == "CIAM" else "SPOKE_LOGIN_FAILED",
                target_username=target,
                source_app_code=src,
                ip_address=test_ip,
                status="FAILED",
                event_id=4625,
                created_at=now_utc,
            ))
        db.commit()

        last_ev = {
            "event_id": 4625,
            "action_type": "SPOKE_LOGIN_FAILED",
            "source_app_code": "QMS",
            "ip_address": test_ip,
            "actor_username": f"user:u3_{uid}",
            "target_username": f"u3_{uid}",
            "created_at": now_utc,
        }

        with patch("app.services.telegram_service.send_telegram_message", new_callable=AsyncMock) as mock_tg, \
             patch("app.services.web_push_service.dispatch_admin_web_push", new_callable=AsyncMock):
            mock_tg.return_value = (True, "Success")
            findings = evaluate_event_for_threats(db, last_ev, send_notifications=True, persist_audit=True, respect_cooldown=True)
            rule_ids = {f["rule_id"] for f in findings}
            assert "BRUTE_FORCE_IP" in rule_ids
            assert "PASSWORD_SPRAY_IP" in rule_ids
            assert mock_tg.await_count == 2

            # Verify Event ID 5505 persisted in iam_audit_logs
            saved_5505 = db.query(IamAuditLog).filter(IamAuditLog.event_id == 5505, IamAuditLog.ip_address == test_ip).all()
            assert len(saved_5505) == 2

            # 6th failure inside cooldown window is suppressed (no Telegram spam)
            suppressed = evaluate_event_for_threats(db, last_ev, send_notifications=True, persist_audit=True, respect_cooldown=True)
            assert suppressed == []
            assert mock_tg.await_count == 2

            # Login success (4624) immediately after 5 failures triggers BRUTE_FORCE_THEN_SUCCESS (CRITICAL)
            succ_ev = {
                "event_id": 4624,
                "action_type": "SPOKE_LOGIN_SUCCESS",
                "source_app_code": "IRM",
                "ip_address": test_ip,
                "actor_username": f"user:u1_{uid}",
                "target_username": f"u1_{uid}",
                "created_at": datetime.now(timezone.utc),
            }
            succ_findings = evaluate_event_for_threats(db, succ_ev, send_notifications=True, persist_audit=True, respect_cooldown=True)
            assert any(f["rule_id"] == "BRUTE_FORCE_THEN_SUCCESS" and f["severity"] == "CRITICAL" for f in succ_findings)
    finally:
        reset_threat_cooldowns()
        db.query(IamAuditLog).filter(IamAuditLog.ip_address == test_ip).delete(synchronize_session=False)
        row = db.query(SystemSetting).filter_by(setting_key="health_monitor_schedule").first()
        if orig_tg_val is not None and row is not None:
            row.setting_value = orig_tg_val
        elif orig_tg_val is None and row is not None:
            db.delete(row)
        db.commit()
        db.close()


def test_threat_detection_critical_break_glass_resigned_and_daily_digest():
    """Verify Break-Glass (5601), Resigned Probing, Daily Digest threat section & risk escalation."""
    db = SessionLocal()
    reset_threat_cooldowns()
    uid = uuid.uuid4().hex[:6]
    test_ip = f"203.0.113.{int(uid[:2], 16) % 200 + 10}"
    try:
        bg_ev = {
            "event_id": 5601,
            "action_type": "BREAK_GLASS_ACTIVATED",
            "source_app_code": "IRM",
            "ip_address": test_ip,
            "actor_username": f"admin_{uid}",
            "target_username": f"admin_{uid}",
            "reason": "Simulated outage drill",
            "created_at": datetime.now(timezone.utc),
        }
        res_ev = {
            "event_id": 4625,
            "action_type": "HR_RESIGNED_LOGIN_BLOCKED",
            "source_app_code": "CIAM",
            "ip_address": test_ip,
            "actor_username": f"resigned_{uid}",
            "target_username": f"resigned_{uid}",
            "reason": "HR resigned",
            "created_at": datetime.now(timezone.utc),
        }
        f_bg = evaluate_event_for_threats(db, bg_ev, send_notifications=False, persist_audit=True, respect_cooldown=False)
        assert any(f["rule_id"] == "CRITICAL_BREAK_GLASS" and f["severity"] == "CRITICAL" for f in f_bg)
        f_res = evaluate_event_for_threats(db, res_ev, send_notifications=False, persist_audit=True, respect_cooldown=False)
        assert any(f["rule_id"] == "RESIGNED_ACCOUNT_PROBING" and f["severity"] == "HIGH" for f in f_res)

        # Also persist a raw 4625 log so Top Suspicious IP appears in digest
        db.add(IamAuditLog(
            actor_username=f"resigned_{uid}",
            action_type="HR_RESIGNED_LOGIN_BLOCKED",
            target_username=f"resigned_{uid}",
            source_app_code="CIAM",
            ip_address=test_ip,
            status="FAILED",
            event_id=4625,
        ))
        db.commit()

        summary = collect_24h_threat_summary(db, hours=24)
        assert summary["critical_count"] >= 1
        assert summary["high_count"] >= 1
        assert any(item["ip"] == test_ip for item in summary["top_suspicious_ips"])

        metrics = asyncio.run(collect_daily_digest_metrics(db))
        assert "security_threats" in metrics
        assert metrics["risk_level"] == "HIGH"
        html_out = render_daily_digest_html(metrics)
        assert "พฤติกรรมต้องสงสัย" in html_out
        assert test_ip in html_out
    finally:
        reset_threat_cooldowns()
        db.query(IamAuditLog).filter(IamAuditLog.ip_address == test_ip).delete(synchronize_session=False)
        db.commit()
        db.close()


def test_threat_config_api_admin_only_rbac():
    """Verify Admin-only RBAC on threat-config GET/PUT/test-alert and read access on threat-summary."""
    db = SessionLocal()
    uname = f"thr_aud_{uuid.uuid4().hex[:6]}"
    orig_row = db.query(SystemSetting).filter_by(setting_key=THREAT_CONFIG_SETTING_KEY).first()
    orig_val = dict(orig_row.setting_value) if orig_row and isinstance(orig_row.setting_value, dict) else None
    try:
        db.add(AdminUser(
            username=uname,
            hashed_password=hash_password("TestPass!2026"),
            full_name="Threat Auditor",
            role="AUDITOR",
            is_active=True,
        ))
        db.commit()

        sa_hdrs = _get_super_admin_headers()
        aud_hdrs = {"Authorization": f"Bearer {create_access_token(uname)}"}

        assert client.get("/api/v1/audit-logs/threat-config", headers=aud_hdrs).status_code == 403
        assert client.put("/api/v1/audit-logs/threat-config", json={"enabled": False}, headers=aud_hdrs).status_code == 403
        assert client.post("/api/v1/audit-logs/threat-config/test-alert", headers=aud_hdrs).status_code == 403
        assert client.get("/api/v1/audit-logs/threat-summary", headers=aud_hdrs).status_code == 200

        get_res = client.get("/api/v1/audit-logs/threat-config", headers=sa_hdrs)
        assert get_res.status_code == 200
        put_res = client.put("/api/v1/audit-logs/threat-config", json={"cooldown_minutes": 20}, headers=sa_hdrs)
        assert put_res.status_code == 200
        assert put_res.json()["cooldown_minutes"] == 20
    finally:
        db.query(IamAuditLog).filter(IamAuditLog.action_type == "THREAT_CONFIG_UPDATED").delete(synchronize_session=False)
        u = db.query(AdminUser).filter(AdminUser.username == uname).first()
        if u:
            db.delete(u)
        r = db.query(SystemSetting).filter_by(setting_key=THREAT_CONFIG_SETTING_KEY).first()
        if orig_val is not None and r is not None:
            r.setting_value = orig_val
        elif orig_val is None and r is not None:
            db.delete(r)
        db.commit()
        invalidate_threat_config_cache()
        db.close()
