import json
import sys
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func

from app.connectors.ad_proxy import (
    AD_CLUSTER_SETTING_KEY,
    AdProxyConnector,
    save_ad_gateway_cluster_config,
)
from app.connectors.base import ConnectorHealth
from app.connectors.factory import get_connector_for_app
from app.core.database import SessionLocal
from app.main import app
from app.models.application import ConnectedApplication
from app.models.audit import IamAuditLog
from app.models.identity import MasterIdentity
from app.models.setting import SystemSetting
from app.models.user import AdminUser
from app.services.daily_digest_service import (
    collect_daily_digest_metrics,
    render_daily_digest_html,
)
from app.services.oidc_service import verify_employee_credentials
from app.services.telegram_service import (
    check_and_notify_ad_status,
    check_full_system_health,
    send_health_report,
)

client = TestClient(app)

TWO_NODE_CLUSTER = {
    "servers": [
        {
            "id": "primary-tunnel",
            "name": "Primary AD Gateway (SSH Tunnel)",
            "url": "http://172.18.0.1:3100",
            "channel_type": "SSH_TUNNEL",
            "priority": 1,
            "enabled": True,
            "timeout_seconds": 2.0,
        },
        {
            "id": "backup-vpn-2",
            "name": "Backup AD Gateway #2 (VPN Channel)",
            "url": "http://172.18.0.1:3101",
            "channel_type": "VPN_CHANNEL",
            "priority": 2,
            "enabled": True,
            "timeout_seconds": 2.0,
        },
    ],
    "base_dn": "DC=wa,DC=net",
    "allow_status_patch": True,
}


def _snapshot_setting(db, key: str):
    row = db.query(SystemSetting).filter_by(setting_key=key).first()
    return dict(row.setting_value) if (row and isinstance(row.setting_value, dict)) else None


def _restore_setting(db, key: str, prev_val):
    from sqlalchemy.orm.attributes import flag_modified

    row = db.query(SystemSetting).filter_by(setting_key=key).first()
    if prev_val is None:
        if row:
            db.delete(row)
    else:
        if row:
            row.setting_value = prev_val
            flag_modified(row, "setting_value")
        else:
            db.add(SystemSetting(setting_key=key, setting_value=prev_val))
    db.commit()


def _make_response(status_code: int, json_body=None, text_body: str = ""):
    resp = MagicMock()
    resp.status_code = status_code
    if json_body is not None:
        resp.json.return_value = json_body
        resp.text = json.dumps(json_body)
    else:
        resp.json.side_effect = ValueError("not json")
        resp.text = text_body
    return resp


