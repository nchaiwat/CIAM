import uuid
from fastapi.testclient import TestClient

from app.core.bot_defense import ai_chat_rate_limiter, oauth_rate_limiter
from app.core.database import SessionLocal
from app.core.security import create_access_token, hash_password
from app.main import app
from app.mcp.remote import MCP_STATIC_KEY
from app.models.application import ConnectedApplication
from app.models.audit import IamAuditLog
from app.models.identity import MasterIdentity
from app.models.user import AdminUser
from app.models.web_push import InAppNotification
from app.schemas.application import CURRENT_SPOKE_FRAMEWORK_VERSION

client = TestClient(app)


def _get_super_admin_headers() -> dict:
    res = client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_api2_unauthenticated_requests_rejected_no_dev_fallback():
    """OWASP API2: Missing Authorization header must ALWAYS return 401 (no dev fallback)."""
    protected_gets = [
        "/api/v1/dashboard/summary",
        "/api/v1/directory/users",
        "/api/v1/applications",
        "/api/v1/applications/spec/download",
        "/api/v1/api/v1/applications/spec/download",
        "/api/v1/audit-logs",
        "/api/v1/oauth/portal/apps",
        "/api/v1/oauth/portal/rdp/wa_rdt2.rdp",
    ]
    for path in protected_gets:
        res = client.get(path)
        assert res.status_code == 401, f"Expected 401 on {path}, got {res.status_code}"

    launch_res = client.post("/api/v1/oauth/portal/launch", json={"client_id": "irm-spoke-client"})
    assert launch_res.status_code == 401


def test_api5_bfla_rbac_enforced_for_auditor_and_admin():
    """OWASP API5: AUDITOR is strictly read-only; ADMIN cannot alter SUPER_ADMIN."""
    db = SessionLocal()
    uid = uuid.uuid4().hex[:6]
    auditor_uname = f"owasp_auditor_{uid}"
    admin_uname = f"owasp_admin_{uid}"
    try:
        for uname, role in ((auditor_uname, "AUDITOR"), (admin_uname, "ADMIN")):
            db.add(
                AdminUser(
                    username=uname,
                    hashed_password=hash_password("TestPass!2026"),
                    full_name=f"Test {role}",
                    role=role,
                    is_active=True,
                )
            )
        db.commit()

        auditor_hdrs = {"Authorization": f"Bearer {create_access_token(auditor_uname)}"}
        admin_hdrs = {"Authorization": f"Bearer {create_access_token(admin_uname)}"}

        # AUDITOR can read allowed monitoring/governance routes
        for read_path in (
            "/api/v1/dashboard/summary",
            "/api/v1/directory/users",
            "/api/v1/applications",
            "/api/v1/audit-logs",
            "/api/v1/applications/spec/download",
            "/api/v1/system/blueprint",
        ):
            r = client.get(read_path, headers=auditor_hdrs)
            assert r.status_code == 200, f"AUDITOR should read {read_path}, got {r.status_code}: {r.text}"

        # AUDITOR is blocked (403) from write/admin/credential endpoints
        app_row = db.query(ConnectedApplication).first()
        assert app_row is not None
        assert client.get(f"/api/v1/applications/{app_row.id}/credentials", headers=auditor_hdrs).status_code == 403
        assert client.post(
            "/api/v1/applications",
            json={"app_code": f"blk_{uid}", "app_name": "Blocked"},
            headers=auditor_hdrs,
        ).status_code == 403
        assert client.post(
            "/api/v1/offboarding/execute",
            json={"username": "admin", "effective_date": "2026-12-14", "reason": "test"},
            headers=auditor_hdrs,
        ).status_code == 403
        assert client.patch(
            f"/api/v1/auth/admins/{auditor_uname}/role",
            json={"role": "SUPER_ADMIN"},
            headers=auditor_hdrs,
        ).status_code == 403
        assert client.put(
            "/api/v1/notifications/config",
            json={"enabled": True},
            headers=auditor_hdrs,
        ).status_code == 403
        assert client.post(
            "/api/v1/notifications/broadcast",
            json={"title": "x", "body": "y"},
            headers=auditor_hdrs,
        ).status_code == 403
        assert client.put(
            "/api/v1/dashboard/daily-digest",
            json={"enabled": False},
            headers=auditor_hdrs,
        ).status_code == 403
        assert client.put(
            "/api/v1/ai/settings",
            json={"enabled": False},
            headers=auditor_hdrs,
        ).status_code == 403

        # ADMIN cannot modify a SUPER_ADMIN account's role
        demote_res = client.patch(
            "/api/v1/auth/admins/admin/role",
            json={"role": "PORTAL_USER"},
            headers=admin_hdrs,
        )
        assert demote_res.status_code == 403
    finally:
        for uname in (auditor_uname, admin_uname):
            row = db.query(AdminUser).filter(AdminUser.username == uname).first()
            if row:
                db.delete(row)
        db.commit()
        db.close()


