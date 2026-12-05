import asyncio
import io
import json
from datetime import date, datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import func

from app.core.database import SessionLocal
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models.application import ConnectedApplication, SpokePendingCommand
from app.models.audit import IamAuditLog
from app.models.hr_offboarding import HrResignationBatch, HrResignationRecord
from app.models.identity import MasterIdentity
from app.models.mapping import AppAccountMapping
from app.models.setting import SystemSetting
from app.models.user import AdminUser
from app.services.hr_offboarding_service import (
    clear_hr_resignation_block,
    commit_hr_resignation_batch,
    create_hr_resignation_preview,
    get_hr_offboarding_config,
    import_hr_master_seed,
    link_hr_record_to_identity,
    normalize_thai_name,
    parse_flexible_date,
    process_due_hr_resignations,
    save_hr_offboarding_config,
)
from app.services.oidc_service import verify_employee_credentials
from app.services.reconciliation import find_account_discrepancies
from app.services.scheduler import _sync_admin_user_status_from_ad

client = TestClient(app)


def _make_xlsx_bytes(rows_data: list[list]) -> bytes:
    wb = Workbook()
    ws = wb.active
    for r in rows_data:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def test_thai_normalizer_and_flexible_date_parser():
    assert normalize_thai_name("นายสมชาย   ใจดี") == "สมชาย ใจดี"
    assert normalize_thai_name("น.ส. สมหญิง รักงาน") == "สมหญิง รักงาน"
    assert normalize_thai_name("ว่าที่ ร.ต. กิตติพงษ์ แซ่ตั้ง") == "กิตติพงษ์ แซ่ตั้ง"

    assert parse_flexible_date("05/12/2569") == date(2026, 12, 5)
    assert parse_flexible_date("5 ธ.ค. 2569") == date(2026, 12, 5)
    assert parse_flexible_date("2026-12-01") == date(2026, 12, 1)
    assert parse_flexible_date("15/01/69") == date(2026, 1, 15)
    assert parse_flexible_date(date(2026, 11, 30)) == date(2026, 11, 30)


