import pytest
from unittest.mock import AsyncMock, patch
from datetime import datetime, timezone, timedelta
from app.core.database import SessionLocal
from app.models.setting import SystemSetting
from app.connectors.base import ConnectorHealth
from app.services.telegram_service import (
    BANGKOK_TZ,
    format_duration,
    get_ad_monitor_status,
    check_and_notify_ad_status,
    send_ad_status_alert
)
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_format_duration():
    assert format_duration(30) == "0 นาที"
    assert format_duration(90) == "1 นาที"
    assert format_duration(3600) == "1 ชั่วโมง"
    assert format_duration(3660) == "1 ชั่วโมง 1 นาที"
    assert format_duration(7500) == "2 ชั่วโมง 5 นาที"
    assert format_duration(90000) == "1 วัน 1 ชั่วโมง"

@pytest.mark.anyio
async def test_ad_monitor_lifecycle():
    db = SessionLocal()
    try:
        # Reset any prior setting
        setting = db.query(SystemSetting).filter_by(setting_key="ad_status_monitor").first()
        if setting:
            db.delete(setting)
            db.commit()

        initial_state = get_ad_monitor_status(db)
        assert initial_state["current_status"] == "ONLINE"
        assert initial_state["total_offline_alerts_sent"] == 0

        # 1. Simulate AD going OFFLINE (Immediate Notification)
        with patch("app.connectors.ad_proxy.AdProxyConnector.health_check", new_callable=AsyncMock) as mock_health, \
             patch("app.services.telegram_service.send_telegram_message", new_callable=AsyncMock) as mock_send:
            mock_health.return_value = ConnectorHealth(is_online=False, latency_ms=15, message="Connection refused")
            mock_send.return_value = (True, "Success")

            res1 = await check_and_notify_ad_status(db, force_check=True)
            assert res1["status"] == "OFFLINE"
            assert res1["is_online"] is False
            assert res1["alert_sent"] is True
            assert res1["alert_type"] == "OFFLINE_IMMEDIATE"
            assert res1["state"]["total_offline_alerts_sent"] == 1
            assert res1["state"]["offline_since"] is not None

            # 2. Simulate AD STILL OFFLINE but within 1 hour (No spam, no alert)
            res2 = await check_and_notify_ad_status(db, force_check=True)
            assert res2["status"] == "OFFLINE"
            assert res2["alert_sent"] is False
            assert res2["alert_type"] is None
            assert res2["state"]["total_offline_alerts_sent"] == 1

            # 3. Simulate AD STILL OFFLINE and 65 minutes passed (Hourly Reminder)
            # Adjust last_notified_at to 65 minutes ago
            st = db.query(SystemSetting).filter_by(setting_key="ad_status_monitor").first()
            val = dict(st.setting_value)
            t_65m_ago = (datetime.now(timezone.utc).astimezone(BANGKOK_TZ) - timedelta(minutes=65)).isoformat()
            val["last_notified_at"] = t_65m_ago
            st.setting_value = val
            from sqlalchemy.orm.attributes import flag_modified
            flag_modified(st, "setting_value")
            db.commit()

            res3 = await check_and_notify_ad_status(db, force_check=True)
            assert res3["status"] == "OFFLINE"
            assert res3["alert_sent"] is True
            assert res3["alert_type"] == "OFFLINE_REMINDER"
            assert res3["state"]["total_offline_alerts_sent"] == 2

            # 4. Simulate AD RECOVERED back to ONLINE (Immediate Recovery Notification)
            mock_health.return_value = ConnectorHealth(is_online=True, latency_ms=10, message="AD Gateway Online")
            res4 = await check_and_notify_ad_status(db, force_check=True)
            assert res4["status"] == "ONLINE"
            assert res4["is_online"] is True
            assert res4["alert_sent"] is True
            assert res4["alert_type"] == "ONLINE_RECOVERED"
            assert res4["state"]["total_offline_alerts_sent"] == 0
            assert res4["state"]["offline_since"] is None

            # 5. Subsequent run while ONLINE (Normal, no alert)
            res5 = await check_and_notify_ad_status(db, force_check=True)
            assert res5["status"] == "ONLINE"
            assert res5["alert_sent"] is False
            assert res5["alert_type"] == None

            # 6. Throttle test: without force_check, if within check_interval, it should skip
            res6 = await check_and_notify_ad_status(db, force_check=False)
            assert res6.get("skipped") is True
            assert res6["alert_sent"] is False
    finally:
        db.close()