def test_login_failover_primary_down_to_backup_and_audit_log():
    db = SessionLocal()
    prev_cluster = _snapshot_setting(db, AD_CLUSTER_SETTING_KEY)
    ad_app = db.query(ConnectedApplication).filter(func.lower(ConnectedApplication.app_code) == "ad").first()
    prev_ad_url = ad_app.base_url if ad_app else None
    prev_ad_patch = ad_app.ad_allow_status_patch if ad_app else None
    test_user = "failover.tester"

    try:
        save_ad_gateway_cluster_config(db, TWO_NODE_CLUSTER, updated_by="pytest")
        db.commit()

        db.query(AdminUser).filter(func.lower(AdminUser.username) == test_user).delete()
        db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == test_user).delete()
        db.query(IamAuditLog).filter(func.lower(IamAuditLog.target_username) == test_user).delete()
        db.commit()

        db.add(
            MasterIdentity(
                username=test_user,
                full_name="Failover Tester",
                email="failover.tester@windowasia.com",
                is_active_in_ad=True,
            )
        )
        db.commit()

        called_urls = []
        orig_post = httpx.Client.post

        def fake_post(self, url, *args, **kwargs):
            url_str = str(url)
            if "/api/v2/login" not in url_str:
                return orig_post(self, url, *args, **kwargs)
            called_urls.append(url_str)
            if ":3100/" in url_str:
                raise httpx.ConnectError("primary tunnel down")
            if ":3101/" in url_str:
                return _make_response(200, {"success": True, "username": test_user})
            raise AssertionError(f"Unexpected AD URL: {url_str}")

        mock_ldap = MagicMock()
        with patch("httpx.Client.post", fake_post), patch.dict(sys.modules, {"ldap3": mock_ldap}):
            res = client.post(
                "/api/v1/auth/login",
                json={"username": test_user, "password": "ValidAdPassword!23"},
            )
            assert res.status_code == 200, res.text
            assert res.json().get("access_token")
            assert len(called_urls) == 2
            assert ":3100/api/v2/login" in called_urls[0]
            assert ":3101/api/v2/login" in called_urls[1]
            mock_ldap.Server.assert_not_called()

        audit = (
            db.query(IamAuditLog)
            .filter(
                func.lower(IamAuditLog.target_username) == test_user,
                IamAuditLog.action_type == "ADMIN_LOGIN_SUCCESS",
            )
            .order_by(IamAuditLog.id.desc())
            .first()
        )
        assert audit is not None
        assert audit.execution_mode == "ACTIVE_DIRECTORY_FAILOVER"
        details = json.loads(audit.details)
        assert details["ad_failover_used"] is True
        assert details["ad_gateway_used"] == "http://172.18.0.1:3101"
    finally:
        db.query(AdminUser).filter(func.lower(AdminUser.username) == test_user).delete()
        db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == test_user).delete()
        db.query(IamAuditLog).filter(func.lower(IamAuditLog.target_username) == test_user).delete()
        if ad_app:
            ad_app.base_url = prev_ad_url
            ad_app.ad_allow_status_patch = prev_ad_patch
        db.commit()
        _restore_setting(db, AD_CLUSTER_SETTING_KEY, prev_cluster)
        db.close()


def test_login_smart_failover_stops_on_bad_password_401():
    db = SessionLocal()
    prev_cluster = _snapshot_setting(db, AD_CLUSTER_SETTING_KEY)
    ad_app = db.query(ConnectedApplication).filter(func.lower(ConnectedApplication.app_code) == "ad").first()
    prev_ad_url = ad_app.base_url if ad_app else None
    prev_ad_patch = ad_app.ad_allow_status_patch if ad_app else None
    test_user = "smartfailover.user"

    try:
        save_ad_gateway_cluster_config(db, TWO_NODE_CLUSTER, updated_by="pytest")
        db.commit()
        db.query(AdminUser).filter(func.lower(AdminUser.username) == test_user).delete()
        db.query(IamAuditLog).filter(func.lower(IamAuditLog.target_username) == test_user).delete()
        db.commit()

        called_urls = []
        orig_post = httpx.Client.post

        def fake_post(self, url, *args, **kwargs):
            url_str = str(url)
            if "/api/v2/login" not in url_str:
                return orig_post(self, url, *args, **kwargs)
            called_urls.append(url_str)
            return _make_response(401, {"message": "Invalid username or password"})

        mock_ldap = MagicMock()
        with patch("httpx.Client.post", fake_post), patch.dict(sys.modules, {"ldap3": mock_ldap}):
            res = client.post(
                "/api/v1/auth/login",
                json={"username": test_user, "password": "WrongPassword!"},
            )
            assert res.status_code == 401
            assert len(called_urls) == 1
            assert ":3100/api/v2/login" in called_urls[0]
            mock_ldap.Server.assert_not_called()
    finally:
        db.query(AdminUser).filter(func.lower(AdminUser.username) == test_user).delete()
        db.query(IamAuditLog).filter(func.lower(IamAuditLog.target_username) == test_user).delete()
        if ad_app:
            ad_app.base_url = prev_ad_url
            ad_app.ad_allow_status_patch = prev_ad_patch
        db.commit()
        _restore_setting(db, AD_CLUSTER_SETTING_KEY, prev_cluster)
        db.close()