def test_api1_bola_and_api3_bopla_protections():
    """OWASP API1 & API3: Inbox BOLA protection, profile field lock, and credential view audit log."""
    db = SessionLocal()
    uid = uuid.uuid4().hex[:6]
    portal_uname = f"owasp_portal_{uid}"
    other_uname = f"owasp_other_{uid}"
    notif_id = None
    try:
        u1 = AdminUser(
            username=portal_uname,
            hashed_password=hash_password("TestPass!2026"),
            full_name="Original Portal Name",
            email="orig@windowasia.com",
            role="PORTAL_USER",
            is_active=True,
        )
        u2 = AdminUser(
            username=other_uname,
            hashed_password=hash_password("TestPass!2026"),
            full_name="Other User",
            email="other@windowasia.com",
            role="PORTAL_USER",
            is_active=True,
        )
        ident1 = MasterIdentity(
            username=portal_uname,
            full_name="Original AD Name",
            email="ad_orig@windowasia.com",
            is_active_in_ad=True,
        )
        db.add_all([u1, u2, ident1])
        db.commit()
        db.refresh(u2)

        private_notif = InAppNotification(
            user_id=u2.id,
            target_role="USER",
            category="TEST",
            severity="info",
            title="Private Notification",
            body="Secret body",
            url="/portal",
            is_read=False,
        )
        db.add(private_notif)
        db.commit()
        db.refresh(private_notif)
        notif_id = private_notif.id

        u1_hdrs = {"Authorization": f"Bearer {create_access_token(portal_uname)}"}

        # API1 BOLA: User 1 cannot mark User 2's private notification as read
        bola_res = client.post(f"/api/v1/notifications/inbox/{notif_id}/read", headers=u1_hdrs)
        assert bola_res.status_code == 404
        db.refresh(private_notif)
        assert private_notif.is_read is False

        # API3 BOPLA: PORTAL_USER cannot overwrite MasterIdentity email/full_name via PUT /auth/profile
        prof_res = client.put(
            "/api/v1/auth/profile",
            json={
                "full_name": "Tampered Name",
                "email": "attacker@evil.example",
                "telegram_id": "@portal_tg",
            },
            headers=u1_hdrs,
        )
        assert prof_res.status_code == 200, prof_res.text
        db.refresh(ident1)
        assert ident1.full_name == "Original AD Name"
        assert ident1.email == "ad_orig@windowasia.com"
        assert ident1.telegram_id == "@portal_tg"

        # API3 + Audit: SUPER_ADMIN viewing credentials logs VIEW_APP_CREDENTIALS
        sa_hdrs = {**_get_super_admin_headers(), "X-Forwarded-For": "203.0.113.77"}
        app_row = db.query(ConnectedApplication).first()
        assert app_row is not None
        cred_res = client.get(f"/api/v1/applications/{app_row.id}/credentials", headers=sa_hdrs)
        assert cred_res.status_code == 200
        audit_row = (
            db.query(IamAuditLog)
            .filter(
                IamAuditLog.action_type == "VIEW_APP_CREDENTIALS",
                IamAuditLog.ip_address == "203.0.113.77",
            )
            .order_by(IamAuditLog.id.desc())
            .first()
        )
        assert audit_row is not None
    finally:
        if notif_id is not None:
            n = db.query(InAppNotification).filter(InAppNotification.id == notif_id).first()
            if n:
                db.delete(n)
        for uname in (portal_uname, other_uname):
            au = db.query(AdminUser).filter(AdminUser.username == uname).first()
            if au:
                db.delete(au)
            mi = db.query(MasterIdentity).filter(MasterIdentity.username == uname).first()
            if mi:
                db.delete(mi)
        db.commit()
        db.close()


