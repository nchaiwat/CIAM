import asyncio
import pytest
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient

from app.main import app
from app.core.database import SessionLocal
from app.models.setting import SystemSetting
from app.models.audit import IamAuditLog
from app.services.daily_digest_service import (
    get_daily_digest_config,
    save_daily_digest_config,
    collect_daily_digest_metrics,
    render_daily_digest_html,
    send_daily_digest_email,
)

client = TestClient(app)


def test_daily_digest_config_management():
    db = SessionLocal()
    try:
        # 1. Clean existing setting
        db.query(SystemSetting).filter_by(setting_key="daily_email_digest_schedule").delete()
        db.commit()

        # 2. Get default config
        cfg = get_daily_digest_config(db, mask_password=True)
        assert cfg["enabled"] is False
        assert cfg["send_time"] == "07:00"
        assert cfg["smtp_host"] == "smtp.office365.com"
        assert cfg["has_password"] is False
        assert cfg["smtp_password_masked"] == ""

        # 3. Save new config with password
        saved = save_daily_digest_config(db, {
            "enabled": True,
            "send_time": "07:30",
            "smtp_host": "smtp.gmail.com",
            "smtp_port": 587,
            "smtp_user": "it-security@windowasia.com",
            "smtp_password": "super_secret_smtp_password",
            "from_email": "Window Asia Security <it-security@windowasia.com>",
            "recipients": ["admin1@windowasia.com", "admin2@windowasia.com"],
            "notify_admins_enabled": True
        })
        assert saved["enabled"] is True
        assert saved["send_time"] == "07:30"
        assert saved["smtp_host"] == "smtp.gmail.com"
        assert saved["has_password"] is True
        assert saved["smtp_password_masked"] == "******"
        assert len(saved["recipients"]) == 2

        # 4. Save without changing password (masked string)
        updated = save_daily_digest_config(db, {
            "send_time": "07:00",
            "smtp_password": "******"
        })
        assert updated["send_time"] == "07:00"
        # Verify in DB that raw password is still preserved
        raw_setting = db.query(SystemSetting).filter_by(setting_key="daily_email_digest_schedule").first()
        assert raw_setting.setting_value["smtp_password"] == "super_secret_smtp_password"
    finally:
        db.close()


def test_collect_metrics_and_render_html():
    db = SessionLocal()
    try:
        metrics = asyncio.run(collect_daily_digest_metrics(db))
        assert "kpi" in metrics
        assert "total_identities" in metrics["kpi"]
        assert "active_ad" in metrics["kpi"]
        assert "risk_level" in metrics
        assert metrics["risk_level"] in ["LOW", "MEDIUM", "HIGH"]
        assert "connected_apps" in metrics
        assert "ghost_accounts" in metrics

        html = render_daily_digest_html(metrics)
        assert "WINDOW ASIA PUBLIC COMPANY LIMITED" in html
        assert "Central IAM • Daily Security & Identity Digest" in html
        assert "ตัวตนทั้งหมด" in html
        assert "https://ciam.windowasia.com" in html
    finally:
        db.close()


def test_send_daily_digest_email_success():
    db = SessionLocal()
    try:
        # Mock smtplib to simulate successful delivery
        with patch("app.services.daily_digest_service._send_smtp_sync") as mock_smtp:
            mock_smtp.return_value = (True, "Delivered")

            res = asyncio.run(send_daily_digest_email(
                db=db,
                triggered_by="TEST_ADMIN",
                custom_recipients=["security@windowasia.com"]
            ))
            assert res["success"] is True
            assert res["recipients_count"] >= 1
            assert "security@windowasia.com" in res["recipients"]

            # Verify IamAuditLog was written
            audit = (
                db.query(IamAuditLog)
                .filter(IamAuditLog.action_type == "DAILY_EMAIL_DIGEST")
                .order_by(IamAuditLog.created_at.desc())
                .first()
            )
            assert audit is not None
            assert audit.actor_username == "TEST_ADMIN"
            assert audit.status == "SUCCESS"
            assert "DAILY_EMAIL_DIGEST" in audit.action_type
    finally:
        db.close()


def test_api_daily_digest_endpoints():
    login_res = client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"})
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 1. GET /api/v1/dashboard/daily-digest
    get_res = client.get("/api/v1/dashboard/daily-digest", headers=headers)
    assert get_res.status_code == 200
    data = get_res.json()
    assert "config" in data
    assert "preview_metrics" in data

    # 2. PUT /api/v1/dashboard/daily-digest
    put_res = client.put(
        "/api/v1/dashboard/daily-digest",
        json={
            "enabled": True,
            "send_time": "07:00",
            "smtp_host": "smtp.office365.com",
            "smtp_port": 587,
            "smtp_user": "alert@windowasia.com",
            "recipients": ["lead-admin@windowasia.com"]
        },
        headers=headers
    )
    assert put_res.status_code == 200
    put_data = put_res.json()
    assert put_data["status"] == "success"
    assert put_data["config"]["send_time"] == "07:00"

    # 3. GET /api/v1/dashboard/daily-digest/preview-html
    preview_res = client.get("/api/v1/dashboard/daily-digest/preview-html", headers=headers)
    assert preview_res.status_code == 200
    assert "text/html" in preview_res.headers["content-type"]
    assert "Central IAM • Daily Security & Identity Digest" in preview_res.text

    # 4. POST /api/v1/dashboard/daily-digest/test-send with mock
    with patch("app.services.daily_digest_service._send_smtp_sync") as mock_smtp:
        mock_smtp.return_value = (True, "Delivered")
        send_res = client.post(
            "/api/v1/dashboard/daily-digest/test-send",
            json={"custom_recipients": ["test-lead@windowasia.com"]},
            headers=headers
        )
        assert send_res.status_code == 200
        send_data = send_res.json()
        assert send_data["success"] is True
        assert "test-lead@windowasia.com" in send_data["recipients"]


