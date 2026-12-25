import asyncio
import json
import socket
import uuid
from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models.application import ConnectedApplication
from app.models.audit import IamAuditLog
from app.models.setting import SystemSetting
from app.models.user import AdminUser
from app.schemas.application import CURRENT_SPOKE_FRAMEWORK_VERSION
from app.services.daily_digest_service import collect_daily_digest_metrics
from app.services.siem_forwarder import (
    SIEM_SETTING_KEY,
    format_event_cef,
    format_event_ecs_json,
    format_event_rfc5424,
    format_event_splunk_hec,
    invalidate_siem_config_cache,
)

client = TestClient(app)


def _get_super_admin_headers() -> dict:
    res = client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _create_user_with_role(db, role: str, prefix: str):
    uname = f"{prefix}_{uuid.uuid4().hex[:6]}"
    user = AdminUser(
        username=uname,
        hashed_password=hash_password("TestPass!2026"),
        full_name=f"Test {role}",
        role=role,
        is_active=True,
    )
    db.add(user)
    db.commit()
    return uname, {"Authorization": f"Bearer {create_access_token(uname)}"}


def test_v220_admin_only_settings_rbac_and_health_config_redaction():
    """v2.20.0 (Req 1): Only SUPER_ADMIN / ADMIN may access Settings endpoints; others get 403 and redacted health config."""
    db = SessionLocal()
    created_users = []
    try:
        sa_hdrs = _get_super_admin_headers()
        admin_u, admin_hdrs = _create_user_with_role(db, "ADMIN", "v220_adm")
        helpdesk_u, helpdesk_hdrs = _create_user_with_role(db, "IT_HELPDESK", "v220_hd")
        auditor_u, auditor_hdrs = _create_user_with_role(db, "AUDITOR", "v220_aud")
        portal_u, portal_hdrs = _create_user_with_role(db, "PORTAL_USER", "v220_usr")
        created_users = [admin_u, helpdesk_u, auditor_u, portal_u]

        settings_gets = [
            "/api/v1/ai/settings",
            "/api/v1/applications/sync-schedule",
            "/api/v1/applications/ad-cluster/config",
            "/api/v1/dashboard/daily-digest",
            "/api/v1/notifications/config",
            "/api/v1/audit-logs/siem-config",
        ]

        # SUPER_ADMIN and ADMIN can read all settings
        for hdrs in (sa_hdrs, admin_hdrs):
            for path in settings_gets:
                r = client.get(path, headers=hdrs)
                assert r.status_code == 200, f"Admin should access {path}, got {r.status_code}: {r.text}"

        # IT_HELPDESK, AUDITOR, PORTAL_USER must receive 403 on all Settings endpoints
        for role_name, hdrs in (("IT_HELPDESK", helpdesk_hdrs), ("AUDITOR", auditor_hdrs), ("PORTAL_USER", portal_hdrs)):
            for path in settings_gets:
                r = client.get(path, headers=hdrs)
                assert r.status_code == 403, f"{role_name} must be blocked from {path}, got {r.status_code}"
            assert client.put("/api/v1/audit-logs/siem-config", json={"enabled": False}, headers=hdrs).status_code == 403
            assert client.post("/api/v1/audit-logs/siem-config/test", json={}, headers=hdrs).status_code == 403

        # Health Monitor endpoint stays usable for header pills but strips sensitive config for non-admins
        sa_health = client.get("/api/v1/dashboard/health-monitor", headers=sa_hdrs)
        assert sa_health.status_code == 200
        assert sa_health.json()["config"] is not None

        for role_name, hdrs in (("IT_HELPDESK", helpdesk_hdrs), ("AUDITOR", auditor_hdrs)):
            h_res = client.get("/api/v1/dashboard/health-monitor", headers=hdrs)
            assert h_res.status_code == 200, f"{role_name} should read live health"
            assert h_res.json()["config"] is None, f"{role_name} must NOT receive Telegram/alert config"
            assert h_res.json()["live_health"] is not None
    finally:
        for uname in created_users:
            row = db.query(AdminUser).filter(AdminUser.username == uname).first()
            if row:
                db.delete(row)
        db.commit()
        db.close()