def test_api7_ssrf_guards_on_web_push_and_applications():
    """OWASP API7: Reject metadata/internal push endpoints and cloud metadata base URLs."""
    sa_hdrs = _get_super_admin_headers()

    for bad_endpoint in (
        "https://169.254.169.254/latest/meta-data/",
        "https://127.0.0.1/hook",
        "https://evil.example.com/push/123",
        "http://fcm.googleapis.com/fcm/send/abc",
    ):
        res = client.post(
            "/api/v1/notifications/subscriptions",
            json={
                "endpoint": bad_endpoint,
                "keys": {"p256dh": "test_p256dh", "auth": "test_auth"},
            },
            headers=sa_hdrs,
        )
        assert res.status_code == 400, f"Expected 400 for {bad_endpoint}, got {res.status_code}"

    # Cloud metadata SSRF rejected in application registration and AI settings
    ssrf_app_res = client.post(
        "/api/v1/applications",
        json={
            "app_code": f"ssrf_{uuid.uuid4().hex[:6]}",
            "app_name": "SSRF Test",
            "connector_type": "REST_API",
            "base_url": "http://169.254.169.254/latest/meta-data/",
        },
        headers=sa_hdrs,
    )
    assert ssrf_app_res.status_code == 400

    ssrf_ai_res = client.put(
        "/api/v1/ai/settings",
        json={"base_url": "http://169.254.169.254/latest/meta-data/"},
        headers=sa_hdrs,
    )
    assert ssrf_ai_res.status_code == 400


def test_api4_api6_rate_limits_and_payload_size_cap():
    """OWASP API4 & API6: Enforce OAuth/AI rate limits (429) and body size limit (413)."""
    sa_hdrs = _get_super_admin_headers()
    test_ip = "198.51.100.42"
    oauth_rate_limiter.reset(test_ip)
    ai_chat_rate_limiter.reset("user:admin")

    try:
        # Exhaust 20/min OAuth authorize limit from non-whitelisted IP
        for _ in range(20):
            r = client.post(
                "/api/v1/oauth/authorize",
                json={
                    "client_id": "nonexistent-client",
                    "redirect_uri": "https://example.com/cb",
                    "username": "nobody",
                    "password": "wrong",
                },
                headers={"X-Forwarded-For": test_ip},
            )
            assert r.status_code != 429

        blocked_oauth = client.post(
            "/api/v1/oauth/authorize",
            json={
                "client_id": "nonexistent-client",
                "redirect_uri": "https://example.com/cb",
                "username": "nobody",
                "password": "wrong",
            },
            headers={"X-Forwarded-For": test_ip},
        )
        assert blocked_oauth.status_code == 429
        assert "Retry-After" in blocked_oauth.headers

        # Exhaust 20/min AI chat limit for user:admin
        for _ in range(20):
            ai_chat_rate_limiter.is_allowed("user:admin")
        blocked_ai = client.post(
            "/api/v1/ai/chat",
            json={"messages": [{"role": "user", "content": "hello"}]},
            headers=sa_hdrs,
        )
        assert blocked_ai.status_code == 429

        # Oversized Content-Length (> 2 MB) rejected with 413
        oversize_res = client.post(
            "/api/v1/applications",
            content=b"{}",
            headers={
                **sa_hdrs,
                "Content-Type": "application/json",
                "Content-Length": str(3 * 1024 * 1024),
            },
        )
        assert oversize_res.status_code == 413
    finally:
        oauth_rate_limiter.reset(test_ip)
        ai_chat_rate_limiter.reset("user:admin")


def test_api8_api9_security_headers_mcp_no_query_token_and_v2_18_spec():
    """OWASP API8/API9 & Spec v2.18.0: Security headers, MCP header-only auth, and v2.18.0 spec."""
    sa_hdrs = _get_super_admin_headers()

    health_res = client.get("/health")
    assert health_res.status_code == 200
    assert health_res.headers.get("x-content-type-options") == "nosniff"
    assert health_res.headers.get("x-frame-options") == "DENY"

    me_res = client.get("/api/v1/auth/me", headers=sa_hdrs)
    assert me_res.status_code == 200
    assert "no-store" in (me_res.headers.get("cache-control") or "")

    # MCP rejects ?token= query parameter (API2/API9), accepts Authorization Bearer header
    mcp_query_res = client.get(f"/mcp/messages?token={MCP_STATIC_KEY}")
    assert mcp_query_res.status_code == 401
    mcp_hdr_res = client.get("/mcp/messages", headers={"Authorization": f"Bearer {MCP_STATIC_KEY}"})
    assert mcp_hdr_res.status_code != 401

    assert CURRENT_SPOKE_FRAMEWORK_VERSION == "2.18.0"
    spec_res = client.get("/api/v1/applications/spec/download", headers=sa_hdrs)
    assert spec_res.status_code == 200
    assert "2.18.0" in spec_res.text
    assert "OWASP API Security Top 10 (2023)" in spec_res.text
