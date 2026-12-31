import asyncio
import io
from datetime import datetime, timezone
from uuid import uuid4

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.core.database import SessionLocal
from app.core.security import create_access_token
from app.main import app
from app.models.audit import IamAuditLog
from app.models.file_share import (
    FileShareChangeLog,
    FileShareFolder,
    FileSharePermission,
    FileShareSyncRun,
)
from app.models.identity import MasterIdentity
from app.models.setting import SystemSetting
from app.models.user import AdminUser
from app.services.daily_digest_service import (
    collect_daily_digest_metrics,
    render_daily_digest_html,
)
from app.services.file_share_service import FILE_SHARE_CONFIG_KEY


def _auth_header(username: str, role: str) -> dict:
    token = create_access_token(subject=username)
    return {"Authorization": f"Bearer {token}"}


def _ensure_admin_user(db, username: str, role: str) -> AdminUser:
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
        full_name=f"Test {role}",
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


def _cleanup_file_share_tables(db):
    db.query(FileShareChangeLog).delete()
    db.query(FileSharePermission).delete()
    db.query(FileShareFolder).delete()
    db.query(FileShareSyncRun).delete()
    db.query(SystemSetting).filter(SystemSetting.setting_key == FILE_SHARE_CONFIG_KEY).delete()
    db.commit()