def test_v220_event_id_taxonomy_auto_enrichment_and_filtering():
    """v2.20.0 (Req 2 & 3): Audit logs auto-resolve Windows-aligned Event IDs and support meta + filtering."""
    db = SessionLocal()
    tag = f"v220_ev_{uuid.uuid4().hex[:6]}"
    created_ids = []
    try:
        sa_hdrs = _get_super_admin_headers()

        # Check catalog metadata
        meta_res = client.get("/api/v1/audit-logs/meta", headers=sa_hdrs)
        assert meta_res.status_code == 200, meta_res.text
        meta = meta_res.json()
        catalog_ids = {item["event_id"] for item in meta["event_catalog"]}
        assert {4624, 4625, 4634, 4647, 4648, 4719, 4725, 4740, 5203, 5504, 5601}.issubset(catalog_ids)
        assert any(s["code"] == "CIAM" for s in meta["sources"])

        # Insert logs with no explicit event_id and assert ORM before_insert auto-enrichment
        samples = [
            ("ADMIN_LOGIN_SUCCESS", "SUCCESS", 4624, "AUTH", "INFO"),
            ("ADMIN_LOGIN_FAILED", "FAILED", 4625, "AUTH", "MEDIUM"),
            ("OFFBOARD_USER", "SUCCESS", 4725, "IDENTITY", "HIGH"),
            ("SIEM_CONFIG_UPDATED", "SUCCESS", 4719, "POLICY", "MEDIUM"),
            ("PASSKEY_CLONE_DETECTED", "FAILED", 5203, "WEBAUTHN", "CRITICAL"),
        ]
        for action, st, expected_eid, expected_cat, expected_sev in samples:
            row = IamAuditLog(
                actor_username=tag,
                action_type=action,
                target_username=f"target_{tag}",
                execution_mode="SYNC_REST",
                reason=f"test {action} {tag}",
                status=st,
            )
            db.add(row)
            db.flush()
            created_ids.append(row.id)
            assert row.event_id == expected_eid
            assert row.event_category == expected_cat
            assert row.severity == expected_sev
            assert row.source_app_code == "CIAM"
        db.commit()

        # Filter by Event ID + category + severity
        res = client.get(
            f"/api/v1/audit-logs?search={tag}&event_id=4624&category=AUTH&severity=INFO",
            headers=sa_hdrs,
        )
        assert res.status_code == 200
        body = res.json()
        assert body["total"] == 1
        assert body["items"][0]["event_id"] == 4624
        assert body["items"][0]["windows_ref"] == "MS Event ID 4624"
        assert body["items"][0]["event_label_th"]

        # Summary stats check across all 5 sample events
        all_res = client.get(f"/api/v1/audit-logs?search={tag}", headers=sa_hdrs)
        assert all_res.status_code == 200
        summary = all_res.json()["summary"]
        assert summary["total"] == 5
        assert summary["critical_high_count"] == 2  # 4725 HIGH + 5203 CRITICAL
        assert summary["failed_count"] == 2         # 4625 FAILED + 5203 FAILED
    finally:
        if created_ids:
            db.query(IamAuditLog).filter(IamAuditLog.id.in_(created_ids)).delete(synchronize_session=False)
            db.commit()
        db.close()


