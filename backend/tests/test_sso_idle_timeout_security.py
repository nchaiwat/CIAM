from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
from jose import jwt

from app.main import app
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.security import create_access_token, hash_password
from app.models.application import ConnectedApplication
from app.models.audit import IamAuditLog
from app.models.identity import MasterIdentity
from app.models.mapping import AppAccountMapping
from app.models.user import AdminUser

client = TestClient(app)


def _seed_sso_user_and_app(db, username: str, app_code: str, client_id: str, redirect_uri: str):
    user = db.query(AdminUser).filter(AdminUser.username == username).first()
    if not user:
        user = AdminUser(
            username=username,
            hashed_password=hash_password("TestPass!2026"),
            full_name="Idle Test User",
            email=f"{username}@windowasia.com",
            role="PORTAL_USER",
            is_active=True,
        )
        db.add(user)
        db.flush()
    else:
        user.is_active = True
        user.session_revoked_before = None
        user.last_activity_at = datetime.now(timezone.utc)

    ident = db.query(MasterIdentity).filter(MasterIdentity.username == username).first()
    if not ident:
        ident = MasterIdentity(
            username=username,
            full_name="Idle Test User",
            email=f"{username}@windowasia.com",
            is_active_in_ad=True,
        )
        db.add(ident)
        db.flush()

    spoke = db.query(ConnectedApplication).filter(ConnectedApplication.app_code == app_code).first()
    if not spoke:
        spoke = ConnectedApplication(
            app_code=app_code,
            app_name="Idle Test Spoke",
            connector_type="REST_API",
            base_url="https://idle-spoke.windowasia.com",
            client_id=client_id,
            client_secret="sec_idle_test",
            redirect_uris=redirect_uri,
            sso_enabled=True,
            is_active=True,
        )
        db.add(spoke)
        db.flush()

    mapping = db.query(AppAccountMapping).filter(
        AppAccountMapping.identity_id == ident.id,
        AppAccountMapping.application_id == spoke.id,
    ).first()
    if not mapping:
        mapping = AppAccountMapping(
            identity_id=ident.id,
            application_id=spoke.id,
            app_username=username,
            is_active_in_app=True,
            last_sync_status="IN_SYNC",
        )
        db.add(mapping)

    db.commit()
    return user, ident, spoke


def _cleanup_sso_user_and_app(db, username: str, app_code: str):
    db.rollback()
    db.query(IamAuditLog).filter(IamAuditLog.target_username == username).delete(synchronize_session=False)
    spoke = db.query(ConnectedApplication).filter(ConnectedApplication.app_code == app_code).first()
    if spoke:
        db.query(AppAccountMapping).filter(AppAccountMapping.application_id == spoke.id).delete(synchronize_session=False)
        db.delete(spoke)
    ident = db.query(MasterIdentity).filter(MasterIdentity.username == username).first()
    if ident:
        db.query(AppAccountMapping).filter(AppAccountMapping.identity_id == ident.id).delete(synchronize_session=False)
        db.delete(ident)
    user = db.query(AdminUser).filter(AdminUser.username == username).first()
    if user:
        db.delete(user)
    db.commit()


def test_logout_revokes_token_for_me_and_seamless_sso():
    db = SessionLocal()
    username = "idle_revoke.u"
    app_code = "idle_revoke_app"
    client_id = "idle-revoke-client"
    redirect_uri = "https://idle-spoke.windowasia.com/auth/callback"
    try:
        _seed_sso_user_and_app(db, username, app_code, client_id, redirect_uri)
        token = create_access_token(subject=username)
        headers = {"Authorization": f"Bearer {token}"}

        # Before logout: /auth/me and /oauth/authorize/seamless succeed
        assert client.get("/api/v1/auth/me", headers=headers).status_code == 200
        ok_sso = client.post(
            "/api/v1/oauth/authorize/seamless",
            json={"client_id": client_id, "redirect_uri": redirect_uri},
            headers=headers,
        )
        assert ok_sso.status_code == 200

        # Call POST /api/v1/auth/logout -> revokes session
        logout_res = client.post(
            "/api/v1/auth/logout",
            json={"reason": "idle_timeout"},
            headers=headers,
        )
        assert logout_res.status_code == 200
        assert logout_res.json()["status"] == "LOGGED_OUT"
        assert logout_res.json()["reason"] == "idle_timeout"

        # Old token must now be rejected with 401 and X-Session-Expired: revoked
        me_after = client.get("/api/v1/auth/me", headers=headers)
        assert me_after.status_code == 401
        assert me_after.headers.get("x-session-expired") == "revoked"

        sso_after = client.post(
            "/api/v1/oauth/authorize/seamless",
            json={"client_id": client_id, "redirect_uri": redirect_uri},
            headers=headers,
        )
        assert sso_after.status_code == 401
        assert sso_after.headers.get("x-session-expired") == "revoked"
    finally:
        _cleanup_sso_user_and_app(db, username, app_code)
        db.close()