def test_file_share_end_to_end_governance_rbac_export_digest_and_offboarding():
    tag = uuid4().hex[:6]
    db = SessionLocal()
    created_usernames = []
    created_admin_usernames = [
        f"fs_admin_{tag}",
        f"fs_helpdesk_{tag}",
        f"fs_auditor_{tag}",
        f"fs_portal_{tag}",
    ]

    try:
        # Clean slate for file share tables
        _cleanup_file_share_tables(db)

        admin_u = _ensure_admin_user(db, created_admin_usernames[0], "ADMIN")
        helpdesk_u = _ensure_admin_user(db, created_admin_usernames[1], "IT_HELPDESK")
        auditor_u = _ensure_admin_user(db, created_admin_usernames[2], "AUDITOR")
        portal_u = _ensure_admin_user(db, created_admin_usernames[3], "PORTAL_USER")

        # Seed test identities matching AD active / disabled / HR resigned
        u_active = f"fs.active.{tag}"
        u_resigned = f"fs.resign.{tag}"
        u_disabled = f"fs.dis.{tag}"
        u_direct = f"fs.direct.{tag}"
        created_usernames.extend([u_active, u_resigned, u_disabled, u_direct])

        ident_active = MasterIdentity(
            username=u_active,
            full_name="Active Employee",
            full_name_th="พนักงาน ปกติ",
            employee_id=f"E1{tag}",
            department="IT",
            is_active_in_ad=True,
            hr_status="ACTIVE",
        )
        ident_resigned = MasterIdentity(
            username=u_resigned,
            full_name="Resigned Employee",
            full_name_th="พนักงาน ลาออก",
            employee_id=f"E2{tag}",
            department="IT",
            is_active_in_ad=True,
            hr_status="RESIGNED",
        )
        ident_disabled = MasterIdentity(
            username=u_disabled,
            full_name="Disabled AD User",
            full_name_th="บัญชีปิดแล้ว",
            employee_id=f"E3{tag}",
            department="Finance",
            is_active_in_ad=False,
            hr_status="ACTIVE",
        )
        ident_direct = MasterIdentity(
            username=u_direct,
            full_name="Direct ACE User",
            full_name_th="สิทธิ์ตรงรายบุคคล",
            employee_id=f"E4{tag}",
            department="Sales",
            is_active_in_ad=True,
            hr_status="ACTIVE",
        )
        db.add_all([ident_active, ident_resigned, ident_disabled, ident_direct])
        db.commit()

        client = TestClient(app)
        h_admin = _auth_header(admin_u.username, "ADMIN")
        h_helpdesk = _auth_header(helpdesk_u.username, "IT_HELPDESK")
        h_auditor = _auth_header(auditor_u.username, "AUDITOR")
        h_portal = _auth_header(portal_u.username, "PORTAL_USER")

        # 1) RBAC checks on config & script endpoints
        for h in (h_portal, h_helpdesk, h_auditor):
            assert client.get("/api/v1/file-shares/config", headers=h).status_code == 403
            assert client.post("/api/v1/file-shares/config/rotate-key", headers=h).status_code == 403
            assert client.get("/api/v1/file-shares/agent/script", headers=h).status_code == 403

        # PORTAL_USER blocked from all read/export endpoints
        for path in (
            "/api/v1/file-shares/summary",
            "/api/v1/file-shares/folders",
            "/api/v1/file-shares/permissions",
            "/api/v1/file-shares/changes",
            "/api/v1/file-shares/runs",
            "/api/v1/file-shares/export?format=csv",
        ):
            assert client.get(path, headers=h_portal).status_code == 403

        # 2) Rotate API key (Admin only) & verify script has no embedded secret
        r_rot = client.post("/api/v1/file-shares/config/rotate-key", headers=h_admin)
        assert r_rot.status_code == 200
        api_key = r_rot.json()["api_key"]
        assert len(api_key) >= 24

        r_cfg = client.get("/api/v1/file-shares/config", headers=h_admin)
        assert r_cfg.status_code == 200
        assert r_cfg.json()["has_api_key"] is True
        assert api_key not in r_cfg.text

        r_script = client.get("/api/v1/file-shares/agent/script", headers=h_admin)
        assert r_script.status_code == 200
        assert api_key not in r_script.text
        assert "<YOUR_API_KEY>" in r_script.text
        assert "[string]$ApiKey" in r_script.text

        # 3) M2M Agent auth check
        bad_payload = {"server_name": "wa-files", "root_path": r"\\wa-files", "folders": []}
        assert client.post("/api/v1/file-shares/agent/sync", json=bad_payload).status_code == 401
        assert (
            client.post(
                "/api/v1/file-shares/agent/sync",
                json=bad_payload,
                headers={"X-FileShare-API-Key": "wrong-key-xyz"},
            ).status_code
            == 401
        )

        # 4) Baseline sync with 5 folders (enables Fail-Closed Empty Wipe Guard)
        baseline_payload = {
            "server_name": "wa-files",
            "root_path": r"\\wa-files",
            "agent_host": "WA-FILES-01",
            "scan_duration_ms": 1250,
            "folders": [
                {
                    "share_name": "Dept IT",
                    "root_folder_name": "Dept IT",
                    "folder_name": "Dept IT",
                    "folder_path": r"\\wa-files\Dept IT",
                    "depth": 1,
                    "entries": [
                        # Direct + Group merge -> BOTH; Share READ_ONLY caps FULL_ACCESS -> READ_ONLY
                        {
                            "username": u_active,
                            "principal_name": f"WA\\{u_active}",
                            "principal_type": "USER",
                            "access_level": "FULL_ACCESS",
                            "access_control_type": "Allow",
                            "access_source": "DIRECT",
                            "share_permission": "READ_ONLY",
                        },
                        {
                            "username": u_active,
                            "principal_name": f"WA\\{u_active}",
                            "principal_type": "USER",
                            "access_level": "MODIFY",
                            "access_control_type": "Allow",
                            "access_source": "GROUP",
                            "via_group": "SG_IT_Staff",
                            "share_permission": "READ_ONLY",
                        },
                        # Resigned HR user
                        {
                            "username": u_resigned,
                            "principal_name": f"WA\\{u_resigned}",
                            "principal_type": "USER",
                            "access_level": "MODIFY",
                            "access_control_type": "Allow",
                            "access_source": "GROUP",
                            "via_group": "SG_IT_Staff",
                        },
                        # Orphan SID
                        {
                            "principal_name": "S-1-5-21-999-888-777-5555",
                            "principal_sid": "S-1-5-21-999-888-777-5555",
                            "principal_type": "ORPHAN_SID",
                            "access_level": "READ_ONLY",
                            "access_control_type": "Allow",
                            "access_source": "DIRECT",
                        },
                    ],
                },
                {
                    "share_name": "Dept IT",
                    "root_folder_name": "Dept IT",
                    "folder_name": "Policy",
                    "folder_path": r"\\wa-files\Dept IT\Policy",
                    "parent_path": r"\\wa-files\Dept IT",
                    "depth": 2,
                    "entries": [
                        # DENY overrides ALLOW
                        {
                            "username": u_active,
                            "principal_name": f"WA\\{u_active}",
                            "principal_type": "USER",
                            "access_level": "MODIFY",
                            "access_control_type": "Allow",
                            "access_source": "GROUP",
                            "via_group": "SG_IT_Staff",
                        },
                        {
                            "username": u_active,
                            "principal_name": f"WA\\{u_active}",
                            "principal_type": "USER",
                            "access_level": "DENY",
                            "access_control_type": "Deny",
                            "access_source": "DIRECT",
                        },
                        # Direct ACE removal target for 2nd sync
                        {
                            "username": u_direct,
                            "principal_name": f"WA\\{u_direct}",
                            "principal_type": "USER",
                            "access_level": "READ_ONLY",
                            "access_control_type": "Allow",
                            "access_source": "DIRECT",
                        },
                    ],
                },
                {
                    "share_name": "Dept Finance",
                    "root_folder_name": "Dept Finance",
                    "folder_name": "Dept Finance",
                    "folder_path": r"\\wa-files\Dept Finance",
                    "depth": 1,
                    "entries": [
                        {
                            "username": u_disabled,
                            "principal_name": f"WA\\{u_disabled}",
                            "principal_type": "USER",
                            "access_level": "READ_ONLY",
                            "access_control_type": "Allow",
                            "access_source": "DIRECT",
                        },
                    ],
                },
                {
                    "share_name": "Dept HR",
                    "root_folder_name": "Dept HR",
                    "folder_name": "Dept HR",
                    "folder_path": r"\\wa-files\Dept HR",
                    "depth": 1,
                    "entries": [
                        {
                            "principal_name": "Everyone",
                            "principal_type": "SPECIAL_GROUP",
                            "access_level": "MODIFY",
                            "access_control_type": "Allow",
                            "access_source": "DIRECT",
                        },
                    ],
                },
                {
                    "share_name": "Dept Sales",
                    "root_folder_name": "Dept Sales",
                    "folder_name": "Dept Sales",
                    "folder_path": r"\\wa-files\Dept Sales",
                    "depth": 1,
                    "entries": [],
                },
            ],
        }
        r_base = client.post(
            "/api/v1/file-shares/agent/sync",
            json=baseline_payload,
            headers={"X-FileShare-API-Key": api_key},
        )
        assert r_base.status_code == 200, r_base.text
        base_data = r_base.json()
        assert base_data["is_baseline"] is True
        assert base_data["total_folders"] == 5
        assert base_data["orphan_sid_count"] == 1

        # Verify effective merge, share cap, DENY override, and risk flags
        r_perms = client.get(
            "/api/v1/file-shares/permissions",
            params={"root_folder_name": "Dept IT", "include_subfolders": True, "page_size": 100},
            headers=h_auditor,
        )
        assert r_perms.status_code == 200
        perm_items = r_perms.json()["items"]

        # Verify include_subfolders=false returns ONLY depth == 1 rows
        r_l1_only = client.get(
            "/api/v1/file-shares/permissions",
            params={"root_folder_name": "Dept IT", "include_subfolders": False, "page_size": 100},
            headers=h_auditor,
        )
        assert r_l1_only.status_code == 200
        l1_items = r_l1_only.json()["items"]
        assert len(l1_items) >= 1
        assert all(item["depth"] == 1 for item in l1_items)

        # Verify has_custom_acl is True on Dept IT\Policy (differs from Dept IT)
        r_tree = client.get("/api/v1/file-shares/folders", headers=h_auditor)
        assert r_tree.status_code == 200
        dept_it_node = next(n for n in r_tree.json() if n["root_folder_name"] == "Dept IT")
        policy_node = next(ch for ch in dept_it_node["children"] if ch["folder_name"] == "Policy")
        assert policy_node["has_custom_acl"] is True

        p_l1_active = next(
            p for p in perm_items if p["depth"] == 1 and p["username"] == u_active
        )
        assert p_l1_active["access_source"] == "BOTH"
        assert p_l1_active["access_level"] == "READ_ONLY"  # Capped by share_permission=READ_ONLY

        p_l2_active = next(
            p for p in perm_items if p["depth"] == 2 and p["username"] == u_active
        )
        assert p_l2_active["access_level"] == "DENY"

        p_resigned = next(
            p for p in perm_items if p["depth"] == 1 and p["username"] == u_resigned
        )
        assert "RESIGNED_HR" in p_resigned["risk_flags"]

        p_orphan = next(p for p in perm_items if p["principal_type"] == "ORPHAN_SID")
        assert "ORPHAN_SID" in p_orphan["risk_flags"]

        r_hr_perms = client.get(
            "/api/v1/file-shares/permissions",
            params={"root_folder_name": "Dept HR"},
            headers=h_helpdesk,
        )
        assert "EVERYONE_WRITE" in r_hr_perms.json()["items"][0]["risk_flags"]

        r_fin_perms = client.get(
            "/api/v1/file-shares/permissions",
            params={"root_folder_name": "Dept Finance"},
            headers=h_helpdesk,
        )
        assert "AD_DISABLED" in r_fin_perms.json()["items"][0]["risk_flags"]

        # 5) Fail-Closed empty wipe guard (0 folders when >= 5 active)
        r_wipe = client.post(
            "/api/v1/file-shares/agent/sync",
            json={"server_name": "wa-files", "root_path": r"\\wa-files", "folders": []},
            headers={"X-FileShare-API-Key": api_key},
        )
        assert r_wipe.status_code == 409
        wipe_log = (
            db.query(IamAuditLog)
            .filter(IamAuditLog.action_type == "FILE_SHARE_SYNC_EMPTY_BLOCKED")
            .order_by(IamAuditLog.id.desc())
            .first()
        )
        assert wipe_log is not None
        assert wipe_log.event_id == 5303

        # 6) Second sync diff: GRANTED, REVOKED (direct + group removal), LEVEL_CHANGED, FOLDER_ADDED, FOLDER_REMOVED
        second_payload = {
            "server_name": "wa-files",
            "root_path": r"\\wa-files",
            "agent_host": "WA-FILES-01",
            "folders": [
                {
                    "share_name": "Dept IT",
                    "root_folder_name": "Dept IT",
                    "folder_name": "Dept IT",
                    "folder_path": r"\\wa-files\Dept IT",
                    "depth": 1,
                    "entries": [
                        # LEVEL_CHANGED: READ_ONLY -> FULL_ACCESS (share_permission lifted)
                        {
                            "username": u_active,
                            "principal_name": f"WA\\{u_active}",
                            "principal_type": "USER",
                            "access_level": "FULL_ACCESS",
                            "access_control_type": "Allow",
                            "access_source": "DIRECT",
                            "share_permission": "FULL_ACCESS",
                        },
                        # u_resigned REMOVED from SG_IT_Staff -> REVOKED!
                        # Orphan SID kept
                        {
                            "principal_name": "S-1-5-21-999-888-777-5555",
                            "principal_sid": "S-1-5-21-999-888-777-5555",
                            "principal_type": "ORPHAN_SID",
                            "access_level": "READ_ONLY",
                            "access_control_type": "Allow",
                            "access_source": "DIRECT",
                        },
                    ],
                },
                {
                    "share_name": "Dept IT",
                    "root_folder_name": "Dept IT",
                    "folder_name": "Policy",
                    "folder_path": r"\\wa-files\Dept IT\Policy",
                    "parent_path": r"\\wa-files\Dept IT",
                    "depth": 2,
                    "entries": [
                        # u_direct REMOVED (Direct ACE) -> REVOKED!
                        # u_disabled newly GRANTED
                        {
                            "username": u_disabled,
                            "principal_name": f"WA\\{u_disabled}",
                            "principal_type": "USER",
                            "access_level": "READ_ONLY",
                            "access_control_type": "Allow",
                            "access_source": "DIRECT",
                        },
                    ],
                },
                {
                    "share_name": "Dept Finance",
                    "root_folder_name": "Dept Finance",
                    "folder_name": "Dept Finance",
                    "folder_path": r"\\wa-files\Dept Finance",
                    "depth": 1,
                    "entries": [],
                },
                {
                    "share_name": "Dept HR",
                    "root_folder_name": "Dept HR",
                    "folder_name": "Dept HR",
                    "folder_path": r"\\wa-files\Dept HR",
                    "depth": 1,
                    "entries": [],
                },
                # Dept Sales REMOVED -> FOLDER_REMOVED
                # Dept Audit ADDED -> FOLDER_ADDED
                {
                    "share_name": "Dept Audit",
                    "root_folder_name": "Dept Audit",
                    "folder_name": "Dept Audit",
                    "folder_path": r"\\wa-files\Dept Audit",
                    "depth": 1,
                    "entries": [],
                },
            ],
        }
        r_second = client.post(
            "/api/v1/file-shares/agent/sync",
            json=second_payload,
            headers={"X-FileShare-API-Key": api_key},
        )
        assert r_second.status_code == 200, r_second.text
        sec_data = r_second.json()
        assert sec_data["is_baseline"] is False
        assert sec_data["granted_count"] >= 1
        assert sec_data["revoked_count"] >= 2
        assert sec_data["changed_count"] >= 1

        r_chg = client.get(
            "/api/v1/file-shares/changes",
            params={"days": 1, "page_size": 100},
            headers=h_auditor,
        )
        assert r_chg.status_code == 200
        change_types = {c["change_type"] for c in r_chg.json()["items"]}
        assert {"GRANTED", "REVOKED", "LEVEL_CHANGED", "FOLDER_ADDED", "FOLDER_REMOVED"}.issubset(
            change_types
        )

        # 7) Export Excel (.xlsx) & CSV + audit log check
        r_xlsx = client.get(
            "/api/v1/file-shares/export",
            params={"format": "xlsx", "root_folder_name": "Dept IT"},
            headers=h_auditor,
        )
        assert r_xlsx.status_code == 200
        wb = load_workbook(io.BytesIO(r_xlsx.content))
        assert "User Permissions" in wb.sheetnames
        assert "Recent Changes" in wb.sheetnames
        ws_perms = wb["User Permissions"]
        # Header + rows for Dept IT only
        assert ws_perms.max_row >= 3

        r_csv = client.get(
            "/api/v1/file-shares/export",
            params={"format": "csv", "username": u_active},
            headers=h_helpdesk,
        )
        assert r_csv.status_code == 200
        assert r_csv.content.startswith(b"\xef\xbb\xbf")
        assert u_active in r_csv.content.decode("utf-8-sig")

        export_log = (
            db.query(IamAuditLog)
            .filter(IamAuditLog.action_type == "FILE_SHARE_REPORT_EXPORT")
            .order_by(IamAuditLog.id.desc())
            .first()
        )
        assert export_log is not None
        assert export_log.event_id == 5602
        assert export_log.ip_address is not None

        # 8) Daily Digest integration
        metrics = asyncio.run(collect_daily_digest_metrics(db))
        fs_digest = metrics["file_share_sync"]
        assert fs_digest is not None
        assert fs_digest["revoked_24h"] >= 2
        assert fs_digest["granted_24h"] >= 1
        html = render_daily_digest_html(metrics)
        assert "File Share" in html
        assert "wa-files" in html

        # 9) Offboarding Preview read-only file_share_folders integration
        r_off = client.post(
            "/api/v1/offboarding/preview",
            json={"username": u_active},
            headers=h_helpdesk,
        )
        assert r_off.status_code == 200, r_off.text
        off_data = r_off.json()
        assert "file_share_folders" in off_data
        assert len(off_data["file_share_folders"]) >= 1
        assert off_data["file_share_folders"][0]["root_folder_name"] == "Dept IT"

        # 10) Blank UNC Split-Path auto-resolution, DB auto-heal & Administrator false-positive guard
        r_blank = client.post(
            "/api/v1/file-shares/agent/sync",
            json={
                "server_name": "wa-files",
                "root_path": r"\\wa-files",
                "folders": [
                    {
                        "share_name": "Depart AC",
                        "root_folder_name": "",
                        "folder_name": "",
                        "folder_path": r"\\wa-files\Depart AC",
                        "depth": 1,
                        "entries": [
                            {
                                "username": "Administrator",
                                "principal_name": "WA\\Administrator",
                                "principal_type": "USER",
                                "access_level": "FULL_ACCESS",
                                "access_control_type": "Allow",
                                "access_source": "DIRECT",
                            },
                        ],
                    },
                    {
                        "share_name": "Depart AC",
                        "root_folder_name": "",
                        "folder_name": "",
                        "folder_path": r"\\wa-files\Depart AC\1.P&L",
                        "parent_path": r"\\wa-files\Depart AC",
                        "depth": 2,
                        "entries": [],
                    },
                ],
            },
            headers={"X-FileShare-API-Key": api_key},
        )
        assert r_blank.status_code == 200, r_blank.text

        # Confirm blank incoming names were auto-resolved
        r_ac_tree = client.get("/api/v1/file-shares/folders", headers=h_auditor)
        assert r_ac_tree.status_code == 200
        ac_node = next((n for n in r_ac_tree.json() if n["root_folder_name"] == "Depart AC"), None)
        assert ac_node is not None
        assert ac_node["folder_name"] == "Depart AC"
        assert any(ch["folder_name"] == "1.P&L" for ch in ac_node["children"])

        # Confirm Administrator is NOT flagged NON_ADMIN_FULL_ACCESS
        r_ac_perms = client.get(
            "/api/v1/file-shares/permissions",
            params={"root_folder_name": "Depart AC", "include_subfolders": False},
            headers=h_auditor,
        )
        assert r_ac_perms.status_code == 200
        admin_perm = next(p for p in r_ac_perms.json()["items"] if (p["username"] or "").lower() == "administrator")
        assert "NON_ADMIN_FULL_ACCESS" not in admin_perm["risk_flags"]

        # Simulate legacy blank DB row and verify get_file_share_folder_tree auto-heals it
        ac_db_row = db.query(FileShareFolder).filter(FileShareFolder.folder_path == r"\\wa-files\Depart AC").first()
        ac_db_row.root_folder_name = ""
        ac_db_row.folder_name = ""
        db.commit()

        r_healed_tree = client.get("/api/v1/file-shares/folders", headers=h_auditor)
        assert r_healed_tree.status_code == 200
        healed_ac = next((n for n in r_healed_tree.json() if n["root_folder_name"] == "Depart AC"), None)
        assert healed_ac is not None
        assert healed_ac["folder_name"] == "Depart AC"

    finally:
        _cleanup_file_share_tables(db)
        db.query(IamAuditLog).filter(IamAuditLog.affected_app_code == "FILE_SHARE").delete()
        for uname in created_usernames:
            db.query(MasterIdentity).filter(MasterIdentity.username == uname).delete()
        for a_name in created_admin_usernames:
            db.query(AdminUser).filter(AdminUser.username == a_name).delete()
        db.commit()
        db.close()