def test_send_daily_digest_many_recipients_target_length():
    """Verify that multiple recipients do not overflow the 100-character target_username limit in audit logs."""
    db = SessionLocal()
    try:
        many_recipients = [
            f"user{i}_very_long_department_staff_member@windowasia.com"
            for i in range(10)
        ]
        with patch("app.services.daily_digest_service._send_smtp_sync") as mock_smtp:
            mock_smtp.return_value = (True, "Delivered to all")

            res = asyncio.run(send_daily_digest_email(
                db=db,
                triggered_by="TEST_ADMIN_STRESS",
                custom_recipients=many_recipients
            ))
            assert res["success"] is True

            audit = (
                db.query(IamAuditLog)
                .filter(IamAuditLog.actor_username == "TEST_ADMIN_STRESS")
                .order_by(IamAuditLog.created_at.desc())
                .first()
            )
            assert audit is not None
            # Target username must strictly be <= 95 characters
            assert len(audit.target_username) <= 95
            assert "recipients" in audit.target_username
            assert audit.status == "SUCCESS"
    finally:
        db.close()


def test_send_daily_digest_smtp_failure_creates_failed_audit_log():
    """Verify that SMTP failure returns clean error response and logs FAILED audit log without 500 error."""
    db = SessionLocal()
    try:
        with patch("app.services.daily_digest_service._send_smtp_sync") as mock_smtp:
            mock_smtp.return_value = (False, "Authentication failed: 535 5.7.8 Username and Password not accepted")

            res = asyncio.run(send_daily_digest_email(
                db=db,
                triggered_by="TEST_FAIL_ADMIN",
                custom_recipients=["test-fail@windowasia.com"]
            ))
            assert res["success"] is False
            assert "Authentication failed" in res["error"]

            audit = (
                db.query(IamAuditLog)
                .filter(IamAuditLog.actor_username == "TEST_FAIL_ADMIN")
                .order_by(IamAuditLog.created_at.desc())
                .first()
            )
            assert audit is not None
            assert audit.status == "FAILED"
            assert "ล้มเหลว" in audit.reason
    finally:
        db.close()


def test_send_smtp_sync_envelope_and_ssl_handling():
    """Verify that _send_smtp_sync extracts envelope address and handles port 465 SSL."""
    from app.services.daily_digest_service import _send_smtp_sync

    with patch("smtplib.SMTP_SSL") as mock_ssl:
        instance = MagicMock()
        mock_ssl.return_value = instance

        success, msg = _send_smtp_sync(
            smtp_host="smtp.gmail.com",
            smtp_port=465,
            smtp_user="itwindowasia@gmail.com",
            smtp_password="abcd efgh ijkl mnop",
            use_tls=True,
            from_email="Window Asia Central IAM <ciam-alert@windowasia.com>",
            recipients=["chaiwat.n@windowasia.com", "itwa@windowasia.com"],
            subject="Test Subject",
            html_content="<p>Hello</p>",
            text_content="Hello"
        )

        assert success is True
        mock_ssl.assert_called_once_with("smtp.gmail.com", 465, timeout=20)
        instance.sendmail.assert_called_once()
        args, _ = instance.sendmail.call_args
        assert args[0] == "ciam-alert@windowasia.com"
        assert args[1] == ["chaiwat.n@windowasia.com", "itwa@windowasia.com"]


def test_send_daily_digest_strips_stray_thai_karant_and_non_ascii():
    """Verify that stray Thai characters like \u0e4c before email are safely sanitized."""
    from app.services.daily_digest_service import sanitize_email_address, _clean_recipient_list

    # Test individual sanitization
    assert sanitize_email_address("์nittaya.s@windowasia.com") == "nittaya.s@windowasia.com"
    assert sanitize_email_address(" chaiwat.n@windowasia.com ") == "chaiwat.n@windowasia.com"
    assert sanitize_email_address("Window Asia <itwa@windowasia.com>") == "itwa@windowasia.com"

    # Test list sanitization
    dirty_list = [
        "chaiwat.n@windowasia.com",
        "์nittaya.s@windowasia.com",
        "Nakprat.P@windowasia.com",
        "invalid-without-at",
        "์admin.ciam@windowasia.com"
    ]
    cleaned = _clean_recipient_list(dirty_list)
    assert "nittaya.s@windowasia.com" in cleaned
    assert "admin.ciam@windowasia.com" in cleaned
    assert "invalid-without-at" not in cleaned
    for em in cleaned:
        # All sanitized emails must strictly be valid ASCII
        em.encode("ascii")


def test_test_send_does_not_append_admins():
    """Verify that test send with custom recipients strictly sends only to specified recipients."""
    db = SessionLocal()
    try:
        with patch("app.services.daily_digest_service._send_smtp_sync") as mock_smtp:
            mock_smtp.return_value = (True, "Delivered")
            res = asyncio.run(send_daily_digest_email(
                db=db,
                triggered_by="TEST_ADMIN",
                custom_recipients=["chaiwat.n@windowasia.com", "itwa@windowasia.com"],
                include_admins=False
            ))
            assert res["success"] is True
            assert res["recipients"] == ["chaiwat.n@windowasia.com", "itwa@windowasia.com"]
            assert res["recipients_count"] == 2
    finally:
        db.close()