def test_oidc_verify_employee_credentials_failover_and_smart_stop():
    db = SessionLocal()
    prev_cluster = _snapshot_setting(db, AD_CLUSTER_SETTING_KEY)
    ad_app = db.query(ConnectedApplication).filter(func.lower(ConnectedApplication.app_code) == "ad").first()
    prev_ad_url = ad_app.base_url if ad_app else None
    prev_ad_patch = ad_app.ad_allow_status_patch if ad_app else None
    test_user = "oidc.failover"

    try:
        save_ad_gateway_cluster_config(db, TWO_NODE_CLUSTER, updated_by="pytest")
        db.commit()
        db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == test_user).delete()
        db.commit()
        db.add(MasterIdentity(username=test_user, full_name="OIDC Failover", is_active_in_ad=True))
        db.commit()

        # 1. Timeout on primary -> succeeds on backup
        calls = []

        def fake_timeout_then_ok(self, url, json=None, headers=None):
            calls.append(url)
            if ":3100/" in url:
                raise httpx.ConnectTimeout("timeout on primary")
            return _make_response(200, {"authenticated": True, "username": test_user})

        with patch("httpx.Client.post", fake_timeout_then_ok):
            info = verify_employee_credentials(db, test_user, "SecretPass#99")
            assert info["username"] == test_user
            assert len(calls) == 2
            assert ":3101/api/v2/login" in calls[1]

        # 2. Primary returns 401 -> stops immediately without hitting backup
        calls_401 = []

        def fake_401(self, url, json=None, headers=None):
            calls_401.append(url)
            return _make_response(401, {"message": "Bad password"})

        mock_ldap = MagicMock()
        with patch("httpx.Client.post", fake_401), patch.dict(sys.modules, {"ldap3": mock_ldap}):
            from fastapi import HTTPException

            with pytest.raises(HTTPException) as exc_info:
                verify_employee_credentials(db, test_user, "password")
            assert exc_info.value.status_code == 401
            assert len(calls_401) == 1
            mock_ldap.Server.assert_not_called()
    finally:
        db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == test_user).delete()
        if ad_app:
            ad_app.base_url = prev_ad_url
            ad_app.ad_allow_status_patch = prev_ad_patch
        db.commit()
        _restore_setting(db, AD_CLUSTER_SETTING_KEY, prev_cluster)
        db.close()


@pytest.mark.anyio
async def test_ad_proxy_patch_and_sync_failover():
    connector = AdProxyConnector(
        base_url="http://172.18.0.1:3100",
        fallback_urls=["http://172.18.0.1:3101"],
        allow_status_patch=True,
        preserve_custom_url=True,
    )

    patch_calls = []

    async def fake_patch(self, url, headers=None, json=None):
        patch_calls.append(url)
        if ":3100/" in url:
            raise httpx.ConnectError("primary down")
        return _make_response(200, {"message": "Disabled via backup"})

    with patch("httpx.AsyncClient.patch", fake_patch):
        res = await connector.set_account_status("somchai.t", False, "Offboard test")
        assert res.success is True
        assert res.status_code == 200
        assert len(patch_calls) == 2
        assert ":3101/api/v1/ad/users/somchai.t/status" in patch_calls[1]

    sync_calls = []

    async def fake_get(self, url, headers=None):
        sync_calls.append(url)
        if ":3100/" in url:
            raise httpx.ConnectError("primary unreachable")
        return _make_response(200, {"accounts": [{"username": "user.one", "full_name": "User One", "is_active": True}]})

    with patch("httpx.AsyncClient.get", fake_get):
        inv = await connector.sync_inventory()
        assert inv["total_accounts"] == 1
        assert inv["accounts"][0]["username"] == "user.one"
        # Should immediately jump from dead :3100 to :3101 (no wasted second key/POST on :3100)
        assert len(sync_calls) == 2
        assert ":3100/" in sync_calls[0]
        assert ":3101/" in sync_calls[1]