def test_v220_centralized_spoke_log_ingestion_dedupe_redaction_and_heartbeat():
    """v2.20.0 (Req 5): Spoke REST ingest + Mode C Heartbeat logs[] with auth, dedupe, secret redaction & digest isolation."""
    db = SessionLocal()
    uid = uuid.uuid4().hex[:6]
    spoke_code = f"v220sp_{uid}"
    api_key = f"sec_v220_{uid}"
    try:
        sa_hdrs = _get_super_admin_headers()
        spoke = ConnectedApplication(
            app_code=spoke_code,
            app_name=f"V220 Test Spoke {uid}",
            connector_type="REST_API",
            api_key=api_key,
            is_active=True,
        )
        db.add(spoke)
        db.commit()

        # Missing/bad API key rejected with 401
        bad_res = client.post(
            "/api/v1/logs/ingest",
            headers={"X-Spoke-App-Code": spoke_code, "X-Management-API-Key": "wrong_key"},
            json={"event": {"action_type": "SPOKE_LOGIN_SUCCESS", "actor_username": "alice"}},
        )
        assert bad_res.status_code == 401

        no_key_res = client.post(
            "/api/v1/logs/ingest",
            headers={"X-Spoke-App-Code": spoke_code},
            json={"event": {"action_type": "SPOKE_LOGIN_SUCCESS", "actor_username": "alice"}},
        )
        assert no_key_res.status_code == 401

        ext_id = f"ext-{uid}-1"
        payload = {
            "app_code": spoke_code,
            "events": [
                {
                    "event_id": 4624,
                    "action_type": "SPOKE_LOGIN_SUCCESS",
                    "actor_username": f"alice_{uid}",
                    "target_username": f"alice_{uid}",
                    "status": "SUCCESS",
                    "reason": "SSO Login from Portal",
                    "ip_address": "10.8.0.22",
                    "external_event_id": ext_id,
                    "details": {
                        "auth_provider": "sso",
                        "password": "SuperSecretPassword!",
                        "nested": {"api_key": "raw-secret-key", "safe_field": "ok"},
                    },
                },
                {
                    "action_type": "BREAK_GLASS_ACTIVATED",
                    "actor_username": f"admin_{uid}",
                    "status": "SUCCESS",
                    "reason": "Emergency break-glass drill",
                    "external_event_id": f"ext-{uid}-2",
                },
            ],
        }
        hdrs = {"X-Spoke-App-Code": spoke_code, "X-Management-API-Key": api_key}
        ok_res = client.post("/api/v1/logs/ingest", headers=hdrs, json=payload)
        assert ok_res.status_code == 200, ok_res.text
        data = ok_res.json()
        assert data["accepted"] == 2
        assert data["deduplicated"] == 0
        assert data["source_app_code"] == spoke_code.upper()
        assert set(data["event_ids"]) == {4624, 5601}

        # Re-sending identical external_event_id deduplicates both
        dup_res = client.post("/api/v1/logs/ingest", headers=hdrs, json=payload)
        assert dup_res.status_code == 200
        assert dup_res.json()["accepted"] == 0
        assert dup_res.json()["deduplicated"] == 2

        # Filter by source_app and verify secret redaction
        flt_res = client.get(f"/api/v1/audit-logs?source_app={spoke_code.upper()}", headers=sa_hdrs)
        assert flt_res.status_code == 200
        items = flt_res.json()["items"]
        assert len(items) == 2
        login_item = next(i for i in items if i["event_id"] == 4624)
        parsed_details = json.loads(login_item["details"])
        assert parsed_details["password"] == "***REDACTED***"
        assert parsed_details["nested"]["api_key"] == "***REDACTED***"
        assert parsed_details["nested"]["safe_field"] == "ok"

        # Mode C Outbound Agent Heartbeat logs[] support
        hb_res = client.post(
            "/api/v1/agent/heartbeat",
            headers={"X-Spoke-API-Key": api_key},
            json={
                "app_code": spoke_code,
                "framework_version": "2.20.0",
                "logs": [
                    {
                        "event_id": 4625,
                        "action_type": "SPOKE_LOGIN_FAILED",
                        "actor_username": f"bob_{uid}",
                        "status": "FAILED",
                        "external_event_id": f"ext-{uid}-hb",
                    }
                ],
            },
        )
        assert hb_res.status_code == 200, hb_res.text
        assert hb_res.json()["ingested_logs_count"] == 1
        assert hb_res.json()["latest_framework_version"] == "2.20.0"

        # Ensure Daily Digest does NOT include ingested Spoke logs in CIAM 24h changes
        digest_metrics = asyncio.run(collect_daily_digest_metrics(db))
        digest_actors = {c.get("actor") for c in digest_metrics.get("all_changes", [])}
        assert f"alice_{uid}" not in digest_actors
        assert f"admin_{uid}" not in digest_actors
    finally:
        db.query(IamAuditLog).filter(IamAuditLog.source_app_code == spoke_code.upper()).delete(synchronize_session=False)
        app_row = db.query(ConnectedApplication).filter(ConnectedApplication.app_code == spoke_code).first()
        if app_row:
            db.delete(app_row)
        db.commit()
        db.close()