def test_server_side_idle_timeout_blocks_me_and_seamless_sso():
    db = SessionLocal()
    username = "idle_expire.u"
    app_code = "idle_expire_app"
    client_id = "idle-expire-client"
    redirect_uri = "https://idle-spoke.windowasia.com/auth/callback"
    try:
        user, _, _ = _seed_sso_user_and_app(db, username, app_code, client_id, redirect_uri)
        old_time = datetime.now(timezone.utc) - timedelta(minutes=35)
        user.last_activity_at = old_time
        db.commit()

        # Mint a token whose issuance time was also 35 minutes ago (still within 8h JWT exp)
        exp_time = datetime.now(timezone.utc) + timedelta(hours=7)
        stale_token = jwt.encode(
            {
                "exp": exp_time,
                "iat": int(old_time.timestamp()),
                "auth_ts_ms": int(old_time.timestamp() * 1000),
                "sub": username,
            },
            settings.SECRET_KEY,
            algorithm=settings.ALGORITHM,
        )
        headers = {"Authorization": f"Bearer {stale_token}"}

        me_res = client.get("/api/v1/auth/me", headers=headers)
        assert me_res.status_code == 401
        assert me_res.headers.get("x-session-expired") == "idle_timeout"

        sso_res = client.post(
            "/api/v1/oauth/authorize/seamless",
            json={"client_id": client_id, "redirect_uri": redirect_uri},
            headers=headers,
        )
        assert sso_res.status_code == 401
        assert sso_res.headers.get("x-session-expired") == "idle_timeout"
    finally:
        _cleanup_sso_user_and_app(db, username, app_code)
        db.close()


def test_seamless_sso_rejects_prompt_login_idle_reason_and_max_age():
    db = SessionLocal()
    username = "idle_prompt.u"
    app_code = "idle_prompt_app"
    client_id = "idle-prompt-client"
    redirect_uri = "https://idle-spoke.windowasia.com/auth/callback"
    try:
        user, _, _ = _seed_sso_user_and_app(db, username, app_code, client_id, redirect_uri)
        issued_at = datetime.now(timezone.utc) - timedelta(seconds=30)
        user.last_activity_at = datetime.now(timezone.utc)
        db.commit()

        token = jwt.encode(
            {
                "exp": datetime.now(timezone.utc) + timedelta(hours=8),
                "iat": int(issued_at.timestamp()),
                "auth_ts_ms": int(issued_at.timestamp() * 1000),
                "sub": username,
            },
            settings.SECRET_KEY,
            algorithm=settings.ALGORITHM,
        )
        headers = {"Authorization": f"Bearer {token}"}

        for extra_payload in (
            {"prompt": "login"},
            {"reason": "idle_timeout"},
            {"max_age": 0},
        ):
            res = client.post(
                "/api/v1/oauth/authorize/seamless",
                json={"client_id": client_id, "redirect_uri": redirect_uri, **extra_payload},
                headers=headers,
            )
            assert res.status_code == 401
            assert res.headers.get("x-session-expired") == "reauth_required"

        # max_age=5 when token was issued 30s ago -> max_age_exceeded
        res_age = client.post(
            "/api/v1/oauth/authorize/seamless",
            json={"client_id": client_id, "redirect_uri": redirect_uri, "max_age": 5},
            headers=headers,
        )
        assert res_age.status_code == 401
        assert res_age.headers.get("x-session-expired") == "max_age_exceeded"
    finally:
        _cleanup_sso_user_and_app(db, username, app_code)
        db.close()