@pytest.mark.anyio
async def test_pfsense_connector_failover_via_factory():
    db = SessionLocal()
    prev_cluster = _snapshot_setting(db, AD_CLUSTER_SETTING_KEY)
    ad_app = db.query(ConnectedApplication).filter(func.lower(ConnectedApplication.app_code) == "ad").first()
    prev_ad_url = ad_app.base_url if ad_app else None
    prev_ad_patch = ad_app.ad_allow_status_patch if ad_app else None
    temp_app = None

    try:
        save_ad_gateway_cluster_config(db, TWO_NODE_CLUSTER, updated_by="pytest")
        db.commit()

        temp_app = ConnectedApplication(
            app_code="pfsense_failover_test",
            app_name="pfSense Failover Test",
            connector_type="PFSENSE",
            base_url="http://172.18.0.1:3100/api/v1/pfsense/ho",
            api_key="test_key",
            is_active=True,
        )
        db.add(temp_app)
        db.commit()
        db.refresh(temp_app)

        connector = get_connector_for_app(temp_app)
        assert "http://172.18.0.1:3101/api/v1/pfsense/ho" in connector.fallback_base_urls

        called = []

        async def fake_request(self, method, url, headers=None, json=None):
            called.append(url)
            if ":3100/" in url:
                raise httpx.ConnectError("proxy 1 down")
            return _make_response(200, {"message": "VPN disabled via backup proxy"})

        with patch("httpx.AsyncClient.request", fake_request):
            res = await connector.set_account_status("vpn.user", False, "Offboard")
            assert res.success is True
            assert any(":3101/api/v1/pfsense/ho/" in u for u in called)
    finally:
        if temp_app:
            db.delete(temp_app)
        if ad_app:
            ad_app.base_url = prev_ad_url
            ad_app.ad_allow_status_patch = prev_ad_patch
        db.commit()
        _restore_setting(db, AD_CLUSTER_SETTING_KEY, prev_cluster)
        db.close()


