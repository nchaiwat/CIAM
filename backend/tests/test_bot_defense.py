import time
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.core.bot_defense import (
    SlidingWindowRateLimiter,
    auth_rate_limiter,
    create_login_challenge,
    verify_login_challenge,
    verify_submission_timing,
)
from app.core.config import settings
from app.core.database import SessionLocal
from app.models.audit import IamAuditLog

client = TestClient(app)

def test_sliding_window_rate_limiter_logic():
    """Unit test for SlidingWindowRateLimiter algorithm, limits, and whitelist."""
    limiter = SlidingWindowRateLimiter(default_limit=3, default_window_seconds=2)
    test_ip = "192.0.2.100"

    # 1. First 3 requests allowed
    ok1, rem1, retry1 = limiter.is_allowed(test_ip)
    assert ok1 is True
    assert rem1 == 2
    assert retry1 == 0

    ok2, rem2, retry2 = limiter.is_allowed(test_ip)
    assert ok2 is True
    assert rem2 == 1

    ok3, rem3, retry3 = limiter.is_allowed(test_ip)
    assert ok3 is True
    assert rem3 == 0

    # 2. 4th request within window rejected
    ok4, rem4, retry4 = limiter.is_allowed(test_ip)
    assert ok4 is False
    assert rem4 == 0
    assert retry4 > 0

    # 3. Whitelisted IP is always permitted
    for _ in range(10):
        ok_wl, _, _ = limiter.is_allowed("127.0.0.1")
        assert ok_wl is True

    # 4. Reset functionality
    limiter.reset(test_ip)
    ok_after_reset, _, _ = limiter.is_allowed(test_ip)
    assert ok_after_reset is True


def test_timing_guard_velocity_verification():
    """Test timing guard human vs bot velocity threshold."""
    now_ms = int(time.time() * 1000)

    # Missing render_ts allows backward compatibility
    valid_none, _ = verify_submission_timing(None)
    assert valid_none is True

    # Sub-second bot script submission (< 400ms)
    bot_ts = now_ms - 100  # 100ms ago
    valid_bot, delta_bot = verify_submission_timing(bot_ts, min_elapsed_ms=400)
    assert valid_bot is False
    assert delta_bot is not None and delta_bot < 400

    # Legitimate human submission (> 400ms, e.g. 1.2s)
    human_ts = now_ms - 1200
    valid_human, delta_human = verify_submission_timing(human_ts, min_elapsed_ms=400)
    assert valid_human is True
    assert delta_human is not None and delta_human >= 400


def test_api_login_rate_limiting_exceeded():
    """Integration test: auth endpoint enforces 10 req/min rate limit per IP with HTTP 429 and Retry-After."""
    custom_ip = "198.51.100.88"
    headers = {"X-Forwarded-For": custom_ip}
    auth_rate_limiter.reset(custom_ip)

    # Ensure admin user is unlocked before and after test
    db = SessionLocal()
    from app.models.user import AdminUser
    admin = db.query(AdminUser).filter(AdminUser.username == "admin").first()
    if admin:
        admin.locked_until = None
        admin.failed_login_attempts = 0
        db.commit()
    db.close()

    try:
        # First 10 requests from this IP are processed by login (may return 401 or 423)
        for i in range(10):
            res = client.post(
                "/api/v1/auth/login",
                json={"username": f"random_spray_user_{i}", "password": "wrong_password_test"},
                headers=headers
            )
            assert res.status_code in [401, 423]

        # 11th request must be intercepted by rate limiter returning HTTP 429
        res_blocked = client.post(
            "/api/v1/auth/login",
            json={"username": "random_spray_user_11", "password": "wrong_password_test"},
            headers=headers
        )
        assert res_blocked.status_code == 429
        assert "Retry-After" in res_blocked.headers
        assert "ถี่เกินกำหนด" in res_blocked.json()["detail"]

        # Verify audit log entry
        db = SessionLocal()
        rate_log = db.query(IamAuditLog).filter(
            IamAuditLog.action_type == "IP_RATE_LIMITED",
            IamAuditLog.ip_address == custom_ip
        ).order_by(IamAuditLog.id.desc()).first()
        assert rate_log is not None
        assert rate_log.execution_mode == "BOT_DEFENSE"
        db.close()

    finally:
        auth_rate_limiter.reset(custom_ip)
        db = SessionLocal()
        admin = db.query(AdminUser).filter(AdminUser.username == "admin").first()
        if admin:
            admin.locked_until = None
            admin.failed_login_attempts = 0
            db.commit()
        db.close()


def test_api_login_honeypot_trap():
    """Integration test: honeypot decoy fields reject bot and record audit log."""
    bot_ip = "198.51.100.99"
    headers = {"X-Forwarded-For": bot_ip}
    auth_rate_limiter.reset(bot_ip)

    res = client.post(
        "/api/v1/auth/login",
        json={
            "username": "admin",
            "password": "any_password",
            "corporate_fax": "automated_fax_spammer_bot"
        },
        headers=headers
    )
    assert res.status_code == 401
    assert "ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง" in res.json()["detail"]

    db = SessionLocal()
    honey_log = db.query(IamAuditLog).filter(
        IamAuditLog.action_type == "BOT_HONEYPOT_DETECTED",
        IamAuditLog.ip_address == bot_ip
    ).order_by(IamAuditLog.id.desc()).first()
    assert honey_log is not None
    assert "automated_fax_spammer_bot" in honey_log.details
    db.close()