def test_manual_test_send_does_not_pollute_scheduled_date():
    """Verify that manual test send does NOT set last_scheduled_date, but auto scheduled run does."""
    db = SessionLocal()
    try:
        with patch("app.services.daily_digest_service._send_smtp_sync") as mock_smtp:
            mock_smtp.return_value = (True, "Delivered")

            # 1. Manual test send
            res_manual = asyncio.run(send_daily_digest_email(
                db=db,
                triggered_by="MANUAL_TEST_admin",
                custom_recipients=["admin@windowasia.com"]
            ))
            assert res_manual["success"] is True

            cfg = get_daily_digest_config(db, mask_password=False)
            assert cfg.get("last_scheduled_date") is None

            # 2. Automated scheduled run
            res_auto = asyncio.run(send_daily_digest_email(
                db=db,
                triggered_by="AUTO_SCHEDULED_07:00",
                custom_recipients=["admin@windowasia.com"]
            ))
            assert res_auto["success"] is True

            cfg_after = get_daily_digest_config(db, mask_password=False)
            assert cfg_after.get("last_scheduled_date") is not None
    finally:
        db.close()


def test_non_routable_ciam_local_domains_blocked_everywhere():
    """Verify @ciam.local and other non-routable local domains are never created or emailed."""
    from sqlalchemy import func
    from app.core.security import hash_password
    from app.models.identity import MasterIdentity
    from app.models.user import AdminUser
    from app.services.daily_digest_service import (
        is_deliverable_email_domain,
        _clean_recipient_list,
        _send_smtp_sync,
    )

    assert is_deliverable_email_domain("test.1@ciam.local") is False
    assert is_deliverable_email_domain("user@app.local") is False
    assert is_deliverable_email_domain("user@corp.internal") is False
    assert is_deliverable_email_domain("user@host.localhost") is False
    assert is_deliverable_email_domain("chaiwat.n@windowasia.com") is True

    cleaned = _clean_recipient_list([
        "test.1@ciam.local",
        "nobody@printer.local",
        "security@windowasia.com",
    ])
    assert cleaned == ["security@windowasia.com"]

    # Defense-in-depth inside _send_smtp_sync
    ok_rcpt, msg_rcpt = _send_smtp_sync(
        smtp_host="smtp.office365.com",
        smtp_port=587,
        smtp_user="alert@windowasia.com",
        smtp_password="secret",
        use_tls=True,
        from_email="Window Asia Central IAM <ciam-alert@windowasia.com>",
        recipients=["test.1@ciam.local"],
        subject="Test",
        html_content="<p>Test</p>",
        text_content="Test",
    )
    assert ok_rcpt is False
    assert "No valid recipient" in msg_rcpt

    ok_from, msg_from = _send_smtp_sync(
        smtp_host="smtp.office365.com",
        smtp_port=587,
        smtp_user="alert@windowasia.com",
        smtp_password="secret",
        use_tls=True,
        from_email="System <noreply@ciam.local>",
        recipients=["security@windowasia.com"],
        subject="Test",
        html_content="<p>Test</p>",
        text_content="Test",
    )
    assert ok_from is False
    assert "non-routable" in msg_from.lower()

    # Creating a Local Account without email must NOT fabricate @ciam.local
    login_res = client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"})
    headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}
    local_uname = "noemail.local.test"
    portal_uname = "portal.noemail.test"
    db = SessionLocal()
    try:
        for u in (local_uname, portal_uname):
            db.query(AdminUser).filter(func.lower(AdminUser.username) == u).delete()
            db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == u).delete()
        db.commit()

        res_create = client.post(
            "/api/v1/directory/users",
            json={
                "username": local_uname,
                "full_name": "Local User Without Email",
                "create_in_ad": False,
                "password": "Wa@Test2026!",
                "must_change_password": False,
                "target_spokes": [],
            },
            headers=headers,
        )
        assert res_create.status_code == 201, res_create.text
        created_admin = db.query(AdminUser).filter(func.lower(AdminUser.username) == local_uname).first()
        assert created_admin is not None
        assert created_admin.email is None

        # Also test /users/{id}/local-account with no email
        ident_no_email = MasterIdentity(
            username=portal_uname,
            full_name="Portal User No Email",
            email=None,
            is_active_in_ad=False,
        )
        db.add(ident_no_email)
        db.commit()
        db.refresh(ident_no_email)

        res_local = client.post(
            f"/api/v1/directory/users/{ident_no_email.id}/local-account",
            json={"password": "Wa@Test2026!", "notes": "No email test"},
            headers=headers,
        )
        assert res_local.status_code == 200, res_local.text
        db.expire_all()
        portal_admin = db.query(AdminUser).filter(func.lower(AdminUser.username) == portal_uname).first()
        assert portal_admin is not None
        assert portal_admin.email is None

        # Verify dummy AdminUser with @ciam.local is never given an email even if updated
        portal_admin.hashed_password = hash_password("Wa@Test2026!")
        db.commit()
    finally:
        for u in (local_uname, portal_uname):
            db.query(AdminUser).filter(func.lower(AdminUser.username) == u).delete()
            db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == u).delete()
        db.commit()
        db.close()