def test_oauth_authorize_meta_and_logout_forward_prompt_full_logout_and_reason():
    db = SessionLocal()
    username = "idle_meta.u"
    app_code = "idle_meta_app"
    client_id = "idle-meta-client"
    redirect_uri = "https://idle-spoke.windowasia.com/auth/callback"
    try:
        _seed_sso_user_and_app(db, username, app_code, client_id, redirect_uri)

        meta_res = client.get(
            "/api/v1/oauth/authorize",
            params={
                "response_type": "code",
                "client_id": client_id,
                "redirect_uri": redirect_uri,
                "prompt": "login",
                "max_age": "0",
                "reason": "idle_timeout",
                "format": "json",
            },
        )
        assert meta_res.status_code == 200
        meta_data = meta_res.json()
        assert meta_data["prompt"] == "login"
        assert meta_data["max_age"] == 0
        assert meta_data["reason"] == "idle_timeout"

        logout_res = client.get(
            "/api/v1/oauth/logout",
            params={
                "full_logout": "1",
                "reason": "idle_timeout",
                "post_logout_redirect_uri": "https://idle-spoke.windowasia.com/login",
            },
            follow_redirects=False,
        )
        assert logout_res.status_code == 302
        loc = logout_res.headers.get("location", "")
        assert loc.startswith("/oauth/logout?")
        assert "full_logout=1" in loc
        assert "reason=idle_timeout" in loc
        assert "post_logout_redirect_uri=" in loc
    finally:
        _cleanup_sso_user_and_app(db, username, app_code)
        db.close()


def test_portal_launch_appends_launch_portal_and_logout_validates_redirect_uri():
    db = SessionLocal()
    username = "launch_origin.u"
    app_code = "launch_origin_app"
    client_id = "launch-origin-client"
    redirect_uri = "https://launch-spoke.windowasia.com/auth/callback"
    try:
        _, _, spoke = _seed_sso_user_and_app(db, username, app_code, client_id, redirect_uri)
        spoke.base_url = "https://launch-spoke.windowasia.com"
        spoke.portal_launch_url = "https://launch-spoke.windowasia.com/auth/start?foo=bar"
        db.commit()

        token = create_access_token(subject=username)
        headers = {"Authorization": f"Bearer {token}"}

        # 1. POST /api/v1/oauth/portal/launch appends launch=portal and preserves existing params
        launch_res = client.post(
            "/api/v1/oauth/portal/launch",
            json={"client_id": client_id},
            headers=headers,
        )
        assert launch_res.status_code == 200, launch_res.text
        launch_url = launch_res.json()["launch_url"]
        assert "foo=bar" in launch_url
        assert "launch=portal" in launch_url

        # 2. GET /api/v1/oauth/logout forwards return_to_portal=1 and allows registered Spoke redirect URI
        portal_logout = client.get(
            "/api/v1/oauth/logout",
            params={
                "return_to_portal": "1",
                "post_logout_redirect_uri": "https://launch-spoke.windowasia.com/login",
            },
            follow_redirects=False,
        )
        assert portal_logout.status_code == 302
        loc = portal_logout.headers.get("location", "")
        assert "return_to_portal=1" in loc
        assert "post_logout_redirect_uri=https%3A%2F%2Flaunch-spoke.windowasia.com%2Flogin" in loc

        # 3. GET /api/v1/oauth/logout strips untrusted external post_logout_redirect_uri (Open Redirect guard)
        evil_logout = client.get(
            "/api/v1/oauth/logout",
            params={
                "full_logout": "1",
                "post_logout_redirect_uri": "https://evil.example.com/phish",
            },
            follow_redirects=False,
        )
        assert evil_logout.status_code == 302
        evil_loc = evil_logout.headers.get("location", "")
        assert "evil.example.com" not in evil_loc
        assert "post_logout_redirect_uri" not in evil_loc
    finally:
        _cleanup_sso_user_and_app(db, username, app_code)
        db.close()