def test_file_share_inherited_l2_suppression_and_deduped_risk_count():
    from app.services.file_share_service import (
        _folder_matches_department,
        get_file_share_summary,
        ingest_file_share_snapshot,
    )
    from app.schemas.file_share import FileShareAgentSyncRequest

    # 1) Department matching aliases
    assert _folder_matches_department("Depart AC", "AC") is True
    assert _folder_matches_department("Depart AC", "HO") is True
    assert _folder_matches_department("Depart IT", "System") is True

    tag = uuid4().hex[:6]
    db = SessionLocal()
    u_dis = f"fs_dis_{tag}"
    u_ok = f"fs_ok_{tag}"
    try:
        _cleanup_file_share_tables(db)
        db.add(MasterIdentity(
            username=u_dis,
            full_name="Disabled User",
            department="AC",
            is_active_in_ad=False,
        ))
        db.add(MasterIdentity(
            username=u_ok,
            full_name="Active User",
            department="AC",
            is_active_in_ad=True,
        ))
        db.commit()

        # Baseline: L1 Depart AC has u_dis (READ_ONLY) & u_ok (MODIFY)
        base_req = FileShareAgentSyncRequest(
            server_name="wa-files",
            root_path=r"\\wa-files",
            folders=[
                {
                    "share_name": "Depart AC",
                    "root_folder_name": "Depart AC",
                    "folder_name": "Depart AC",
                    "folder_path": r"\\wa-files\Depart AC",
                    "depth": 1,
                    "entries": [
                        {"username": u_dis, "principal_name": f"WA\\{u_dis}", "access_level": "READ_ONLY", "access_source": "GROUP", "via_group": "SG_AC", "is_inherited": False},
                        {"username": u_ok, "principal_name": f"WA\\{u_ok}", "access_level": "MODIFY", "access_source": "GROUP", "via_group": "SG_AC", "is_inherited": False},
                    ],
                }
            ],
        )
        r1 = ingest_file_share_snapshot(db, base_req)
        assert r1["is_baseline"] is True
        assert r1["stale_risk_count"] == 1

        # Sync 2: Add new L2 subfolder with inherited permissions matching L1 -> 0 fake GRANTED!
        add_l2_req = FileShareAgentSyncRequest(
            server_name="wa-files",
            root_path=r"\\wa-files",
            folders=[
                base_req.folders[0],
                {
                    "share_name": "Depart AC",
                    "root_folder_name": "Depart AC",
                    "folder_name": "2026_New",
                    "folder_path": r"\\wa-files\Depart AC\2026_New",
                    "parent_path": r"\\wa-files\Depart AC",
                    "depth": 2,
                    "entries": [
                        {"username": u_dis, "principal_name": f"WA\\{u_dis}", "access_level": "READ_ONLY", "access_source": "GROUP", "via_group": "SG_AC", "is_inherited": True},
                        {"username": u_ok, "principal_name": f"WA\\{u_ok}", "access_level": "MODIFY", "access_source": "GROUP", "via_group": "SG_AC", "is_inherited": True},
                    ],
                },
            ],
        )
        r2 = ingest_file_share_snapshot(db, add_l2_req)
        assert r2["is_baseline"] is False
        assert r2["granted_count"] == 0
        # Actionable risk count stays 1 (NOT multiplied to 2 by inherited L2)
        assert r2["stale_risk_count"] == 1
        assert get_file_share_summary(db)["stale_risk_count"] == 1

        # Sync 3: Remove that L2 subfolder while parent L1 still active -> 0 fake REVOKED!
        r3 = ingest_file_share_snapshot(db, base_req)
        assert r3["revoked_count"] == 0
        chgs = db.query(FileShareChangeLog).all()
        assert [c.change_type for c in chgs] == ["FOLDER_ADDED", "FOLDER_REMOVED"]
    finally:
        _cleanup_file_share_tables(db)
        db.query(IamAuditLog).filter(IamAuditLog.affected_app_code == "FILE_SHARE").delete()
        db.query(MasterIdentity).filter(MasterIdentity.username.in_([u_dis, u_ok])).delete(synchronize_session=False)
        db.commit()
        db.close()