def test_disabled_accounts_and_portal_users_excluded_from_email_digest():
    """Verify disabled accounts, PORTAL_USERs, and @ciam.local emails are excluded from email digests."""
    from sqlalchemy import func
    from app.core.security import hash_password
    from app.models.application import ConnectedApplication
    from app.models.identity import MasterIdentity
    from app.models.mapping import AppAccountMapping
    from app.models.user import AdminUser

    db = SessionLocal()
    test_usernames = [
        "active.admin.test",
        "portal.only.test",
        "test.1.sim",
        "disabled.admin.test",
        "disabled.ad.test",
        "disabled.m365.test",
    ]
    prev_setting = db.query(SystemSetting).filter_by(setting_key="daily_email_digest_schedule").first()
    prev_setting_val = dict(prev_setting.setting_value) if (prev_setting and prev_setting.setting_value) else None
    created_m365 = False

    try:
        for u in test_usernames:
            db.query(AdminUser).filter(func.lower(AdminUser.username) == u).delete()
            ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == u).first()
            if ident:
                db.query(AppAccountMapping).filter(AppAccountMapping.identity_id == ident.id).delete()
                db.delete(ident)
        db.commit()

        m365_app = db.query(ConnectedApplication).filter(func.lower(ConnectedApplication.app_code) == "m365").first()
        if not m365_app:
            m365_app = ConnectedApplication(
                app_code="m365",
                app_name="Microsoft 365",
                connector_type="M365",
                is_active=True,
                sso_enabled=False,
            )
            db.add(m365_app)
            db.commit()
            db.refresh(m365_app)
            created_m365 = True

        pwd_hash = hash_password("Wa@Test2026!")

        # (a) Active ADMIN + active AD identity -> MUST receive
        db.add(AdminUser(username="active.admin.test", full_name="Active Admin", email="active.admin.test@windowasia.com", hashed_password=pwd_hash, role="ADMIN", is_active=True))
        db.add(MasterIdentity(username="active.admin.test", full_name="Active Admin", email="active.admin.test@windowasia.com", is_active_in_ad=True))

        # (b) Active PORTAL_USER -> MUST NOT receive via notify_admins_enabled
        db.add(AdminUser(username="portal.only.test", full_name="Portal User", email="portal.only.test@windowasia.com", hashed_password=pwd_hash, role="PORTAL_USER", is_active=True))

        # (c) Legacy PORTAL_USER with @ciam.local -> MUST NOT receive anywhere
        db.add(AdminUser(username="test.1.sim", full_name="Test 1 Sim", email="test.1.sim@ciam.local", hashed_password=pwd_hash, role="PORTAL_USER", is_active=True))

        # (d) Disabled AdminUser -> MUST NOT receive
        db.add(AdminUser(username="disabled.admin.test", full_name="Disabled Admin", email="disabled.admin.test@windowasia.com", hashed_password=pwd_hash, role="ADMIN", is_active=False))

        # (e) AdminUser active in CIAM table, but disabled in AD -> MUST NOT receive
        db.add(AdminUser(username="disabled.ad.test", full_name="Disabled AD", email="disabled.ad.test@windowasia.com", hashed_password=pwd_hash, role="ADMIN", is_active=True))
        db.add(MasterIdentity(username="disabled.ad.test", full_name="Disabled AD", email="disabled.ad.test@windowasia.com", is_active_in_ad=False))

        # (f) Active AD user whose M365 mailbox is disabled -> MUST NOT receive
        db.add(AdminUser(username="disabled.m365.test", full_name="Disabled M365", email="disabled.m365.test@windowasia.com", hashed_password=pwd_hash, role="ADMIN", is_active=True))
        m365_ident = MasterIdentity(username="disabled.m365.test", full_name="Disabled M365", email="disabled.m365.test@windowasia.com", is_active_in_ad=True)
        db.add(m365_ident)
        db.flush()
        db.add(AppAccountMapping(identity_id=m365_ident.id, application_id=m365_app.id, app_username="disabled.m365.test", is_active_in_app=False))

        db.commit()

        # Configure digest with disabled accounts & ciam.local in recipients + shared distribution group
        setting = db.query(SystemSetting).filter_by(setting_key="daily_email_digest_schedule").first()
        cfg_val = {
            "enabled": True,
            "send_time": "07:00",
            "smtp_host": "smtp.office365.com",
            "smtp_port": 587,
            "smtp_user": "alert@windowasia.com",
            "smtp_password": "secret",
            "use_tls": True,
            "from_email": "Window Asia Central IAM <ciam-alert@windowasia.com>",
            "recipients": [
                "disabled.admin.test@windowasia.com",
                "disabled.ad.test@windowasia.com",
                "test.1.sim@ciam.local",
                "security-group@windowasia.com",
            ],
            "notify_admins_enabled": True,
        }
        if not setting:
            db.add(SystemSetting(setting_key="daily_email_digest_schedule", setting_value=cfg_val))
        else:
            setting.setting_value = cfg_val
            from sqlalchemy.orm.attributes import flag_modified
            flag_modified(setting, "setting_value")
        db.commit()

        with patch("app.services.daily_digest_service._send_smtp_sync") as mock_smtp:
            mock_smtp.return_value = (True, "Delivered")
            res = asyncio.run(send_daily_digest_email(
                db=db,
                triggered_by="TEST_DISABLED_FILTER",
                include_admins=True,
            ))

            assert res["success"] is True
            assert "active.admin.test@windowasia.com" in res["recipients"]
            assert "security-group@windowasia.com" in res["recipients"]
            assert "portal.only.test@windowasia.com" not in res["recipients"]
            assert "test.1.sim@ciam.local" not in res["recipients"]
            assert "disabled.admin.test@windowasia.com" not in res["recipients"]
            assert "disabled.ad.test@windowasia.com" not in res["recipients"]
            assert "disabled.m365.test@windowasia.com" not in res["recipients"]

            skipped_emails = {item["email"] for item in res.get("skipped_recipients", [])}
            assert "test.1.sim@ciam.local" in skipped_emails
            assert "disabled.admin.test@windowasia.com" in skipped_emails
            assert "disabled.ad.test@windowasia.com" in skipped_emails
            assert "disabled.m365.test@windowasia.com" in skipped_emails

        # Passing ONLY disabled account in custom_recipients must refuse to send
        with patch("app.services.daily_digest_service._send_smtp_sync") as mock_smtp_blocked:
            res_blocked = asyncio.run(send_daily_digest_email(
                db=db,
                triggered_by="TEST_CUSTOM_DISABLED",
                custom_recipients=["disabled.ad.test@windowasia.com"],
            ))
            assert res_blocked["success"] is False
            mock_smtp_blocked.assert_not_called()
    finally:
        for u in test_usernames:
            db.query(AdminUser).filter(func.lower(AdminUser.username) == u).delete()
            ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == u).first()
            if ident:
                db.query(AppAccountMapping).filter(AppAccountMapping.identity_id == ident.id).delete()
                db.delete(ident)
        if created_m365:
            db.query(ConnectedApplication).filter(func.lower(ConnectedApplication.app_code) == "m365").delete()
        cur_setting = db.query(SystemSetting).filter_by(setting_key="daily_email_digest_schedule").first()
        if prev_setting_val is not None and cur_setting:
            cur_setting.setting_value = prev_setting_val
            from sqlalchemy.orm.attributes import flag_modified
            flag_modified(cur_setting, "setting_value")
        elif prev_setting_val is None and cur_setting:
            db.delete(cur_setting)
        db.commit()
        db.close()