def test_api_test_ad_alerts_and_check_now():
    # Login as admin
    login_res = client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"})
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Test triggering test alert (OFFLINE_IMMEDIATE)
    res_test1 = client.post(
        "/api/v1/dashboard/health-monitor/test-ad-alert",
        json={"alert_type": "OFFLINE_IMMEDIATE"},
        headers=headers
    )
    assert res_test1.status_code == 200
    data1 = res_test1.json()
    assert data1["alert_type"] == "OFFLINE_IMMEDIATE"
    assert "success" in data1

    # 2. Test triggering test alert (ONLINE_RECOVERED)
    res_test2 = client.post(
        "/api/v1/dashboard/health-monitor/test-ad-alert",
        json={"alert_type": "ONLINE_RECOVERED"},
        headers=headers
    )
    assert res_test2.status_code == 200
    data2 = res_test2.json()
    assert data2["alert_type"] == "ONLINE_RECOVERED"

    # 3. Test check-ad-now endpoint
    res_check = client.post(
        "/api/v1/dashboard/health-monitor/check-ad-now",
        headers=headers
    )
    assert res_check.status_code == 200
    check_data = res_check.json()
    assert "status" in check_data
    assert "is_online" in check_data
    assert "state" in check_data

    # 4. Confirm health-monitor endpoint returns ad_monitor
    res_get = client.get(
        "/api/v1/dashboard/health-monitor",
        headers=headers
    )
    assert res_get.status_code == 200
    get_data = res_get.json()
    assert "ad_monitor" in get_data
    assert "current_status" in get_data["ad_monitor"]
    assert "check_interval_seconds" in get_data["ad_monitor"]

    # 5. Test updating check interval (e.g. to 60s, 120s)
    res_int = client.put(
        "/api/v1/dashboard/health-monitor/ad-interval",
        json={"check_interval_seconds": 120},
        headers=headers
    )
    assert res_int.status_code == 200
    assert res_int.json()["ad_monitor"]["check_interval_seconds"] == 120

    # Reset back to 60s
    res_reset = client.put(
        "/api/v1/dashboard/health-monitor/ad-interval",
        json={"check_interval_seconds": 60},
        headers=headers
    )
    assert res_reset.status_code == 200
    assert res_reset.json()["ad_monitor"]["check_interval_seconds"] == 60


@pytest.mark.anyio
async def test_telegram_group_topic_migration_and_partial_failure_diagnostics():
    """Verify Topic thread_id parsing, Supergroup auto-migration retry, and PARTIAL_FAILED audit details."""
    import json
    from unittest.mock import MagicMock
    from app.models.audit import IamAuditLog
    from app.services.telegram_service import (
        _parse_chat_target,
        _split_chat_ids,
        send_health_report,
        send_telegram_message,
    )

    assert _parse_chat_target("123456") == ("123456", None)
    assert _parse_chat_target("-1001234567890") == ("-1001234567890", None)
    assert _parse_chat_target("-1001234567890:42") == ("-1001234567890", 42)
    assert _parse_chat_target("-1001234567890/7") == ("-1001234567890", 7)
    assert _split_chat_ids("-100111, -100222:5\n-100111") == ["-100111", "-100222:5"]

    # Supergroup migrate_to_chat_id auto-retry test inside send_telegram_message
    resp_migrate = MagicMock(
        status_code=400,
        text='{"ok":false,"description":"Bad Request: group chat was upgraded to a supergroup chat","parameters":{"migrate_to_chat_id":-100999888777}}',
    )
    resp_migrate.json.return_value = {
        "ok": False,
        "description": "Bad Request: group chat was upgraded to a supergroup chat",
        "parameters": {"migrate_to_chat_id": -100999888777},
    }
    resp_ok = MagicMock(status_code=200, text='{"ok":true}')
    resp_ok.json.return_value = {"ok": True}

    posted_payloads = []

    class _FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, json=None):
            posted_payloads.append(dict(json or {}))
            return resp_migrate if len(posted_payloads) == 1 else resp_ok

    with patch("app.services.telegram_service.httpx.AsyncClient", _FakeClient):
        ok, msg = await send_telegram_message("fake-token", "-444555:9", "hello")
        assert ok is True
        assert "auto-migrated to -100999888777" in msg
        assert posted_payloads[0]["chat_id"] == "-444555"
        assert posted_payloads[0]["message_thread_id"] == 9
        assert posted_payloads[1]["chat_id"] == "-100999888777"
        assert posted_payloads[1]["message_thread_id"] == 9

    # Partial failure (1/2) persists PARTIAL_FAILED + per-channel error details + auto-updates migrated chat_id
    db = SessionLocal()
    orig_setting = None
    orig_val = None
    try:
        orig_setting = db.query(SystemSetting).filter_by(setting_key="health_monitor_schedule").first()
        if orig_setting and isinstance(orig_setting.setting_value, dict):
            orig_val = dict(orig_setting.setting_value)
            orig_setting.setting_value = {
                **orig_val,
                "bot_token": "fake-token",
                "chat_id": "-444555, -100bad",
                "notify_admins_enabled": False,
            }
        else:
            db.add(SystemSetting(
                setting_key="health_monitor_schedule",
                setting_value={
                    "bot_token": "fake-token",
                    "chat_id": "-444555, -100bad",
                    "notify_admins_enabled": False,
                },
                description="test",
            ))
        db.commit()

        async def _fake_send(bot_token, chat_id, text, parse_mode="HTML"):
            if chat_id == "-444555":
                return True, "Success (auto-migrated to -100999888777)"
            return False, "Telegram API Error (HTTP 400): Bad Request: chat not found"

        with patch("app.services.telegram_service.send_telegram_message", side_effect=_fake_send), \
             patch("app.services.telegram_service.check_full_system_health", new_callable=AsyncMock) as mock_sys_health:
            mock_sys_health.return_value = {
                "timestamp_bkk": "2026-12-23 09:15:00",
                "all_healthy": True,
                "database": {"is_connected": True, "latency_ms": 2},
                "ad_sync_agent": {"is_online": True, "online_count": 1, "total_count": 1, "cluster_status": "ONLINE", "servers": []},
                "sap_b1": {"is_online": True, "latency_ms": 10, "message": "OK", "base_url": "https://sapb1.waapps.net"},
                "connected_apps": {"online": 1, "total": 1},
            }
            res = await send_health_report(db, triggered_by="UNIT_TEST_PARTIAL")

        assert res["success"] is True
        assert res["partial_failed"] is True
        assert res["success_deliveries"] == 1
        assert res["recipients_count"] == 2
        assert any("-100bad" in e and "chat not found" in e for e in res["errors"])

        audit_row = (
            db.query(IamAuditLog)
            .filter(IamAuditLog.action_type == "TELEGRAM_HEALTH_ALERT", IamAuditLog.execution_mode == "UNIT_TEST_PARTIAL")
            .order_by(IamAuditLog.id.desc())
            .first()
        )
        assert audit_row is not None
        assert audit_row.status == "PARTIAL_FAILED"
        parsed = json.loads(audit_row.details)
        assert parsed["failed_deliveries"] == 1
        assert parsed["deliveries"][1]["chat_id"] == "-100bad"
        assert "chat not found" in parsed["deliveries"][1]["message"]

        # Verify auto-migrated chat_id persisted in DB
        refreshed = db.query(SystemSetting).filter_by(setting_key="health_monitor_schedule").first()
        assert "-100999888777" in refreshed.setting_value["chat_id"]
        assert "-444555" not in refreshed.setting_value["chat_id"]
    finally:
        db.query(IamAuditLog).filter(IamAuditLog.execution_mode == "UNIT_TEST_PARTIAL").delete(synchronize_session=False)
        row = db.query(SystemSetting).filter_by(setting_key="health_monitor_schedule").first()
        if orig_val is not None and row is not None:
            row.setting_value = orig_val
        elif orig_val is None and row is not None:
            db.delete(row)
        db.commit()
        db.close()


