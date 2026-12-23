import asyncio
import base64
import json
from datetime import date

import httpx
import pytest
from fastapi.testclient import TestClient

from app.connectors.humansoft import (
    HumanSoftConnector,
    HumanSoftIncompleteDataError,
    HumanSoftRateLimitError,
    encode_company_id_base64,
    resolve_humansoft_base_url,
)
from app.core.database import SessionLocal
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models.hr_offboarding import HrApiSyncRun, HrEmployeeSnapshot
from app.models.identity import MasterIdentity
from app.models.setting import SystemSetting
from app.models.user import AdminUser
from app.services.daily_digest_service import collect_daily_digest_metrics, render_daily_digest_html
from app.services.humansoft_sync_service import (
    HUMANSOFT_CONFIG_KEY,
    _decrypt_api_key,
    confirm_humansoft_snapshot_link,
    dismiss_humansoft_snapshot,
    enforce_humansoft_pending_disable,
    run_humansoft_sync,
    save_humansoft_config,
)


def _auth_header(username: str) -> dict:
    token = create_access_token(subject=username)
    return {"Authorization": f"Bearer {token}"}


def _ensure_user(db, username: str, role: str, is_active: bool = True) -> AdminUser:
    user = db.query(AdminUser).filter_by(username=username).first()
    if not user:
        user = AdminUser(
            username=username,
            hashed_password=hash_password("Passw0rd!234"),
            full_name=f"Test {role}",
            email=f"{username}@windowasia.com",
            role=role,
            is_active=is_active,
        )
        db.add(user)
    else:
        user.role = role
        user.is_active = is_active
        user.session_revoked_before = None
    db.commit()
    return user


def _cleanup_humansoft_data(db):
    db.query(HrEmployeeSnapshot).delete()
    db.query(HrApiSyncRun).delete()
    db.query(SystemSetting).filter_by(setting_key=HUMANSOFT_CONFIG_KEY).delete()
    db.commit()


def test_humansoft_config_encryption_masking_and_rbac():
    db = SessionLocal()
    try:
        _cleanup_humansoft_data(db)
        _ensure_user(db, "hs_super", "SUPER_ADMIN")
        _ensure_user(db, "hs_helpdesk", "IT_HELPDESK")
        _ensure_user(db, "hs_auditor", "AUDITOR")
        _ensure_user(db, "hs_portal", "PORTAL_USER")

        client = TestClient(app)
        secret_key = "hs-live-secret-subscription-key-987654321"

        # Non-admin roles MUST be blocked with 403 on config GET/PUT & test-connection
        for uname in ("hs_helpdesk", "hs_auditor", "hs_portal"):
            h = _auth_header(uname)
            assert client.get("/api/v1/hr-offboarding/humansoft/config", headers=h).status_code == 403
            assert client.put("/api/v1/hr-offboarding/humansoft/config", json={"enabled": True}, headers=h).status_code == 403
            assert client.post("/api/v1/hr-offboarding/humansoft/test-connection", json={}, headers=h).status_code == 403

        admin_h = _auth_header("hs_super")
        res = client.put(
            "/api/v1/hr-offboarding/humansoft/config",
            json={
                "enabled": True,
                "schedule_enabled": False,
                "environment": "UAT",
                "api_key": secret_key,
                "company_id": "WA-COMP-01",
                "schedule_times": ["08:00", "16:00"],
            },
            headers=admin_h,
        )
        assert res.status_code == 200
        body = res.json()
        assert body["enabled"] is True
        assert body["sync_mode"] == "SHADOW_NOTIFY_ONLY"
        assert body["has_api_key"] is True
        assert secret_key not in json.dumps(body)
        assert body["api_key_masked"].startswith("hs-l")
        assert body["company_id_base64"] == encode_company_id_base64("WA-COMP-01")

        # Verify Fernet encrypted at rest in DB (not plaintext)
        setting = db.query(SystemSetting).filter_by(setting_key=HUMANSOFT_CONFIG_KEY).first()
        assert setting is not None
        encrypted_val = setting.setting_value["api_key_encrypted"]
        assert encrypted_val
        assert secret_key not in encrypted_val
        assert _decrypt_api_key(encrypted_val) == secret_key

        # Reject invalid environment outside PROD/UAT allowlist
        bad_env = client.put(
            "/api/v1/hr-offboarding/humansoft/config",
            json={"environment": "http://169.254.169.254"},
            headers=admin_h,
        )
        assert bad_env.status_code == 400
    finally:
        _cleanup_humansoft_data(db)
        db.close()