def test_disabled_sender_account_blocks_email_sending():
    """Verify disabled accounts cannot be used as sender (from_email or smtp_user)."""
    from sqlalchemy import func
    from app.core.security import hash_password
    from app.models.user import AdminUser

    db = SessionLocal()
    prev_setting = db.query(SystemSetting).filter_by(setting_key="daily_email_digest_schedule").first()
    prev_setting_val = dict(prev_setting.setting_value) if (prev_setting and prev_setting.setting_value) else None

    try:
        db.query(AdminUser).filter(func.lower(AdminUser.username) == "disabled.sender").delete()
        db.add(AdminUser(
            username="disabled.sender",
            full_name="Disabled Sender",
            email="disabled.sender@windowasia.com",
            hashed_password=hash_password("Wa@Test2026!"),
            role="ADMIN",
            is_active=False,
        ))
        db.commit()

        setting = db.query(SystemSetting).filter_by(setting_key="daily_email_digest_schedule").first()
        cfg_val = {
            "enabled": True,
            "send_time": "07:00",
            "smtp_host": "smtp.office365.com",
            "smtp_port": 587,
            "smtp_user": "alert@windowasia.com",
            "smtp_password": "secret",
            "use_tls": True,
            "from_email": "Disabled Sender <disabled.sender@windowasia.com>",
            "recipients": ["security@windowasia.com"],
            "notify_admins_enabled": False,
        }
        if not setting:
            setting = SystemSetting(setting_key="daily_email_digest_schedule", setting_value=cfg_val)
            db.add(setting)
        else:
            setting.setting_value = cfg_val
            from sqlalchemy.orm.attributes import flag_modified
            flag_modified(setting, "setting_value")
        db.commit()

        with patch("app.services.daily_digest_service._send_smtp_sync") as mock_smtp:
            res = asyncio.run(send_daily_digest_email(
                db=db,
                triggered_by="TEST_DISABLED_FROM",
                custom_recipients=["security@windowasia.com"],
            ))
            assert res["success"] is False
            assert "disabled.sender@windowasia.com" in (res.get("error") or "")
            mock_smtp.assert_not_called()

        # Also test disabled smtp_user even with valid from_email
        setting = db.query(SystemSetting).filter_by(setting_key="daily_email_digest_schedule").first()
        setting.setting_value = {
            **cfg_val,
            "from_email": "Window Asia Central IAM <ciam-alert@windowasia.com>",
            "smtp_user": "disabled.sender@windowasia.com",
        }
        from sqlalchemy.orm.attributes import flag_modified
        flag_modified(setting, "setting_value")
        db.commit()

        with patch("app.services.daily_digest_service._send_smtp_sync") as mock_smtp2:
            res2 = asyncio.run(send_daily_digest_email(
                db=db,
                triggered_by="TEST_DISABLED_SMTP_USER",
                custom_recipients=["security@windowasia.com"],
            ))
            assert res2["success"] is False
            assert "disabled.sender@windowasia.com" in (res2.get("error") or "")
            mock_smtp2.assert_not_called()
    finally:
        db.query(AdminUser).filter(func.lower(AdminUser.username) == "disabled.sender").delete()
        cur_setting = db.query(SystemSetting).filter_by(setting_key="daily_email_digest_schedule").first()
        if prev_setting_val is not None and cur_setting:
            cur_setting.setting_value = prev_setting_val
            from sqlalchemy.orm.attributes import flag_modified
            flag_modified(cur_setting, "setting_value")
        elif prev_setting_val is None and cur_setting:
            db.delete(cur_setting)
        db.commit()
        db.close()