def test_v220_siem_forwarding_formats_ssrf_guard_udp_roundtrip_and_export():
    """v2.20.0 (Req 4 & 6): SIEM formats, SSRF block, token masking, live UDP delivery & multi-format export."""
    db = SessionLocal()
    existing_setting = None
    original_val = None
    udp_sock = None
    try:
        sa_hdrs = _get_super_admin_headers()
        existing_setting = db.query(SystemSetting).filter(SystemSetting.setting_key == SIEM_SETTING_KEY).first()
        if existing_setting:
            original_val = dict(existing_setting.setting_value)

        # Format unit checks
        sample = {
            "id": 99,
            "event_id": 4624,
            "event_category": "AUTH",
            "severity": "INFO",
            "source_app_code": "CIAM",
            "source_app_name": "Central IAM",
            "actor_username": "chaiwat.n",
            "action_type": "ADMIN_LOGIN_SUCCESS",
            "target_username": "chaiwat.n",
            "ip_address": "10.8.0.14",
            "status": "SUCCESS",
            "reason": "Login OK",
        }
        assert format_event_cef(sample).startswith("CEF:0|WindowAsia|CentralIAM|2.20.0|4624|")
        ecs = format_event_ecs_json(sample)
        assert ecs["ecs"]["version"] == "8.11" and ecs["event"]["code"] == "4624"
        rfc = format_event_rfc5424(sample, payload_format="CEF", facility=10)
        assert rfc.startswith("<86>1 ") and " 4624 [ciam@59999 " in rfc
        hec = format_event_splunk_hec(sample)
        assert hec["sourcetype"] == "windowasia:ciam:audit" and hec["event"]["event"]["code"] == "4624"

        # SSRF block on cloud metadata endpoints
        ssrf_host_res = client.put(
            "/api/v1/audit-logs/siem-config",
            json={"enabled": True, "protocol": "SYSLOG_UDP", "host": "169.254.169.254", "port": 514},
            headers=sa_hdrs,
        )
        assert ssrf_host_res.status_code == 400

        ssrf_url_res = client.put(
            "/api/v1/audit-logs/siem-config",
            json={"enabled": True, "protocol": "HTTP_WEBHOOK", "webhook_url": "http://169.254.169.254/latest/meta-data/"},
            headers=sa_hdrs,
        )
        assert ssrf_url_res.status_code == 400

        # Token masking on save/get
        save_res = client.put(
            "/api/v1/audit-logs/siem-config",
            json={
                "enabled": False,
                "protocol": "HTTP_WEBHOOK",
                "payload_format": "SPLUNK_HEC",
                "webhook_url": "https://siem.example.com/hec",
                "auth_token": "Splunk my-super-secret-hec-token-9999",
            },
            headers=sa_hdrs,
        )
        assert save_res.status_code == 200, save_res.text
        saved_data = save_res.json()
        assert saved_data["has_auth_token"] is True
        assert "auth_token" not in saved_data
        assert "super-secret" not in saved_data["auth_token_masked"]

        # Live local UDP round-trip test via POST /audit-logs/siem-config/test
        udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        udp_sock.bind(("127.0.0.1", 0))
        udp_sock.settimeout(2.0)
        port = udp_sock.getsockname()[1]

        test_res = client.post(
            "/api/v1/audit-logs/siem-config/test",
            json={
                "protocol": "SYSLOG_UDP",
                "payload_format": "CEF",
                "host": "127.0.0.1",
                "port": port,
            },
            headers=sa_hdrs,
        )
        assert test_res.status_code == 200, test_res.text
        assert test_res.json()["success"] is True

        raw_packet, _ = udp_sock.recvfrom(8192)
        decoded = raw_packet.decode("utf-8")
        assert "CEF:0|WindowAsia|CentralIAM|2.20.0|5504|" in decoded
        assert "SIEM_TEST_DELIVERY" in decoded

        # Multi-format export checks
        for fmt, expected_token in (("csv", "Event ID"), ("json", '"ecs"'), ("cef", "CEF:0|WindowAsia|CentralIAM|2.20.0|")):
            exp_res = client.get(f"/api/v1/audit-logs/export?format={fmt}", headers=sa_hdrs)
            assert exp_res.status_code == 200
            assert expected_token in exp_res.text

        # Framework version v2.20.0 spec check
        assert CURRENT_SPOKE_FRAMEWORK_VERSION == "2.20.0"
        spec_res = client.get("/api/v1/applications/spec/download", headers=sa_hdrs)
        assert spec_res.status_code == 200
        assert "/api/v1/logs/ingest" in spec_res.text
        assert "2.20.0" in spec_res.text
    finally:
        if udp_sock is not None:
            udp_sock.close()
        db.query(IamAuditLog).filter(IamAuditLog.action_type.in_(["SIEM_CONFIG_UPDATED", "SIEM_TEST_DELIVERY"])).delete(synchronize_session=False)
        setting_row = db.query(SystemSetting).filter(SystemSetting.setting_key == SIEM_SETTING_KEY).first()
        if original_val is not None and setting_row is not None:
            setting_row.setting_value = original_val
        elif setting_row is not None and original_val is None:
            db.delete(setting_row)
        db.commit()
        invalidate_siem_config_cache()
        db.close()