def test_connector_base64_company_id_raw_emp_code_and_ignores_employee_status():
    async def _run():
        captured_requests = []

        def handler(request: httpx.Request) -> httpx.Response:
            captured_requests.append(request)
            assert request.headers.get("Ocp-Apim-Subscription-Key") == "test-key"
            assert request.headers.get("Accept") == "application/json"

            if request.url.path.endswith("/get-employee-list"):
                page = int(request.url.params.get("_PAGE", "1"))
                flag = request.url.params.get("sys_del_flag")
                expected_b64 = base64.b64encode(b"WA-RAW-99").decode("ascii")
                assert request.url.params.get("company_id") == expected_b64
                assert request.url.params.get("sort_by") == "employee_code"
                assert request.url.params.get("sort_order") == "ASC"
                if flag == "N":
                    if page == 1:
                        return httpx.Response(
                            200,
                            json={
                                "code": 200,
                                "payload": [{
                                    "employee_id": "HS-001",
                                    "employee_code": "000101",
                                    "employee_name": "สมชาย",
                                    "employee_last_name": "ใจดี",
                                    "company_id": "WA-RAW-99",
                                    "begin_dt": "2026-12-20",
                                    "employee_status": "โสด",
                                }],
                                "_PAGINATION": {"_TOTAL_RECORDS": 2, "_PAGE": 1, "_NUMBER_PER_PAGE": 1},
                            },
                            headers={"X-RateLimit-Remaining": "49"},
                        )
                    return httpx.Response(
                        200,
                        json={
                            "code": 200,
                            "payload": [{
                                "employee_id": "HS-002",
                                "employee_code": "000102",
                                "employee_name": "สมหญิง",
                                "employee_last_name": "ทดสอบ",
                                "company_id": "WA-RAW-99",
                                "begin_dt": "2024-01-01",
                                "employee_status": "สมรส",
                            }],
                            "_PAGINATION": {"_TOTAL_RECORDS": 2, "_PAGE": 2, "_NUMBER_PER_PAGE": 1},
                        },
                    )
                return httpx.Response(
                    200,
                    json={"code": 200, "payload": [], "_PAGINATION": {"_TOTAL_RECORDS": 0}},
                )

            if request.url.path.endswith("/get-employee-info"):
                # employee_code MUST be raw (NOT Base64)
                assert request.url.params.get("employee_code") == "000101"
                return httpx.Response(
                    200,
                    json={
                        "code": 200,
                        "payload": {
                            "profile": {
                                "employee_id": "HS-001",
                                "employee_code": "000101",
                                "company_id": "WA-RAW-99",
                                "effective_dt": "2024-06-01",
                                "begin_dt": "2024-06-01",
                                "signout_dt": "2026-12-26",
                                "employee_status": "โสด",
                            }
                        },
                    },
                )
            return httpx.Response(404)

        assert resolve_humansoft_base_url("PROD") == "https://openapi.humansoft.co.th"
        assert resolve_humansoft_base_url("UAT") == "https://openapi.humansoft.co.th/uat"

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            conn = HumanSoftConnector(
                api_key="test-key",
                environment="PROD",
                company_id="WA-RAW-99",
                page_size=10,
                page_delay_seconds=0.0,
                client=client,
            )
            all_n = await conn.fetch_all_employees("N")
            assert len(all_n["records"]) == 2
            assert all_n["total_records"] == 2
            assert "employee_status" not in all_n["records"][0]
            assert all_n["rate_limits"].get("x-ratelimit-remaining") == "49"

            info = await conn.get_employee_info("000101")
            assert info["signout_dt"] == "2026-12-26"
            assert "employee_status" not in info

    asyncio.run(_run())