def test_offboard_deactivates_admin_user():
    """Verify one-click offboarding also disables matching AdminUser so email/Telegram notifications stop."""
    from unittest.mock import AsyncMock
    from sqlalchemy import func
    from app.core.security import hash_password
    from app.connectors.base import ConnectorResult
    from app.models.identity import MasterIdentity
    from app.models.user import AdminUser
    from app.schemas.offboarding import OffboardExecuteRequest
    from app.services.deprovisioning import execute_one_click_offboard
    from app.services.daily_digest_service import is_email_account_disabled

    db = SessionLocal()
    uname = "offboard.admin.test"
    try:
        db.query(AdminUser).filter(func.lower(AdminUser.username) == uname).delete()
        db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == uname).delete()
        db.commit()

        db.add(MasterIdentity(
            username=uname,
            full_name="Offboard Admin Test",
            email="offboard.admin.test@windowasia.com",
            is_active_in_ad=True,
        ))
        db.add(AdminUser(
            username=uname,
            full_name="Offboard Admin Test",
            email="offboard.admin.test@windowasia.com",
            hashed_password=hash_password("Wa@Test2026!"),
            role="ADMIN",
            is_active=True,
        ))
        db.commit()

        with patch("app.services.deprovisioning.AdProxyConnector.deprovision", new_callable=AsyncMock) as mock_ad_deprov:
            mock_ad_deprov.return_value = ConnectorResult(
                success=True,
                status_code=200,
                execution_mode="AD_PROXY",
                message="Disabled in AD",
                execution_time_ms=10,
            )
            asyncio.run(execute_one_click_offboard(
                db=db,
                request=OffboardExecuteRequest(username=uname, effective_date="2026-11-23", reason="Resigned"),
                actor_username="admin",
                ip_address="127.0.0.1",
            ))

        db.expire_all()
        admin_after = db.query(AdminUser).filter(func.lower(AdminUser.username) == uname).first()
        assert admin_after is not None
        assert admin_after.is_active is False
        disabled, _ = is_email_account_disabled(db, "offboard.admin.test@windowasia.com")
        assert disabled is True
    finally:
        db.query(AdminUser).filter(func.lower(AdminUser.username) == uname).delete()
        db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == uname).delete()
        db.commit()
        db.close()


def test_daily_digest_includes_yesterday_account_changes_and_hr_ghost():
    """Verify morning digest collects yesterday/24h created, disabled, re-enabled, governance, and HR-Ghost items."""
    from datetime import datetime, timedelta, timezone
    from sqlalchemy import func
    from app.models.identity import MasterIdentity

    db = SessionLocal()
    test_u = "digest.changes.test"
    now_utc = datetime.now(timezone.utc)
    yesterday_utc = now_utc - timedelta(hours=12)

    try:
        db.query(IamAuditLog).filter(func.lower(IamAuditLog.target_username) == test_u).delete()
        db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == test_u).delete()
        db.commit()

        # HR-Ghost identity (RESIGNED in HR while AD still active)
        db.add(MasterIdentity(
            username=test_u,
            full_name="Digest Changes Test",
            department="IT",
            is_active_in_ad=True,
            hr_status="RESIGNED",
        ))

        # Audit logs simulating yesterday's changes across all 4 categories
        db.add_all([
            IamAuditLog(
                actor_username="admin",
                action_type="PROVISION_USER",
                target_username=test_u,
                affected_app_code="irm",
                previous_status="NONE",
                new_status="ACTIVE",
                execution_mode="REST_API",
                reason="Created new account for onboarding",
                ip_address="127.0.0.1",
                status="SUCCESS",
                created_at=yesterday_utc,
            ),
            IamAuditLog(
                actor_username="HR-Watchtower",
                action_type="HR_AUTO_BLOCK_RESIGNED",
                target_username=test_u,
                affected_app_code="SSO_ALL",
                previous_status="ACTIVE",
                new_status="DISABLED",
                execution_mode="HR_WATCHTOWER",
                reason="HR resigned auto block",
                ip_address="127.0.0.1",
                status="SUCCESS",
                created_at=yesterday_utc,
            ),
            IamAuditLog(
                actor_username="Auto-Scheduler-04:00",
                action_type="AD_ACCOUNT_DISABLED",
                target_username=test_u,
                affected_app_code="ad",
                previous_status="ACTIVE",
                new_status="DISABLED",
                execution_mode="AD_PROXY",
                reason="Disabled in AD during sync",
                ip_address="127.0.0.1",
                status="SUCCESS",
                created_at=yesterday_utc,
            ),
            IamAuditLog(
                actor_username="admin",
                action_type="ENABLE_USER",
                target_username=test_u,
                affected_app_code="ad",
                previous_status="DISABLED",
                new_status="ACTIVE",
                execution_mode="AD_PROXY",
                reason="Re-enabled after leave",
                ip_address="127.0.0.1",
                status="SUCCESS",
                created_at=yesterday_utc,
            ),
            IamAuditLog(
                actor_username="admin",
                action_type="APPROVE_EXCEPTION",
                target_username=test_u,
                affected_app_code="qms",
                previous_status="DISCREPANCY",
                new_status="APPROVED_EXCEPTION",
                execution_mode="MANUAL_ACTION",
                reason="Approved temporary exception",
                ip_address="127.0.0.1",
                status="SUCCESS",
                created_at=yesterday_utc,
            ),
        ])
        db.commit()

        metrics = asyncio.run(collect_daily_digest_metrics(db))
        p24 = metrics["past_24h_activity"]
        assert p24["created_count"] >= 1
        assert p24["disabled_count"] >= 2
        assert p24["enabled_count"] >= 1
        assert p24["governance_count"] >= 1
        assert any(c["target_username"] == test_u and c["action_type"] == "PROVISION_USER" for c in p24["created_accounts"])
        assert any(c["target_username"] == test_u and c["action_type"] == "HR_AUTO_BLOCK_RESIGNED" for c in p24["disabled_accounts"])
        assert any(c["target_username"] == test_u and c["action_type"] == "AD_ACCOUNT_DISABLED" for c in p24["disabled_accounts"])
        assert any(c["target_username"] == test_u and c["action_type"] == "ENABLE_USER" for c in p24["enabled_accounts"])
        assert metrics["kpi"]["hr_ghost_accounts_count"] >= 1
        assert any(g["username"] == test_u and g.get("ghost_type") == "HR_GHOST" for g in metrics["hr_ghost_accounts"])

        html_out = render_daily_digest_html(metrics)
        assert "สร้างบัญชีใหม่" in html_out
        assert "ปิดใช้งาน / ลาออก" in html_out
        assert "เปิดใช้งานคืน" in html_out
        assert test_u in html_out
        assert "HR-Ghost" in html_out
    finally:
        db.query(IamAuditLog).filter(func.lower(IamAuditLog.target_username) == test_u).delete()
        db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == test_u).delete()
        db.commit()
        db.close()