@pytest.mark.anyio
async def test_multi_vpn_health_monitoring_alerts_and_digest():
    db = SessionLocal()
    prev_cluster = _snapshot_setting(db, AD_CLUSTER_SETTING_KEY)
    prev_ad_mon = _snapshot_setting(db, "ad_status_monitor")
    prev_health_cfg = _snapshot_setting(db, "health_monitor_schedule")
    ad_app = db.query(ConnectedApplication).filter(func.lower(ConnectedApplication.app_code) == "ad").first()
    prev_ad_url = ad_app.base_url if ad_app else None
    prev_ad_patch = ad_app.ad_allow_status_patch if ad_app else None

    try:
        save_ad_gateway_cluster_config(db, TWO_NODE_CLUSTER, updated_by="pytest")
        _restore_setting(db, "ad_status_monitor", None)
        _restore_setting(
            db,
            "health_monitor_schedule",
            {
                "enabled": True,
                "start_time": "08:00",
                "interval_hours": 4,
                "bot_token": "123:TEST",
                "chat_id": "-100123456",
                "notify_admins_enabled": False,
            },
        )

        # Helper to simulate per-node health by self.base_url
        state_map = {
            "http://172.18.0.1:3100": (True, 240, "AD1 Online"),
            "http://172.18.0.1:3101": (True, 230, "AD2 Online"),
        }

        async def fake_ad_health(self):
            ok, lat, msg = state_map[self.base_url]
            return ConnectorHealth(is_online=ok, latency_ms=lat, message=msg)

        with patch.object(AdProxyConnector, "health_check", fake_ad_health), \
             patch("app.connectors.sap_b1.SapB1Connector.health_check", new_callable=AsyncMock) as mock_sap, \
             patch("app.services.telegram_service.send_telegram_message", new_callable=AsyncMock) as mock_tg:
            mock_sap.return_value = ConnectorHealth(is_online=True, latency_ms=55, message="SAP Online")
            mock_tg.return_value = (True, "Success")

            # 1. Both AD1 and AD2 online + SAP online
            h_all = await check_full_system_health(db)
            assert h_all["all_healthy"] is True
            assert h_all["ad_sync_agent"]["cluster_status"] == "ONLINE"
            assert h_all["ad_sync_agent"]["online_count"] == 2
            assert h_all["ad_sync_agent"]["total_count"] == 2
            assert [s["short_label"] for s in h_all["ad_sync_agent"]["servers"]] == ["AD1", "AD2"]
            assert h_all["sap_b1"]["is_online"] is True

            # Periodic report lists both AD1 & AD2 and SAP B1
            rep = await send_health_report(db, triggered_by="PYTEST")
            assert rep["success"] is True
            rep_msg = mock_tg.call_args_list[-1].args[2]
            assert "AD1" in rep_msg and "AD2" in rep_msg and "SAP Business One" in rep_msg

            # 2. Only AD2 goes OFFLINE -> DEGRADED (1/2), alert names AD2 & notes failover available
            mock_tg.reset_mock()
            state_map["http://172.18.0.1:3101"] = (False, 3500, "VPN2 timeout")
            res_ad2_down = await check_and_notify_ad_status(db, force_check=True)
            assert res_ad2_down["status"] == "DEGRADED"
            assert res_ad2_down["is_online"] is True
            assert res_ad2_down["all_online"] is False
            assert res_ad2_down["alert_sent"] is True
            assert res_ad2_down["node_alerts"][0]["short_label"] == "AD2"
            assert res_ad2_down["node_alerts"][0]["alert_type"] == "OFFLINE_IMMEDIATE"
            alert_txt = mock_tg.call_args_list[-1].args[2]
            assert "AD2" in alert_txt
            assert "1/2" in alert_txt

            # Daily digest shows DEGRADED (1/2) with both AD1 and AD2 rows
            digest_metrics = await collect_daily_digest_metrics(db)
            assert digest_metrics["ad_gateway"]["cluster_status"] == "DEGRADED"
            assert len(digest_metrics["ad_gateway"]["servers"]) == 2
            digest_html = render_daily_digest_html(digest_metrics)
            assert "AD1" in digest_html and "AD2" in digest_html and "DEGRADED" in digest_html

            # 3. AD2 recovers -> ONLINE_RECOVERED
            mock_tg.reset_mock()
            state_map["http://172.18.0.1:3101"] = (True, 225, "VPN2 restored")
            res_ad2_up = await check_and_notify_ad_status(db, force_check=True)
            assert res_ad2_up["status"] == "ONLINE"
            assert res_ad2_up["alert_sent"] is True
            assert res_ad2_up["node_alerts"][0]["short_label"] == "AD2"
            assert res_ad2_up["node_alerts"][0]["alert_type"] == "ONLINE_RECOVERED"

            # 4. Only AD1 goes OFFLINE -> DEGRADED (1/2), active node switches to AD2
            mock_tg.reset_mock()
            state_map["http://172.18.0.1:3100"] = (False, 3500, "SSH tunnel broken")
            res_ad1_down = await check_and_notify_ad_status(db, force_check=True)
            assert res_ad1_down["status"] == "DEGRADED"
            assert res_ad1_down["is_online"] is True
            assert res_ad1_down["node_alerts"][0]["short_label"] == "AD1"
            assert res_ad1_down["node_alerts"][0]["alert_type"] == "OFFLINE_IMMEDIATE"
            h_deg = await check_full_system_health(db)
            assert h_deg["all_healthy"] is False
            assert h_deg["ad_sync_agent"]["base_url"] == "http://172.18.0.1:3101"
            alert_ad1 = mock_tg.call_args_list[-1].args[2]
            assert "AD1" in alert_ad1
            assert "ช่องทางสำรอง" in alert_ad1
    finally:
        if ad_app:
            ad_app.base_url = prev_ad_url
            ad_app.ad_allow_status_patch = prev_ad_patch
        db.commit()
        _restore_setting(db, AD_CLUSTER_SETTING_KEY, prev_cluster)
        _restore_setting(db, "ad_status_monitor", prev_ad_mon)
        _restore_setting(db, "health_monitor_schedule", prev_health_cfg)
        db.close()