def test_hr_excel_order_independent_preview_and_auto_enforce_with_mode_a_and_c():
    db = SessionLocal()
    uname1 = "hr.test.emp1"
    uname2 = "hr.test.emp2"
    uname_review = "hr.test.review"
    app_a_code = "hr_test_mode_a"
    app_c_code = "hr_test_mode_c"
    prev_cfg_val = None
    batch_id = None

    try:
        prev_setting = db.query(SystemSetting).filter_by(setting_key="hr_offboarding_config").first()
        if prev_setting:
            prev_cfg_val = dict(prev_setting.setting_value) if prev_setting.setting_value else None

        save_hr_offboarding_config(db, {
            "auto_block_on_100_match": True,
            "circuit_breaker_min_count": 10,
            "circuit_breaker_max_ratio": 0.10,
            "notify_telegram": True,
            "notify_web_push": True,
            "saved_column_preset": {},
        })

        # Cleanup pre-existing (explicitly delete AppAccountMapping before MasterIdentity/ConnectedApplication for SQLite FK safety)
        for u in (uname1, uname2, uname_review):
            db.query(AppAccountMapping).filter(func.lower(AppAccountMapping.app_username) == u).delete(synchronize_session=False)
            db.query(AdminUser).filter(func.lower(AdminUser.username) == u).delete(synchronize_session=False)
            db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == u).delete(synchronize_session=False)
        old_apps = db.query(ConnectedApplication).filter(ConnectedApplication.app_code.in_([app_a_code, app_c_code])).all()
        for oa in old_apps:
            db.query(AppAccountMapping).filter(AppAccountMapping.application_id == oa.id).delete(synchronize_session=False)
            db.delete(oa)
        db.query(SpokePendingCommand).filter(SpokePendingCommand.app_code == app_c_code).delete(synchronize_session=False)
        db.commit()

        app_a = ConnectedApplication(
            app_code=app_a_code,
            app_name="HR Test Mode A App",
            connector_type="REST_API",
            base_url="https://mock-spoke-a.windowasia.com",
            api_key="test_key_a",
            is_active=True,
            sso_enabled=True,
        )
        app_c = ConnectedApplication(
            app_code=app_c_code,
            app_name="HR Test Mode C App",
            connector_type="SSO_ONLY",
            base_url="https://mock-spoke-c.wa.net",
            is_active=True,
            sso_enabled=True,
        )
        db.add_all([app_a, app_c])
        db.flush()

        ident1 = MasterIdentity(
            employee_id="WA9001",
            username=uname1,
            full_name="Test Employee One",
            full_name_th="สมชาย ทดสอบหนึ่ง",
            department="IT",
            is_active_in_ad=True,
        )
        ident2 = MasterIdentity(
            employee_id="WA9002",
            username=uname2,
            full_name="Test Employee Two",
            full_name_th="สมหญิง ทดสอบสอง",
            department="PU",
            is_active_in_ad=True,
        )
        ident_rev = MasterIdentity(
            employee_id="WA9003",
            username=uname_review,
            full_name="Somsak Phonetic",
            department="Sales",
            is_active_in_ad=True,
        )
        db.add_all([ident1, ident2, ident_rev])
        db.flush()

        admin1 = AdminUser(
            username=uname1,
            email=f"{uname1}@windowasia.com",
            full_name="Test Employee One",
            hashed_password=hash_password("Wa@Test2026!"),
            role="PORTAL_USER",
            is_active=True,
        )
        db.add(admin1)

        m_a = AppAccountMapping(
            identity_id=ident1.id,
            application_id=app_a.id,
            app_username=uname1,
            is_active_in_app=True,
        )
        m_c = AppAccountMapping(
            identity_id=ident1.id,
            application_id=app_c.id,
            app_username=uname1,
            is_active_in_app=True,
        )
        db.add_all([m_a, m_c])
        db.commit()

        # Shuffled columns with leading report title rows (Humansoft-like)
        yesterday_be = (date.today() - timedelta(days=1))
        yesterday_str = f"{yesterday_be.day:02d}/{yesterday_be.month:02d}/{yesterday_be.year + 543}"
        future_date = (date.today() + timedelta(days=10)).isoformat()
        xlsx_bytes = _make_xlsx_bytes([
            ["รายงานสรุปพนักงานลาออก บริษัท วินโดว์ เอเชีย จำกัด (มหาชน)"],
            [],
            ["วันที่ลาออก", "ฝ่าย", "นามสกุล", "ชื่อ", "รหัสพนักงาน"],
            [yesterday_str, "IT", "ทดสอบหนึ่ง", "นายสมชาย", "WA9001"],       # 100% by emp_id, due -> AUTO_BLOCK
            [future_date, "PU", "ทดสอบสอง", "นางสาวสมหญิง", ""],             # 100% by Thai name, future -> SCHEDULED
            [yesterday_str, "Sales", "ไม่ตรงรหัส", "สมศักดิ์", "WA99999"],   # <100% -> NEEDS_REVIEW / UNMATCHED
        ])

        preview = create_hr_resignation_preview(
            db=db,
            file_bytes=xlsx_bytes,
            filename="humansoft_shuffled.xlsx",
            uploaded_by="admin",
        )
        batch_id = preview["batch"]["id"]
        assert preview["batch"]["total_rows"] == 3
        assert preview["batch"]["matched_exact_count"] == 2
        assert preview["batch"]["column_mapping"]["employee_id"] == "รหัสพนักงาน"
        assert preview["batch"]["column_mapping"]["resignation_date"] == "วันที่ลาออก"

        rec1 = preview["records"][0]
        rec2 = preview["records"][1]
        rec3 = preview["records"][2]
        assert rec1["match_confidence"] == 100
        assert rec1["match_method"] == "EMPLOYEE_ID"
        assert rec1["enforcement_status"] == "READY_AUTO_BLOCK"
        assert rec2["match_confidence"] == 100
        assert rec2["match_method"] == "THAI_FULL_NAME"
        assert rec2["enforcement_status"] == "READY_SCHEDULE"
        assert rec3["match_confidence"] < 100

        with (
            patch("app.services.telegram_service.get_health_monitor_config", return_value={"bot_token": "fake_tok", "chat_id": "12345"}),
            patch("app.services.telegram_service.send_telegram_message", new_callable=AsyncMock, return_value=(True, "OK")) as mock_tg,
        ):
            commit_res = asyncio.run(commit_hr_resignation_batch(
                db=db,
                batch_id=batch_id,
                actor_username="admin",
                client_ip="127.0.0.1",
                auto_enforce_exact=True,
                force_override_circuit_breaker=False,
                save_column_preset=True,
                immediate_on_same_day=True,
            ))

        assert commit_res["enforced_count"] == 1
        assert commit_res["scheduled_count"] == 1
        assert commit_res["circuit_breaker_blocked"] is False
        assert mock_tg.called is True

        db.expire_all()
        ident1_after = db.query(MasterIdentity).filter(MasterIdentity.id == ident1.id).first()
        ident2_after = db.query(MasterIdentity).filter(MasterIdentity.id == ident2.id).first()
        admin1_after = db.query(AdminUser).filter(AdminUser.id == admin1.id).first()
        m_a_after = db.query(AppAccountMapping).filter(AppAccountMapping.id == m_a.id).first()
        m_c_after = db.query(AppAccountMapping).filter(AppAccountMapping.id == m_c.id).first()

        assert ident1_after.hr_status == "RESIGNED"
        assert admin1_after.is_active is False
        assert m_a_after.is_active_in_app is False
        assert m_a_after.is_status_locked is True
        assert m_a_after.status_origin == "HR_OFFBOARDING"
        assert m_c_after.is_active_in_app is False
        assert m_c_after.is_status_locked is True
        assert ident2_after.hr_status == "RESIGNED_PENDING"

        # Mode C command queued
        cmd = db.query(SpokePendingCommand).filter(
            SpokePendingCommand.app_code == app_c_code,
            SpokePendingCommand.username == uname1,
            SpokePendingCommand.action == "DISABLE_USER",
        ).first()
        assert cmd is not None

        # Auth & OIDC & AD-Sync guards must block ident1 even though AD is still Active!
        assert ident1_after.is_active_in_ad is True
        _sync_admin_user_status_from_ad(db, ident1_after)
        assert admin1_after.is_active is False  # Must NOT re-enable!

        # Verify OIDC credential verifier blocks HR-resigned user
        try:
            verify_employee_credentials(db, uname1, "Wa@Test2026!")
            assert False, "Expected HTTP 403 for HR-resigned user"
        except Exception as exc:
            assert getattr(exc, "status_code", None) == 403

        # Verify /oauth/authorize & /oauth/portal/launch reject token for HR-resigned user
        admin1_after.is_active = True  # simulate stale token scenario; deps/oauth still block
        db.commit()
        token = create_access_token(subject=uname1)
        res_launch = client.post(
            "/api/v1/oauth/portal/launch",
            json={"client_id": "irm-spoke-client"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert res_launch.status_code in (401, 403)

        # Verify HR_GHOST appears in reconciliation when AD is still active
        discs = find_account_discrepancies(db)
        assert any(d.username == uname1 and d.ghost_type == "HR_GHOST" for d in discs)

        # Verify scheduled future resignation becomes enforced when resignation_date <= yesterday
        ident2_after.resignation_date = date.today() - timedelta(days=1)
        db.commit()
        with (
            patch("app.services.telegram_service.get_health_monitor_config", return_value={"bot_token": "", "chat_id": ""}),
        ):
            due_enforced = asyncio.run(process_due_hr_resignations(db))
        assert due_enforced >= 1
        db.expire_all()
        assert db.query(MasterIdentity).filter(MasterIdentity.id == ident2.id).first().hr_status == "RESIGNED"

        # Verify manual link learns Thai name and enforces, then clear_hr_resignation_block clears
        with patch("app.services.telegram_service.get_health_monitor_config", return_value={"bot_token": "", "chat_id": ""}):
            linked_out = asyncio.run(link_hr_record_to_identity(
                db=db,
                record_id=rec3["id"],
                identity_id=ident_rev.id,
                actor_username="admin",
                client_ip="127.0.0.1",
                enforce_now=True,
            ))
        assert linked_out["match_confidence"] == 100
        assert linked_out["enforcement_status"] == "AUTO_BLOCKED"
        db.expire_all()
        rev_after = db.query(MasterIdentity).filter(MasterIdentity.id == ident_rev.id).first()
        assert rev_after.full_name_th == "สมศักดิ์ ไม่ตรงรหัส"
        assert rev_after.hr_status == "RESIGNED"

        clear_res = clear_hr_resignation_block(db, ident_rev.id, "admin", reason="Test clear")
        assert clear_res["hr_status"] == "ACTIVE"
    finally:
        db.rollback()
        if batch_id:
            db.query(HrResignationRecord).filter(HrResignationRecord.batch_id == batch_id).delete(synchronize_session=False)
            db.query(HrResignationBatch).filter(HrResignationBatch.id == batch_id).delete(synchronize_session=False)
        for u in (uname1, uname2, uname_review):
            db.query(AppAccountMapping).filter(func.lower(AppAccountMapping.app_username) == u).delete(synchronize_session=False)
            db.query(AdminUser).filter(func.lower(AdminUser.username) == u).delete(synchronize_session=False)
            db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == u).delete(synchronize_session=False)
            db.query(IamAuditLog).filter(func.lower(IamAuditLog.target_username) == u).delete(synchronize_session=False)
        db.query(SpokePendingCommand).filter(SpokePendingCommand.app_code == app_c_code).delete(synchronize_session=False)
        for oa in db.query(ConnectedApplication).filter(ConnectedApplication.app_code.in_([app_a_code, app_c_code])).all():
            db.query(AppAccountMapping).filter(AppAccountMapping.application_id == oa.id).delete(synchronize_session=False)
            db.delete(oa)
        if prev_cfg_val is not None:
            s = db.query(SystemSetting).filter_by(setting_key="hr_offboarding_config").first()
            if s:
                s.setting_value = prev_cfg_val
                from sqlalchemy.orm.attributes import flag_modified
                flag_modified(s, "setting_value")
        db.commit()
        db.close()


def test_hr_circuit_breaker_and_master_seed():
    db = SessionLocal()
    created_usernames = [f"hr.cb.user{i}" for i in range(4)]
    prev_cfg_val = None
    batch_id = None
    try:
        prev_setting = db.query(SystemSetting).filter_by(setting_key="hr_offboarding_config").first()
        if prev_setting:
            prev_cfg_val = dict(prev_setting.setting_value) if prev_setting.setting_value else None

        save_hr_offboarding_config(db, {
            "circuit_breaker_min_count": 3,
            "circuit_breaker_max_ratio": 0.01,
            "notify_telegram": False,
            "notify_web_push": False,
        })

        for u in created_usernames:
            db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == u).delete()
        db.commit()

        for idx, u in enumerate(created_usernames):
            db.add(MasterIdentity(
                employee_id=f"CB{idx:03d}",
                username=u,
                full_name=f"CB User {idx}",
                is_active_in_ad=True,
            ))
        db.commit()

        # 1. Master Seed populates full_name_th without disabling anyone
        seed_xlsx = _make_xlsx_bytes([
            ["Username", "รหัสพนักงาน", "ชื่อ-นามสกุล"],
            [created_usernames[0], "CB000", "นายทดสอบ ซีดศูนย์"],
            [created_usernames[1], "CB001", "นางสาวทดสอบ ซีดหนึ่ง"],
        ])
        seed_res = import_hr_master_seed(
            db=db,
            file_bytes=seed_xlsx,
            filename="seed.xlsx",
            actor_username="admin",
        )
        assert seed_res["matched_count"] == 2
        assert seed_res["updated_count"] == 2
        u0 = db.query(MasterIdentity).filter(MasterIdentity.username == created_usernames[0]).first()
        assert u0.full_name_th == "ทดสอบ ซีดศูนย์"
        assert u0.hr_status == "ACTIVE"

        # 2. Circuit Breaker triggers when >= min_count (3) active users would be blocked
        today_iso = date.today().isoformat()
        cb_xlsx = _make_xlsx_bytes([
            ["รหัสพนักงาน", "ชื่อ-นามสกุล", "วันที่ลาออก"],
            ["CB000", "ทดสอบ ซีดศูนย์", today_iso],
            ["CB001", "ทดสอบ ซีดหนึ่ง", today_iso],
            ["CB002", "CB User 2", today_iso],
            ["CB003", "CB User 3", today_iso],
        ])
        preview = create_hr_resignation_preview(
            db=db,
            file_bytes=cb_xlsx,
            filename="cb_test.xlsx",
            uploaded_by="admin",
        )
        batch_id = preview["batch"]["id"]
        assert preview["batch"]["circuit_breaker_triggered"] is True

        blocked_commit = asyncio.run(commit_hr_resignation_batch(
            db=db,
            batch_id=batch_id,
            actor_username="admin",
            auto_enforce_exact=True,
            force_override_circuit_breaker=False,
        ))
        assert blocked_commit["circuit_breaker_blocked"] is True
        assert blocked_commit["enforced_count"] == 0
        assert db.query(MasterIdentity).filter(MasterIdentity.username == created_usernames[0]).first().hr_status == "ACTIVE"
    finally:
        if batch_id:
            db.query(HrResignationRecord).filter(HrResignationRecord.batch_id == batch_id).delete(synchronize_session=False)
            db.query(HrResignationBatch).filter(HrResignationBatch.id == batch_id).delete(synchronize_session=False)
        for u in created_usernames:
            db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == u).delete()
            db.query(IamAuditLog).filter(func.lower(IamAuditLog.target_username) == u).delete()
        if prev_cfg_val is not None:
            s = db.query(SystemSetting).filter_by(setting_key="hr_offboarding_config").first()
            if s:
                s.setting_value = prev_cfg_val
                from sqlalchemy.orm.attributes import flag_modified
                flag_modified(s, "setting_value")
        db.commit()
        db.close()