def test_connector_fail_closed_on_incomplete_pagination_and_429_retry():
    async def _run():
        # 1. Incomplete pagination aborts fail-closed
        def incomplete_handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "code": 200,
                    "payload": [{"employee_id": "HS-1", "employee_code": "001", "company_id": "WA"}],
                    "_PAGINATION": {"_TOTAL_RECORDS": 5, "_PAGE": 1, "_NUMBER_PER_PAGE": 100},
                },
            )

        async def no_sleep(_secs: float):
            return None

        async with httpx.AsyncClient(transport=httpx.MockTransport(incomplete_handler)) as client:
            conn = HumanSoftConnector(
                api_key="k",
                environment="UAT",
                company_id="WA",
                page_delay_seconds=0.0,
                client=client,
                sleep_fn=no_sleep,
            )
            with pytest.raises(HumanSoftIncompleteDataError):
                await conn.fetch_all_employees("Y")

        # 2. 429 retry succeeds on 2nd attempt honoring Retry-After
        attempts = {"count": 0}
        slept = []

        async def record_sleep(secs: float):
            slept.append(secs)

        def retry_handler(request: httpx.Request) -> httpx.Response:
            attempts["count"] += 1
            if attempts["count"] == 1:
                return httpx.Response(429, headers={"Retry-After": "1"})
            return httpx.Response(
                200,
                json={"code": 200, "payload": [], "_PAGINATION": {"_TOTAL_RECORDS": 0}},
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(retry_handler)) as client:
            conn = HumanSoftConnector(
                api_key="k",
                environment="UAT",
                company_id="WA",
                page_delay_seconds=0.0,
                client=client,
                sleep_fn=record_sleep,
            )
            res = await conn.fetch_all_employees("N")
            assert res["total_records"] == 0
            assert attempts["count"] == 2
            assert slept == [1.0]

        # 3. Exhausted 429 raises HumanSoftRateLimitError
        def always_429(request: httpx.Request) -> httpx.Response:
            return httpx.Response(429, headers={"Retry-After": "1"})

        async with httpx.AsyncClient(transport=httpx.MockTransport(always_429)) as client:
            conn = HumanSoftConnector(
                api_key="k",
                environment="UAT",
                company_id="WA",
                page_delay_seconds=0.0,
                client=client,
                sleep_fn=record_sleep,
            )
            with pytest.raises(HumanSoftRateLimitError):
                await conn.fetch_all_employees("Y")

    asyncio.run(_run())