@pytest.mark.anyio
async def test_discover_telegram_chats_and_admin_only_rbac():
    """Verify Telegram Group/Topic discovery helper and Admin-only RBAC on discover-chats endpoint."""
    from unittest.mock import MagicMock
    from app.core.security import create_access_token, hash_password
    from app.models.user import AdminUser
    from app.services.telegram_service import discover_telegram_chats

    me_resp = MagicMock(status_code=200, text='{"ok":true}')
    me_resp.json.return_value = {
        "ok": True,
        "result": {"id": 123, "username": "WindowAsiaCIAMBot", "first_name": "CIAM Alert"},
    }
    upd_resp = MagicMock(status_code=200, text='{"ok":true}')
    upd_resp.json.return_value = {
        "ok": True,
        "result": [
            {
                "update_id": 1,
                "message": {
                    "chat": {"id": 7656347433, "type": "private", "first_name": "Chaiwat"},
                },
            },
            {
                "update_id": 2,
                "my_chat_member": {
                    "chat": {"id": -1009876543210, "type": "supergroup", "title": "IT Security Alerts"},
                },
            },
            {
                "update_id": 3,
                "message": {
                    "chat": {"id": -1009876543210, "type": "supergroup", "title": "IT Security Alerts"},
                    "is_topic_message": True,
                    "message_thread_id": 15,
                },
            },
        ],
    }

    class _FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, params=None):
            return me_resp if url.endswith("/getMe") else upd_resp

    db = SessionLocal()
    auditor_uname = "tg_disc_auditor_tmp"
    try:
        with patch("app.services.telegram_service.httpx.AsyncClient", _FakeClient):
            result = await discover_telegram_chats(db, custom_bot_token="fake-bot-tok")
        assert result["success"] is True
        assert result["bot_username"] == "WindowAsiaCIAMBot"
        targets = [c["suggested_target"] for c in result["chats"]]
        assert "-1009876543210" in targets
        assert "-1009876543210:15" in targets
        assert "7656347433" in targets
        # Supergroups sorted before private chats
        assert result["chats"][0]["type"] == "supergroup"
        assert result["chats"][-1]["type"] == "private"

        # RBAC check: AUDITOR receives 403 on discover-chats
        db.add(
            AdminUser(
                username=auditor_uname,
                hashed_password=hash_password("TestPass!2026"),
                full_name="Auditor Temp",
                role="AUDITOR",
                is_active=True,
            )
        )
        db.commit()
        auditor_hdrs = {"Authorization": f"Bearer {create_access_token(auditor_uname)}"}
        r_denied = client.post("/api/v1/dashboard/health-monitor/discover-chats", json={}, headers=auditor_hdrs)
        assert r_denied.status_code == 403
    finally:
        row = db.query(AdminUser).filter(AdminUser.username == auditor_uname).first()
        if row:
            db.delete(row)
            db.commit()
        db.close()