def test_v220_audit_kpi_filters_dmy_dates_and_related_events():
    """Verify DD/MM/YYYY date parsing, multi-value KPI filters, SPOKES_ONLY, and related event correlation."""
    from datetime import datetime, timedelta, timezone

    db = SessionLocal()
    tag = uuid.uuid4().hex[:6]
    corr_ip = "203.0.113.77"
    corr_user = f"corr_user_{tag}"
    other_ip = "198.51.100.42"
    other_user = f"other_user_{tag}"
    base_dt = datetime(2026, 12, 20, 10, 0, 0, tzinfo=timezone.utc)
    created_ids = []
    try:
        sa_hdrs = _get_super_admin_headers()

        def _add_log(**kwargs) -> IamAuditLog:
            row = IamAuditLog(**kwargs)
            db.add(row)
            db.flush()
            created_ids.append(row.id)
            return row

        l_fail_1 = _add_log(
            actor_username=corr_user,
            action_type="USER_LOGIN_FAILED",
            target_username=corr_user,
            affected_app_code="CIAM",
            execution_mode="PORTAL_AUTH",
            reason=f"bad pwd 1 {tag}",
            ip_address=corr_ip,
            status="FAILED",
            severity="MEDIUM",
            created_at=base_dt - timedelta(minutes=3),
        )
        l_fail_2 = _add_log(
            actor_username=corr_user,
            action_type="USER_LOGIN_FAILED",
            target_username=corr_user,
            affected_app_code="CIAM",
            execution_mode="PORTAL_AUTH",
            reason=f"bad pwd 2 {tag}",
            ip_address=corr_ip,
            status="FAILED",
            severity="MEDIUM",
            created_at=base_dt - timedelta(minutes=2),
        )
        l_threat = _add_log(
            actor_username="THREAT_ENGINE",
            action_type="THREAT_PATTERN_DETECTED",
            target_username=corr_user,
            affected_app_code="CIAM",
            execution_mode="SECURITY_WATCH",
            reason=f"brute force {tag}",
            ip_address=corr_ip,
            status="SUCCESS",
            severity="HIGH",
            event_id=5505,
            event_category="SYSTEM_ALERT",
            details=json.dumps({"ip_address": corr_ip, "target_username": corr_user}),
            created_at=base_dt,
        )
        l_success = _add_log(
            actor_username=corr_user,
            action_type="SPOKE_LOGIN_SUCCESS",
            target_username=corr_user,
            source_app_code="APEX",
            source_app_name="APEX App",
            affected_app_code="APEX",
            execution_mode="SPOKE_INGEST",
            reason=f"login ok {tag}",
            ip_address=corr_ip,
            status="SUCCESS",
            severity="INFO",
            created_at=base_dt + timedelta(minutes=1),
        )
        l_partial = _add_log(
            actor_username=f"admin:{other_user}",
            action_type="TELEGRAM_HEALTH_ALERT",
            target_username="TELEGRAM_GROUP",
            affected_app_code="CIAM",
            execution_mode="AUTO_SCHEDULED",
            reason=f"partial fail {tag}",
            ip_address=other_ip,
            status="PARTIAL_FAILED",
            severity="CRITICAL",
            created_at=base_dt + timedelta(minutes=2),
        )
        l_unrelated = _add_log(
            actor_username=other_user,
            action_type="USER_LOGOUT",
            target_username=other_user,
            affected_app_code="CIAM",
            execution_mode="PORTAL_AUTH",
            reason=f"unrelated {tag}",
            ip_address=other_ip,
            status="SUCCESS",
            severity="INFO",
            created_at=base_dt + timedelta(minutes=5),
        )
        l_outside_date = _add_log(
            actor_username=corr_user,
            action_type="USER_LOGIN_FAILED",
            target_username=corr_user,
            affected_app_code="CIAM",
            execution_mode="PORTAL_AUTH",
            reason=f"old fail {tag}",
            ip_address=corr_ip,
            status="FAILED",
            severity="MEDIUM",
            created_at=base_dt - timedelta(days=5),
        )
        db.commit()

        # 1) DD/MM/YYYY date bounds match YYYY-MM-DD identically (in Asia/Bangkok: 20/12/2026)
        r_dmy = client.get(
            f"/api/v1/audit-logs?search={tag}&date_from=20/12/2026&date_to=20/12/2026",
            headers=sa_hdrs,
        )
        assert r_dmy.status_code == 200, r_dmy.text
        dmy_ids = {i["id"] for i in r_dmy.json()["items"]}
        assert l_outside_date.id not in dmy_ids
        assert {l_fail_1.id, l_fail_2.id, l_threat.id, l_success.id, l_partial.id, l_unrelated.id} == dmy_ids

        # 2) Multi-value severity filter (HIGH,CRITICAL) + include_related=true
        r_high = client.get(
            f"/api/v1/audit-logs?search={tag}&severity=HIGH,CRITICAL&include_related=true&related_window_minutes=30",
            headers=sa_hdrs,
        )
        assert r_high.status_code == 200, r_high.text
        high_items = r_high.json()["items"]
        assert {i["id"] for i in high_items} == {l_threat.id, l_partial.id}

        threat_row = next(i for i in high_items if i["id"] == l_threat.id)
        rel_ids = {r["id"] for r in threat_row["related_events"]}
        assert {l_fail_1.id, l_fail_2.id, l_success.id}.issubset(rel_ids)
        assert l_unrelated.id not in rel_ids
        assert l_outside_date.id not in rel_ids
        assert threat_row["related_count"] >= 3
        first_rel = next(r for r in threat_row["related_events"] if r["id"] == l_fail_1.id)
        assert "IP เดียวกัน" in first_rel["relation_reasons"]
        assert first_rel["time_delta_seconds"] == -180

        # 3) Multi-value status filter (FAILED,ERROR,PARTIAL_FAILED)
        r_fail = client.get(
            f"/api/v1/audit-logs?search={tag}&status=FAILED,ERROR,PARTIAL_FAILED",
            headers=sa_hdrs,
        )
        assert r_fail.status_code == 200, r_fail.text
        fail_ids = {i["id"] for i in r_fail.json()["items"]}
        assert {l_fail_1.id, l_fail_2.id, l_partial.id, l_outside_date.id} == fail_ids

        # 4) SPOKES_ONLY filter
        r_spoke = client.get(
            f"/api/v1/audit-logs?search={tag}&source_app=SPOKES_ONLY",
            headers=sa_hdrs,
        )
        assert r_spoke.status_code == 200, r_spoke.text
        assert {i["id"] for i in r_spoke.json()["items"]} == {l_success.id}

        # 5) Dedicated GET /api/v1/audit-logs/{log_id}/related endpoint
        r_rel = client.get(
            f"/api/v1/audit-logs/{l_threat.id}/related?window_minutes=30&limit=20",
            headers=sa_hdrs,
        )
        assert r_rel.status_code == 200, r_rel.text
        rel_data = r_rel.json()
        assert rel_data["anchor"]["id"] == l_threat.id
        assert rel_data["window_minutes"] == 30
        assert any(corr_ip in c for c in rel_data["correlation_criteria"])
        assert {r["id"] for r in rel_data["related_events"]} == {l_fail_1.id, l_fail_2.id, l_success.id}

        # 6) 404 for missing log ID
        r_404 = client.get("/api/v1/audit-logs/999999999/related", headers=sa_hdrs)
        assert r_404.status_code == 404
    finally:
        if created_ids:
            db.query(IamAuditLog).filter(IamAuditLog.id.in_(created_ids)).delete(synchronize_session=False)
            db.commit()
        db.close()