def test_api_login_timing_velocity_guard():
    """Integration test: rapid automated form submission (< 400ms) is rejected with HTTP 400."""
    bot_ip = "198.51.100.77"
    headers = {"X-Forwarded-For": bot_ip}
    auth_rate_limiter.reset(bot_ip)

    now_ms = int(time.time() * 1000)
    # Submitted after only 50ms (impossible for human typing)
    fast_ts = now_ms - 50

    res = client.post(
        "/api/v1/auth/login",
        json={
            "username": "admin",
            "password": "any_password",
            "form_render_ts": fast_ts
        },
        headers=headers
    )
    assert res.status_code == 400
    assert "ตรวจพบความเร็วการส่งข้อมูลผิดปกติ" in res.json()["detail"]

    db = SessionLocal()
    timing_log = db.query(IamAuditLog).filter(
        IamAuditLog.action_type == "BOT_TIMING_VIOLATION",
        IamAuditLog.ip_address == bot_ip
    ).order_by(IamAuditLog.id.desc()).first()
    assert timing_log is not None
    assert timing_log.execution_mode == "BOT_DEFENSE"
    db.close()


def test_server_signed_login_challenge_unit():
    """Verify HMAC challenge issuance, clock-skew immunity, too-fast rejection, expiration, and tamper detection."""
    secret = "unit_test_hmac_secret_2026"
    issued_at = 1_700_000_000_000
    chal = create_login_challenge(secret, now_ms=issued_at)
    token = chal["challenge_token"]
    assert chal["server_ts_ms"] == issued_at
    assert chal["min_elapsed_ms"] == 350

    # Valid submission 1,200ms after challenge issued (pure server delta, immune to client clock skew)
    ok, delta, code = verify_login_challenge(token, secret, now_ms=issued_at + 1200)
    assert ok is True
    assert delta == 1200
    assert code == "OK"

    # Too fast (< 350ms)
    ok_fast, delta_fast, code_fast = verify_login_challenge(token, secret, now_ms=issued_at + 100)
    assert ok_fast is False
    assert delta_fast == 100
    assert code_fast == "TOO_FAST"

    # Expired (> 24 hours)
    ok_exp, _, code_exp = verify_login_challenge(token, secret, now_ms=issued_at + (25 * 3600 * 1000))
    assert ok_exp is False
    assert code_exp == "EXPIRED_CHALLENGE"

    # Tampered signature
    ok_tamper, _, code_tamper = verify_login_challenge(token + "x", secret, now_ms=issued_at + 2000)
    assert ok_tamper is False
    assert code_tamper == "INVALID_SIGNATURE"


def test_api_login_challenge_endpoint_and_enforcement():
    """Integration test: GET /login-challenge + POST /login challenge & client_elapsed_ms enforcement."""
    # 1. Challenge endpoint returns signed token with no-store Cache-Control
    ch_res = client.get("/api/v1/auth/login-challenge")
    assert ch_res.status_code == 200
    assert ch_res.headers.get("Cache-Control") == "no-store"
    ch_data = ch_res.json()
    assert "challenge_token" in ch_data
    assert ch_data["min_elapsed_ms"] == 350

    test_ip = "198.51.100.66"
    headers = {"X-Forwarded-For": test_ip}
    auth_rate_limiter.reset(test_ip)

    try:
        # 2. Fresh challenge (< 350ms) is rejected with BOT_TIMING_VIOLATION
        fast_res = client.post(
            "/api/v1/auth/login",
            json={
                "username": "admin",
                "password": "wrong_password",
                "login_challenge": ch_data["challenge_token"],
            },
            headers=headers,
        )
        assert fast_res.status_code == 400
        assert "ตรวจพบความเร็วการส่งข้อมูลผิดปกติ" in fast_res.json()["detail"]

        # 3. Aged valid challenge passes Timing Guard (and proceeds to password auth -> 200 for valid admin)
        aged_chal = create_login_challenge(settings.SECRET_KEY, now_ms=int(time.time() * 1000) - 2000)
        ok_res = client.post(
            "/api/v1/auth/login",
            json={
                "username": "admin",
                "password": "admin123",
                "login_challenge": aged_chal["challenge_token"],
            },
            headers=headers,
        )
        assert ok_res.status_code == 200
        assert "access_token" in ok_res.json()

        # 4. Expired challenge (> 24h) returns X-Challenge-Expired: 1
        old_chal = create_login_challenge(settings.SECRET_KEY, now_ms=int(time.time() * 1000) - (25 * 3600 * 1000))
        exp_res = client.post(
            "/api/v1/auth/login",
            json={
                "username": "admin",
                "password": "admin123",
                "login_challenge": old_chal["challenge_token"],
            },
            headers=headers,
        )
        assert exp_res.status_code == 400
        assert exp_res.headers.get("X-Challenge-Expired") == "1"

        # 5. Monotonic client_elapsed_ms fallback works when >= 350ms and blocks < 350ms
        fallback_fast = client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "admin123", "client_elapsed_ms": 120},
            headers=headers,
        )
        assert fallback_fast.status_code == 400

        fallback_ok = client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "admin123", "client_elapsed_ms": 950},
            headers=headers,
        )
        assert fallback_ok.status_code == 200
    finally:
        auth_rate_limiter.reset(test_ip)