def test_daily_digest_excludes_disabled_on_discovery_from_created_accounts():
    """Pre-existing disabled accounts discovered during sync must NOT appear as newly created."""
    from datetime import datetime, timezone
    from app.services.daily_digest_service import collect_daily_digest_metrics

    db = SessionLocal()
    test_u = "digest_disabled_disc_u"
    try:
        db.add(IamAuditLog(
            actor_username="SYNC:SAP_B1",
            action_type="SPOKE_ACCOUNT_DISCOVERED",
            target_username=test_u,
            affected_app_code="sap_b1",
            previous_status="NONE",
            new_status="DISABLED",
            execution_mode="SAP_B1",
            reason="ตรวจพบบัญชีครั้งแรกจาก SAP Business One (ERP) (ระงับสิทธิ์)",
            ip_address="127.0.0.1 (SYSTEM)",
            status="SUCCESS",
            created_at=datetime.now(timezone.utc),
        ))
        db.commit()

        metrics = asyncio.run(collect_daily_digest_metrics(db))
        p24 = metrics["past_24h_activity"]
        assert not any(c["target_username"] == test_u for c in p24["created_accounts"])
        assert not any(c["target_username"] == test_u for c in p24["all_changes"])
    finally:
        from sqlalchemy import func
        db.query(IamAuditLog).filter(func.lower(IamAuditLog.target_username) == test_u).delete()
        db.commit()
        db.close()


