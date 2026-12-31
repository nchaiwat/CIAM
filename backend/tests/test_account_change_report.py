import io
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.core.database import SessionLocal
from app.core.security import create_access_token
from app.main import app
from app.models.audit import IamAuditLog
from app.models.file_share import FileShareChangeLog
from app.models.identity import MasterIdentity
from app.models.user import AdminUser
from app.services.account_change_report_service import (
    BANGKOK_TZ,
    build_account_change_report,
    resolve_report_window,
)


def _auth_header(username: str) -> dict:
    token = create_access_token(subject=username)
    return {"Authorization": f"Bearer {token}"}


def _ensure_admin(db, username: str, role: str) -> AdminUser:
    user = db.query(AdminUser).filter(AdminUser.username == username).first()
    if user:
        user.role = role
        user.is_active = True
        user.session_revoked_before = None
        user.last_activity_at = datetime.now(timezone.utc)
        db.commit()
        return user
    user = AdminUser(
        username=username,
        full_name=f"Report Test {role}",
        email=f"{username}@windowasia.test",
        hashed_password="not-used-in-jwt-test",
        role=role,
        is_active=True,
        last_activity_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def test_resolve_report_window_bangkok_boundaries():
    # 2026-12-31 10:30:00 ICT == 2026-12-31 03:30:00 UTC
    now_utc = datetime(2026, 12, 31, 3, 30, 0, tzinfo=timezone.utc)

    w_since = resolve_report_window("since_yesterday", now_utc=now_utc)
    assert w_since["start_utc"].astimezone(BANGKOK_TZ).strftime("%Y-%m-%d %H:%M") == "2026-12-30 00:00"
    assert w_since["end_utc"].astimezone(BANGKOK_TZ).strftime("%Y-%m-%d %H:%M") == "2026-12-31 10:30"
    assert w_since["today_date_str"] == "2026-12-31"
    assert w_since["yesterday_date_str"] == "2026-12-30"

    w_today = resolve_report_window("today", now_utc=now_utc)
    assert w_today["start_utc"].astimezone(BANGKOK_TZ).strftime("%Y-%m-%d %H:%M") == "2026-12-31 00:00"

    w_yest = resolve_report_window("yesterday_only", now_utc=now_utc)
    assert w_yest["start_utc"].astimezone(BANGKOK_TZ).strftime("%Y-%m-%d %H:%M") == "2026-12-30 00:00"
    assert w_yest["end_utc"].astimezone(BANGKOK_TZ).strftime("%Y-%m-%d %H:%M") == "2026-12-30 23:59"

    w_24h = resolve_report_window("last_24h", now_utc=now_utc)
    assert w_24h["start_utc"] == now_utc - timedelta(hours=24)

    w_7d = resolve_report_window("last_7d", now_utc=now_utc)
    assert w_7d["start_utc"].astimezone(BANGKOK_TZ).strftime("%Y-%m-%d %H:%M") == "2026-12-25 00:00"


def test_account_change_report_aggregation_filters_rbac_and_export():
    tag = uuid4().hex[:6]
    db = SessionLocal()
    u_alice = f"rpt_alice_{tag}"
    u_bob = f"rpt_bob_{tag}"
    admin_names = [
        f"rpt_admin_{tag}",
        f"rpt_helpdesk_{tag}",
        f"rpt_auditor_{tag}",
        f"rpt_portal_{tag}",
    ]
    created_audit_ids = []
    created_fs_ids = []
    created_ident_ids = []

    try:
        for name, role in zip(admin_names, ["ADMIN", "IT_HELPDESK", "AUDITOR", "PORTAL_USER"]):
            _ensure_admin(db, name, role)

        now_utc = datetime.now(timezone.utc)
        now_bkk = now_utc.astimezone(BANGKOK_TZ)
        today_start_utc = now_bkk.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
        yesterday_mid_utc = today_start_utc - timedelta(hours=12)
        old_utc = today_start_utc - timedelta(days=10)

        ident_alice = MasterIdentity(
            username=u_alice,
            full_name="Alice Tester",
            full_name_th="อลิซ ทดสอบ",
            department="IT",
            employee_id=f"EMP-{tag}1",
            is_active_in_ad=False,
            hr_status="RESIGNED",
        )
        ident_bob = MasterIdentity(
            username=u_bob,
            full_name="Bob Tester",
            full_name_th="บ๊อบ ทดสอบ",
            department="Sales",
            employee_id=f"EMP-{tag}2",
            is_active_in_ad=True,
            hr_status="ACTIVE",
        )
        db.add_all([ident_alice, ident_bob])
        db.commit()
        db.refresh(ident_alice)
        db.refresh(ident_bob)
        created_ident_ids.extend([ident_alice.id, ident_bob.id])

        # Seed audit logs: Alice (DISABLED today + GOVERNANCE yesterday), Bob (CREATED yesterday + ENABLED today + old ignored)
        logs = [
            IamAuditLog(
                actor_username=admin_names[0],
                action_type="OFFBOARD_USER",
                target_username=u_alice,
                affected_app_code="AD",
                previous_status="ACTIVE",
                new_status="DISABLED",
                execution_mode="SYNC_REST",
                status="SUCCESS",
                reason="ลาออกมีผลวันนี้",
                created_at=now_utc - timedelta(minutes=15),
            ),
            IamAuditLog(
                actor_username="HR_AUTO_BLOCK",
                action_type="HR_AUTO_BLOCK_RESIGNED",
                target_username=u_alice,
                affected_app_code="SAP_B1",
                previous_status="ACTIVE",
                new_status="DISABLED",
                execution_mode="SYNC_REST",
                status="FAILED",
                reason="SAP service timeout",
                created_at=now_utc - timedelta(minutes=25),
            ),
            IamAuditLog(
                actor_username=admin_names[0],
                action_type="ADMIN_LOCK_STATUS",
                target_username=u_alice,
                affected_app_code="IRM",
                previous_status="UNLOCKED",
                new_status="LOCKED",
                execution_mode="SYNC_REST",
                status="SUCCESS",
                reason="ล็อคสิทธิ์กันเปิดคืน",
                created_at=yesterday_mid_utc,
            ),
            IamAuditLog(
                actor_username="AUTO_SYNC",
                action_type="ASSIGN_SPOKE_ACCESS",
                target_username=u_bob,
                affected_app_code="IRM",
                previous_status="NONE",
                new_status="ACTIVE",
                execution_mode="SYNC_REST",
                status="SUCCESS",
                reason="มอบสิทธิ์ IRM",
                created_at=yesterday_mid_utc + timedelta(hours=1),
            ),
            IamAuditLog(
                actor_username=admin_names[0],
                action_type="ENABLE_USER",
                target_username=u_bob,
                affected_app_code="QMS",
                previous_status="DISABLED",
                new_status="ACTIVE",
                execution_mode="SYNC_REST",
                status="SUCCESS",
                reason="เปิดใช้งานคืน",
                created_at=now_utc - timedelta(minutes=5),
            ),
            # Discovered + DISABLED must be excluded
            IamAuditLog(
                actor_username="AUTO_SYNC",
                action_type="SPOKE_ACCOUNT_DISCOVERED",
                target_username=u_bob,
                affected_app_code="QMS",
                previous_status="NONE",
                new_status="DISABLED",
                execution_mode="SYNC_REST",
                status="SUCCESS",
                reason="Should be skipped",
                created_at=now_utc - timedelta(minutes=2),
            ),
            # Outside window (10 days ago)
            IamAuditLog(
                actor_username=admin_names[0],
                action_type="CREATE_USER",
                target_username=u_bob,
                affected_app_code="AD",
                previous_status="NONE",
                new_status="ACTIVE",
                execution_mode="SYNC_REST",
                status="SUCCESS",
                reason="Old event outside window",
                created_at=old_utc,
            ),
        ]
        db.add_all(logs)
        db.commit()
        created_audit_ids.extend([l.id for l in logs])

        fs_logs = [
            FileShareChangeLog(
                change_type="REVOKED",
                server_name="wa-files",
                root_folder_name="Depart IT",
                folder_path=r"\\wa-files\Depart IT\00_PDPA",
                depth=2,
                username=u_alice,
                principal_name=f"WA\\{u_alice}",
                identity_id=ident_alice.id,
                previous_access_level="MODIFY",
                new_access_level=None,
                summary_th=f"ถอดถอนสิทธิ์ Read / Write ของ {u_alice}",
                detected_at=now_utc - timedelta(minutes=10),
            ),
            FileShareChangeLog(
                change_type="GRANTED",
                server_name="wa-files",
                root_folder_name="Depart Sale",
                folder_path=r"\\wa-files\Depart Sale",
                depth=1,
                username=u_bob,
                principal_name=f"WA\\{u_bob}",
                identity_id=ident_bob.id,
                previous_access_level=None,
                new_access_level="READ_ONLY",
                summary_th=f"เพิ่มสิทธิ์ Read Only ให้ {u_bob}",
                detected_at=yesterday_mid_utc,
            ),
        ]
        db.add_all(fs_logs)
        db.commit()
        created_fs_ids.extend([f.id for f in fs_logs])

        # Verify service logic & NO Spoke server Online/Offline fields
        report = build_account_change_report(db, range_key="since_yesterday", q=tag)
        assert "connected_apps" not in report
        assert "ad_gateway" not in report
        assert "online_count" not in report["action_required"]
        assert "offline_count" not in report["action_required"]

        assert report["filtered_total"] == 7
        assert len(report["grouped_by_account"]) == 2
        alice_grp = next(g for g in report["grouped_by_account"] if g["username"] == u_alice)
        assert alice_grp["disabled_count"] == 2
        assert alice_grp["governance_count"] == 1
        assert alice_grp["file_share_count"] == 1
        assert alice_grp["failed_count"] == 1
        assert alice_grp["total_events"] == 4
        # Folder path stripped of \\wa-files\ prefix
        fs_ev = next(e for e in alice_grp["events"] if e["category"] == "FILE_SHARE")
        assert fs_ev["folder_path"] == r"Depart IT\00_PDPA"
        assert fs_ev["previous_value"] == "Read / Write"

        # Text summary check
        assert u_alice in report["text_summary"] or "อลิซ ทดสอบ" in report["text_summary"]
        assert "File Share" in report["text_summary"]

        # Verify yesterday_only excludes today's events
        yest_rep = build_account_change_report(db, range_key="yesterday_only", q=tag)
        assert yest_rep["filtered_total"] == 3  # alice lock + bob assign + bob fs granted

        # Verify category / app_code / source filters
        fs_only = build_account_change_report(db, range_key="since_yesterday", category="FILE_SHARE", q=tag)
        assert fs_only["filtered_total"] == 2

        sap_only = build_account_change_report(db, range_key="since_yesterday", app_code="SAP_B1", q=tag)
        assert sap_only["filtered_total"] == 1

        hr_only = build_account_change_report(db, range_key="since_yesterday", source="HR_AUTO", q=tag)
        assert hr_only["filtered_total"] == 1

        # Verify API RBAC & Export
        client = TestClient(app)
        for allowed_user in admin_names[:3]:  # ADMIN, IT_HELPDESK, AUDITOR
            r = client.get(
                f"/api/v1/dashboard/account-changes?range=since_yesterday&q={tag}",
                headers=_auth_header(allowed_user),
            )
            assert r.status_code == 200, r.text
            body = r.json()
            assert body["filtered_total"] == 7
            assert "connected_apps" not in body

        r_forbidden = client.get(
            "/api/v1/dashboard/account-changes",
            headers=_auth_header(admin_names[3]),
        )
        assert r_forbidden.status_code == 403

        # XLSX export
        r_xlsx = client.get(
            f"/api/v1/dashboard/account-changes/export?format=xlsx&range=since_yesterday&q={tag}",
            headers=_auth_header(admin_names[0]),
        )
        assert r_xlsx.status_code == 200
        assert "spreadsheetml" in r_xlsx.headers.get("content-type", "")
        wb = load_workbook(io.BytesIO(r_xlsx.content))
        assert wb.sheetnames == ["Summary by Account", "All Change Events"]
        assert wb["Summary by Account"].max_row == 3  # header + alice + bob
        assert wb["All Change Events"].max_row == 8   # header + 7 events

        # CSV export (UTF-8 BOM)
        r_csv = client.get(
            f"/api/v1/dashboard/account-changes/export?format=csv&range=since_yesterday&q={tag}",
            headers=_auth_header(admin_names[0]),
        )
        assert r_csv.status_code == 200
        assert r_csv.content.startswith(b"\xef\xbb\xbf")

        # Audit log Event ID 5602 recorded for exports
        exp_logs = (
            db.query(IamAuditLog)
            .filter(
                IamAuditLog.action_type == "ACCOUNT_CHANGE_REPORT_EXPORT",
                IamAuditLog.actor_username == admin_names[0],
            )
            .all()
        )
        assert len(exp_logs) >= 2
        assert all(l.event_id == 5602 for l in exp_logs)
        created_audit_ids.extend([l.id for l in exp_logs])
    finally:
        if created_fs_ids:
            db.query(FileShareChangeLog).filter(FileShareChangeLog.id.in_(created_fs_ids)).delete(synchronize_session=False)
        if created_audit_ids:
            db.query(IamAuditLog).filter(IamAuditLog.id.in_(created_audit_ids)).delete(synchronize_session=False)
        if created_ident_ids:
            db.query(MasterIdentity).filter(MasterIdentity.id.in_(created_ident_ids)).delete(synchronize_session=False)
        db.query(AdminUser).filter(AdminUser.username.in_(admin_names)).delete(synchronize_session=False)
        db.commit()
        db.close()


def test_scheduler_window_sap_next_link_and_retroactive_fs_burst_filter():
    from app.connectors.sap_b1 import _resolve_odata_next_link
    from app.models.file_share import FileShareFolder, FileSharePermission, FileShareSyncRun
    from app.services.scheduler import _is_within_schedule_window

    # 1) Scheduler 15-min catch-up window
    t_0359 = datetime(2026, 12, 31, 3, 59, 0, tzinfo=BANGKOK_TZ)
    t_0400 = datetime(2026, 12, 31, 4, 0, 15, tzinfo=BANGKOK_TZ)
    t_0405 = datetime(2026, 12, 31, 4, 5, 30, tzinfo=BANGKOK_TZ)
    t_0415 = datetime(2026, 12, 31, 4, 15, 0, tzinfo=BANGKOK_TZ)
    assert _is_within_schedule_window(t_0359, "04:00", grace_minutes=15) is False
    assert _is_within_schedule_window(t_0400, "04:00", grace_minutes=15) is True
    assert _is_within_schedule_window(t_0405, "04:00", grace_minutes=15) is True
    assert _is_within_schedule_window(t_0415, "04:00", grace_minutes=15) is False

    # 2) SAP B1 OData nextLink resolution (no duplicated /b1s/v2 prefix)
    assert (
        _resolve_odata_next_link("https://sapb1.waapps.net", "v2", "/b1s/v2/Users?$skip=200")
        == "https://sapb1.waapps.net/b1s/v2/Users?$skip=200"
    )
    assert (
        _resolve_odata_next_link("https://sapb1.waapps.net", "v2", "Users?$skip=200")
        == "https://sapb1.waapps.net/b1s/v2/Users?$skip=200"
    )
    assert (
        _resolve_odata_next_link("https://sapb1.waapps.net", "v2", "https://sapb1.waapps.net/b1s/v2/Users?$skip=400")
        == "https://sapb1.waapps.net/b1s/v2/Users?$skip=400"
    )

    # 3) Retroactive burst filter suppresses inherited GRANTED on newly added L2 subfolder
    tag = uuid4().hex[:6]
    db = SessionLocal()
    u_inh = f"fs_inh_{tag}"
    u_custom = f"fs_cus_{tag}"
    root_name = f"Depart_AC_{tag}"
    run_id = None
    folder_ids = []
    chg_ids = []
    now_utc = datetime.now(timezone.utc)

    try:
        run = FileShareSyncRun(
            run_code=f"FS-TEST-{tag}",
            server_name="wa-files",
            root_path=r"\\wa-files",
            status="SUCCESS",
            is_baseline=False,
            started_at=now_utc,
            completed_at=now_utc,
        )
        db.add(run)
        db.flush()
        run_id = run.id

        f_l1 = FileShareFolder(
            server_name="wa-files",
            root_folder_name=root_name,
            folder_name=root_name,
            folder_path=rf"\\wa-files\{root_name}",
            depth=1,
            is_active=True,
        )
        db.add(f_l1)
        db.flush()
        folder_ids.append(f_l1.id)

        db.add(FileSharePermission(
            folder_id=f_l1.id,
            principal_key=f"user:{u_inh}",
            principal_type="USER",
            username=u_inh,
            principal_name=f"WA\\{u_inh}",
            access_level="MODIFY",
            access_source="GROUP",
            is_inherited=False,
        ))

        sub_path = rf"\\wa-files\{root_name}\SubNew"
        chgs = [
            FileShareChangeLog(
                sync_run_id=run_id,
                change_type="FOLDER_ADDED",
                server_name="wa-files",
                root_folder_name=root_name,
                folder_path=sub_path,
                depth=2,
                principal_name="SYSTEM",
                summary_th=f"ตรวจพบโฟลเดอร์ใหม่: {sub_path}",
                detected_at=now_utc,
            ),
            # Noise: same user & level as parent L1
            FileShareChangeLog(
                sync_run_id=run_id,
                change_type="GRANTED",
                server_name="wa-files",
                root_folder_name=root_name,
                folder_path=sub_path,
                depth=2,
                username=u_inh,
                principal_name=f"WA\\{u_inh}",
                new_access_level="MODIFY",
                summary_th=f"Inherited noise {tag}",
                detected_at=now_utc,
            ),
            # Genuine custom grant: not on parent L1
            FileShareChangeLog(
                sync_run_id=run_id,
                change_type="GRANTED",
                server_name="wa-files",
                root_folder_name=root_name,
                folder_path=sub_path,
                depth=2,
                username=u_custom,
                principal_name=f"WA\\{u_custom}",
                new_access_level="READ_ONLY",
                summary_th=f"Custom grant {tag}",
                detected_at=now_utc,
            ),
        ]
        db.add_all(chgs)
        db.commit()
        chg_ids.extend([c.id for c in chgs])

        rep = build_account_change_report(db, range_key="since_yesterday", q=root_name)
        assert rep["filtered_total"] == 2  # FOLDER_ADDED + genuine custom grant only
        usernames = {ev["target_username"] for ev in rep["timeline"]}
        assert u_inh not in usernames
        assert u_custom in usernames
        sys_grp = next(g for g in rep["grouped_by_account"] if g["username"] == "SYSTEM")
        assert sys_grp["full_name"] == "โครงสร้างโฟลเดอร์ File Share"
        assert "เพิ่มโฟลเดอร์ย่อยใหม่ 1 โฟลเดอร์" in sys_grp["headline_th"]
    finally:
        if chg_ids:
            db.query(FileShareChangeLog).filter(FileShareChangeLog.id.in_(chg_ids)).delete(synchronize_session=False)
        if folder_ids:
            db.query(FileSharePermission).filter(FileSharePermission.folder_id.in_(folder_ids)).delete(synchronize_session=False)
            db.query(FileShareFolder).filter(FileShareFolder.id.in_(folder_ids)).delete(synchronize_session=False)
        if run_id is not None:
            db.query(FileShareSyncRun).filter(FileShareSyncRun.id == run_id).delete(synchronize_session=False)
        db.commit()
        db.close()