def test_shadow_sync_safety_matching_exceptions_rehire_newhire_and_digest():
    async def _run():
        db = SessionLocal()
        try:
            _cleanup_humansoft_data(db)
            save_humansoft_config(
                db,
                {
                    "enabled": True,
                    "schedule_enabled": False,
                    "environment": "UAT",
                    "api_key": "hs-test-key-12345678",
                    "company_id": "WA01",
                    "notify_telegram": False,
                    "notify_web_push": False,
                    "include_in_daily_digest": True,
                },
                actor_username="hs_super",
            )

            # Seed MasterIdentities
            def _mk_ident(username, emp_id, full_th, comp_id=None, ext_id=None, is_exc=False, exc_type=None):
                existing = db.query(MasterIdentity).filter_by(username=username).first()
                if existing:
                    db.delete(existing)
                    db.commit()
                ident = MasterIdentity(
                    username=username,
                    full_name=username,
                    full_name_th=full_th,
                    employee_id=emp_id,
                    hr_company_id=comp_id,
                    hr_external_id=ext_id,
                    is_active_in_ad=True,
                    hr_status="ACTIVE",
                    is_approved_exception=is_exc,
                    exception_type=exc_type,
                )
                db.add(ident)
                db.commit()
                db.refresh(ident)
                return ident

            resigned_ident = _mk_ident("hs.resign1", "HS-E01", "สมชาย ลาออก", comp_id="WA01", ext_id="H1")
            exempt_ident = _mk_ident("hs.exempt1", "HS-E02", "บริการ พิเศษ", comp_id="WA01", ext_id="H2", is_exc=True, exc_type="SERVICE_ACCOUNT")
            name_only_ident = _mk_ident("hs.nameonly", "DIFF-999", "เหมือนแต่ชื่อ", comp_id=None, ext_id=None)
            rehire_ident = _mk_ident("hs.rehire1", "HS-E04", "กลับเข้าทำงาน", comp_id="WA01", ext_id="H4")
            review_ident = _mk_ident("hs.review1", "HS-E05", "รอยืนยัน ผูกบัญชี", comp_id=None, ext_id=None)

            def mock_handler(request: httpx.Request) -> httpx.Response:
                if request.url.path.endswith("/get-employee-list"):
                    flag = request.url.params.get("sys_del_flag")
                    if flag == "N":
                        return httpx.Response(200, json={
                            "code": 200,
                            "payload": [
                                {"employee_id": "H4", "employee_code": "HS-E04", "employee_name": "กลับเข้าทำงาน", "company_id": "WA01", "begin_dt": "2026-12-15"},
                                {"employee_id": "H_NEW", "employee_code": "HS-NEW1", "employee_name": "พนักงานใหม่", "company_id": "WA01", "begin_dt": date.today().isoformat()},
                            ],
                            "_PAGINATION": {"_TOTAL_RECORDS": 2},
                        })
                    return httpx.Response(200, json={
                        "code": 200,
                        "payload": [
                            {"employee_id": "H1", "employee_code": "HS-E01", "employee_name": "สมชาย ลาออก", "company_id": "WA01"},
                            {"employee_id": "H2", "employee_code": "HS-E02", "employee_name": "บริการ พิเศษ", "company_id": "WA01"},
                            {"employee_id": "H3", "employee_code": "HS-E03", "employee_name": "เหมือนแต่ชื่อ", "company_id": "WA01"},
                            {"employee_id": "H4", "employee_code": "HS-E04", "employee_name": "กลับเข้าทำงาน", "company_id": "WA01"},
                            {"employee_id": "H5", "employee_code": "HS-E05", "employee_name": "รอยืนยัน ผูกบัญชี", "company_id": "WA01"},
                        ],
                        "_PAGINATION": {"_TOTAL_RECORDS": 5},
                    })
                if request.url.path.endswith("/get-employee-info"):
                    code = request.url.params.get("employee_code")
                    return httpx.Response(200, json={
                        "code": 200,
                        "payload": {"profile": {"employee_code": code, "signout_dt": "2026-12-20", "begin_dt": "2024-01-01"}},
                    })
                return httpx.Response(404)

            async with httpx.AsyncClient(transport=httpx.MockTransport(mock_handler)) as client:
                conn = HumanSoftConnector(
                    api_key="hs-test-key-12345678",
                    environment="UAT",
                    company_id="WA01",
                    page_delay_seconds=0.0,
                    client=client,
                )
                run_out = await run_humansoft_sync(db, triggered_by="TEST", connector_override=conn)

            assert run_out["status"] == "SUCCESS"
            assert run_out["active_fetched"] == 2
            assert run_out["resigned_fetched"] == 5
            assert run_out["pending_disable_count"] == 2  # HS-E01 (confirmed) + HS-E05 (needs_review)
            assert run_out["new_hire_count"] == 1
            assert run_out["rehire_conflict_count"] == 1
            assert run_out["exception_exempt_count"] == 1

            # Critical Shadow Rule: NO identity was auto-disabled during sync!
            for ident_obj in (resigned_ident, exempt_ident, name_only_ident, rehire_ident, review_ident):
                db.refresh(ident_obj)
                assert ident_obj.is_active_in_ad is True
                assert ident_obj.hr_status == "ACTIVE"

            # Name-only row MUST NOT match DIFF-999
            snap_name_only = db.query(HrEmployeeSnapshot).filter_by(employee_code="HS-E03").first()
            assert snap_name_only.matched_identity_id is None
            assert snap_name_only.link_status == "UNLINKED"

            # Re-hire conflict MUST be flagged REHIRE_CONFLICT (never PENDING_DISABLE)
            snap_rehire = db.query(HrEmployeeSnapshot).filter_by(employee_code="HS-E04").first()
            assert snap_rehire.anomaly_status == "REHIRE_CONFLICT"

            # Exception exempt MUST be preserved
            snap_exempt = db.query(HrEmployeeSnapshot).filter_by(employee_code="HS-E02").first()
            assert snap_exempt.anomaly_status == "EXCEPTION_EXEMPT"

            # Resigned matched row has signout_dt confirmed from get-employee-info
            snap_resigned = db.query(HrEmployeeSnapshot).filter_by(employee_code="HS-E01").first()
            assert snap_resigned.anomaly_status == "PENDING_DISABLE"
            assert snap_resigned.signout_dt == date(2026, 12, 20)

            # Daily digest includes HumanSoft summary when enabled
            metrics = await collect_daily_digest_metrics(db)
            assert metrics["humansoft_sync"] is not None
            assert metrics["humansoft_sync"]["counts"]["pending_disable"] == 2
            html_out = render_daily_digest_html(metrics)
            assert "HumanSoft" in html_out

            # Explicit IT confirmation: link HS-E05 then dismiss new hire, then enforce HS-E01
            snap_review = db.query(HrEmployeeSnapshot).filter_by(employee_code="HS-E05").first()
            linked = confirm_humansoft_snapshot_link(db, snap_review.id, review_ident.id, "hs_super")
            assert linked["link_status"] == "CONFIRMED"
            db.refresh(review_ident)
            assert review_ident.hr_company_id == "WA01"
            assert review_ident.hr_external_id == "H5"
            assert review_ident.is_active_in_ad is True  # still not disabled until IT clicks enforce

            snap_new = db.query(HrEmployeeSnapshot).filter_by(employee_code="HS-NEW1").first()
            assert snap_new.anomaly_status == "NEW_HIRE"
            dismissed = dismiss_humansoft_snapshot(db, snap_new.id, "hs_super", reason="รับทราบแล้ว")
            assert dismissed["anomaly_status"] == "DISMISSED"

            # Explicit enforce blocks SSO/hr_status and resolves snapshot
            enforce_res = await enforce_humansoft_pending_disable(db, snap_resigned.id, "hs_super")
            assert enforce_res["status"] == "AUTO_BLOCKED"
            db.refresh(resigned_ident)
            db.refresh(snap_resigned)
            assert resigned_ident.hr_status == "RESIGNED"
            assert snap_resigned.anomaly_status == "RESOLVED"

            # Subsequent incomplete API failure MUST abort fail-closed without wiping existing snapshots
            def fail_handler(request: httpx.Request) -> httpx.Response:
                return httpx.Response(500, text="HumanSoft Down")

            async with httpx.AsyncClient(transport=httpx.MockTransport(fail_handler)) as client:
                bad_conn = HumanSoftConnector(
                    api_key="hs-test-key-12345678",
                    environment="UAT",
                    company_id="WA01",
                    page_delay_seconds=0.0,
                    client=client,
                )
                fail_run = await run_humansoft_sync(db, triggered_by="TEST", connector_override=bad_conn)

            assert fail_run["status"] == "FAILED"
            assert db.query(HrEmployeeSnapshot).count() == 6  # all snapshots preserved intact
            db.refresh(review_ident)
            assert review_ident.is_active_in_ad is True
        finally:
            for uname in ("hs.resign1", "hs.exempt1", "hs.nameonly", "hs.rehire1", "hs.review1"):
                u = db.query(MasterIdentity).filter_by(username=uname).first()
                if u:
                    db.delete(u)
            db.commit()
            _cleanup_humansoft_data(db)
            db.close()

    asyncio.run(_run())