def test_daily_digest_reports_spoke_framework_versions():
    """Verify Daily Digest reports actual Spoke Framework versions (LATEST/OUTDATED/UNKNOWN/DIRECT_INFRA) and plain-text fallback."""
    from app.models.application import ConnectedApplication
    from app.schemas.application import CURRENT_SPOKE_FRAMEWORK_VERSION

    db = SessionLocal()
    test_codes = ["fw_test_latest", "fw_test_outdated", "fw_test_unknown", "fw_test_infra"]
    try:
        db.query(ConnectedApplication).filter(ConnectedApplication.app_code.in_(test_codes)).delete(
            synchronize_session=False
        )
        db.commit()

        db.add_all([
            ConnectedApplication(
                app_code="fw_test_latest",
                app_name="FW Latest App",
                connector_type="REST_API",
                is_active=True,
                health_status="ONLINE",
                spoke_sso_status="ACTIVE",
                spoke_framework_version=CURRENT_SPOKE_FRAMEWORK_VERSION,
            ),
            ConnectedApplication(
                app_code="fw_test_outdated",
                app_name="FW Outdated App",
                connector_type="REST_API",
                is_active=True,
                health_status="ONLINE",
                spoke_sso_status="ACTIVE",
                spoke_framework_version="v2.15.0",
            ),
            ConnectedApplication(
                app_code="fw_test_unknown",
                app_name="FW Unknown App",
                connector_type="SSO_ONLY",
                is_active=True,
                health_status="ONLINE",
                spoke_sso_status="ACTIVE",
                spoke_framework_version=None,
            ),
            ConnectedApplication(
                app_code="fw_test_infra",
                app_name="FW Infra Connector",
                connector_type="SAP_B1",
                is_active=True,
                health_status="ONLINE",
                spoke_sso_status="UNKNOWN",
                spoke_framework_version=None,
            ),
        ])
        db.commit()

        metrics = asyncio.run(collect_daily_digest_metrics(db))
        assert metrics["latest_framework_version"] == CURRENT_SPOKE_FRAMEWORK_VERSION
        kpi = metrics["kpi"]
        assert kpi["sso_spokes_total"] >= 3
        assert kpi["framework_latest_count"] >= 1
        assert kpi["framework_outdated_count"] >= 1
        assert kpi["framework_unknown_count"] >= 1

        by_code = {a["app_code"]: a for a in metrics["connected_apps"]}
        assert by_code["fw_test_latest"]["framework_status"] == "LATEST"
        assert by_code["fw_test_latest"]["spoke_framework_version"] == CURRENT_SPOKE_FRAMEWORK_VERSION
        assert by_code["fw_test_latest"]["is_framework_latest"] is True

        assert by_code["fw_test_outdated"]["framework_status"] == "OUTDATED"
        assert by_code["fw_test_outdated"]["spoke_framework_version"] == "2.15.0"
        assert by_code["fw_test_outdated"]["is_framework_latest"] is False

        assert by_code["fw_test_unknown"]["framework_status"] == "UNKNOWN"
        assert by_code["fw_test_unknown"]["spoke_framework_version"] is None
        assert by_code["fw_test_unknown"]["is_framework_latest"] is False

        assert by_code["fw_test_infra"]["is_direct_infra"] is True
        assert by_code["fw_test_infra"]["framework_status"] == "DIRECT_INFRA"
        assert by_code["fw_test_infra"]["spoke_framework_version"] is None

        html_out = render_daily_digest_html(metrics)
        assert "Framework" in html_out
        assert "มาตรฐาน Spoke Framework ล่าสุด" in html_out
        assert f"v{CURRENT_SPOKE_FRAMEWORK_VERSION}" in html_out
        assert f"✓ v{CURRENT_SPOKE_FRAMEWORK_VERSION}" in html_out
        assert "⚠️ v2.15.0" in html_out
        assert "ยังไม่ระบุ" in html_out
        assert "🛠️ Native Infra" in html_out

        with patch("app.services.daily_digest_service._send_smtp_sync") as mock_smtp:
            mock_smtp.return_value = (True, "Delivered")
            res = asyncio.run(send_daily_digest_email(
                db=db,
                triggered_by="TEST_FW_DIGEST",
                custom_recipients=["security@windowasia.com"],
            ))
            assert res["success"] is True
            _, kwargs = mock_smtp.call_args
            text_body = kwargs["text_content"]
            assert f"มาตรฐาน Spoke Framework ล่าสุด: v{CURRENT_SPOKE_FRAMEWORK_VERSION}" in text_body
            assert f"FW Latest App (fw_test_latest): v{CURRENT_SPOKE_FRAMEWORK_VERSION}" in text_body
            assert "FW Outdated App (fw_test_outdated): v2.15.0" in text_body
            assert "FW Unknown App (fw_test_unknown): ยังไม่ระบุ" in text_body
            assert "FW Infra Connector (fw_test_infra): Native Infra" in text_body
    finally:
        db.query(ConnectedApplication).filter(ConnectedApplication.app_code.in_(test_codes)).delete(
            synchronize_session=False
        )
        db.commit()
        db.close()


def test_daily_digest_includes_create_app_and_assign_spoke_access():
    """Verify CREATE_APP (new Spoke e.g. EPCS) and ASSIGN_SPOKE_ACCESS appear in Daily Digest 24h changes."""
    from datetime import datetime, timezone
    from app.models.audit import IamAuditLog
    from app.services.daily_digest_service import collect_daily_digest_metrics, render_daily_digest_html

    db = SessionLocal()
    created_ids = []
    try:
        now_utc = datetime.now(timezone.utc)
        l_app = IamAuditLog(
            actor_username="admin",
            action_type="CREATE_APP",
            target_username="epcs_test",
            affected_app_code="epcs_test",
            execution_mode="CIAM_CONSOLE",
            status="SUCCESS",
            reason="Registered new Spoke EPCS Test",
            created_at=now_utc,
        )
        l_assign = IamAuditLog(
            actor_username="admin",
            action_type="ASSIGN_SPOKE_ACCESS",
            target_username="epcs_user_test",
            affected_app_code="epcs_test",
            execution_mode="PORTAL_ADMIN",
            status="SUCCESS",
            reason="Assigned EPCS access from CIAM",
            created_at=now_utc,
        )
        l_lock = IamAuditLog(
            actor_username="admin",
            action_type="ADMIN_LOCK_STATUS",
            target_username="epcs_user_test",
            affected_app_code="epcs_test",
            execution_mode="CIAM_CONSOLE",
            status="SUCCESS",
            reason="Locked status",
            created_at=now_utc,
        )
        db.add_all([l_app, l_assign, l_lock])
        db.commit()
        created_ids = [l_app.id, l_assign.id, l_lock.id]
        assert l_lock.event_id == 4738

        metrics = asyncio.run(collect_daily_digest_metrics(db))
        p24 = metrics["past_24h_activity"]
        assert any(
            c["action_type"] == "ASSIGN_SPOKE_ACCESS" and c["target_username"] == "epcs_user_test"
            for c in p24["created_accounts"]
        )
        assert any(
            c["action_type"] == "CREATE_APP" and c["target_username"] == "epcs_test"
            for c in p24["governance_events"]
        )
        assert any(
            c["action_type"] == "ADMIN_LOCK_STATUS" and c["target_username"] == "epcs_user_test"
            for c in p24["governance_events"]
        )

        html_out = render_daily_digest_html(metrics)
        assert "epcs_user_test" in html_out
        assert "epcs_test" in html_out
    finally:
        if created_ids:
            db.query(IamAuditLog).filter(IamAuditLog.id.in_(created_ids)).delete(synchronize_session=False)
            db.commit()
        db.close()




