import base64
import json
import os
import struct

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.main import app
from app.models.user import AdminUser
from app.models.web_push import InAppNotification, WebPushSubscription
from app.services import web_push_service
from app.services.web_push_service import (
    _b64url_decode,
    _b64url_encode,
    build_vapid_headers,
    dispatch_admin_web_push,
    encrypt_web_push_payload,
    generate_vapid_keypair,
    revoke_user_push_subscriptions,
)

client = TestClient(app)


def _get_auth_header(username: str = "admin", password: str = "admin123"):
    res = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_rfc8291_aes128gcm_roundtrip_cryptography():
    """Verify RFC 8291 / 8188 aes128gcm encryption can be decrypted with the subscriber private key."""
    ua_private = ec.generate_private_key(ec.SECP256R1())
    ua_public = ua_private.public_key().public_bytes(
        encoding=serialization.Encoding.X962,
        format=serialization.PublicFormat.UncompressedPoint,
    )
    auth_secret = os.urandom(16)

    plaintext_obj = {"title": "CIAM Alert", "body": "ทดสอบภาษาไทย Web Push", "url": "/directory?ghostOnly=true"}
    plaintext_bytes = json.dumps(plaintext_obj, ensure_ascii=False).encode("utf-8")

    encrypted = encrypt_web_push_payload(
        payload_bytes=plaintext_bytes,
        p256dh_b64url=_b64url_encode(ua_public),
        auth_b64url=_b64url_encode(auth_secret),
    )

    # Parse RFC 8188 aes128gcm header: 16B salt | 4B rs | 1B idlen | idlen B sender key
    salt = encrypted[:16]
    rs, idlen = struct.unpack("!IB", encrypted[16:21])
    assert rs == 4096
    assert idlen == 65
    as_public = encrypted[21 : 21 + idlen]
    ciphertext = encrypted[21 + idlen :]

    as_pub_key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), as_public)
    ecdh_secret = ua_private.exchange(ec.ECDH(), as_pub_key)

    ikm = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=auth_secret,
        info=b"WebPush: info\x00" + ua_public + as_public,
    ).derive(ecdh_secret)
    cek = HKDF(
        algorithm=hashes.SHA256(),
        length=16,
        salt=salt,
        info=b"Content-Encoding: aes128gcm\x00",
    ).derive(ikm)
    nonce = HKDF(
        algorithm=hashes.SHA256(),
        length=12,
        salt=salt,
        info=b"Content-Encoding: nonce\x00",
    ).derive(ikm)

    decrypted_padded = AESGCM(cek).decrypt(nonce, ciphertext, None)
    assert decrypted_padded.endswith(b"\x02")
    decrypted = decrypted_padded[:-1]
    assert json.loads(decrypted.decode("utf-8")) == plaintext_obj


def test_rfc8292_vapid_es256_signature_verification():
    """Verify VAPID JWT claims and ES256 signature verify cleanly against the VAPID public key."""
    pub_b64, priv_pem = generate_vapid_keypair()
    headers = build_vapid_headers(
        endpoint="https://fcm.googleapis.com/fcm/send/sample-token-123",
        vapid_private_pem=priv_pem,
        vapid_public_b64url=pub_b64,
        subject="mailto:it-security@windowasia.com",
    )
    auth_header = headers["Authorization"]
    assert auth_header.startswith("vapid t=")
    assert f", k={pub_b64}" in auth_header

    token = auth_header.split("vapid t=")[1].split(", k=")[0]
    header_b64, payload_b64, sig_b64 = token.split(".")

    jwt_header = json.loads(_b64url_decode(header_b64).decode("utf-8"))
    jwt_payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    assert jwt_header == {"typ": "JWT", "alg": "ES256"}
    assert jwt_payload["aud"] == "https://fcm.googleapis.com"
    assert jwt_payload["sub"] == "mailto:it-security@windowasia.com"

    raw_sig = _b64url_decode(sig_b64)
    assert len(raw_sig) == 64
    r = int.from_bytes(raw_sig[:32], "big")
    s = int.from_bytes(raw_sig[32:], "big")
    der_sig = encode_dss_signature(r, s)

    pub_key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), _b64url_decode(pub_b64))
    pub_key.verify(der_sig, f"{header_b64}.{payload_b64}".encode("ascii"), ec.ECDSA(hashes.SHA256()))


def test_web_push_subscription_inbox_and_broadcast_lifecycle():
    """Verify VAPID endpoint, subscription CRUD, test-self, inbox read, and admin broadcast."""
    headers = _get_auth_header()

    # 1. Fetch public key
    r_key = client.get("/api/v1/notifications/vapid-public-key", headers=headers)
    assert r_key.status_code == 200
    key_data = r_key.json()
    assert key_data["enabled"] is True
    assert len(key_data["public_key"]) >= 80

    # Generate valid subscriber keys
    sub_priv = ec.generate_private_key(ec.SECP256R1())
    sub_pub_b64 = _b64url_encode(
        sub_priv.public_key().public_bytes(
            encoding=serialization.Encoding.X962,
            format=serialization.PublicFormat.UncompressedPoint,
        )
    )
    sub_auth_b64 = _b64url_encode(os.urandom(16))
    endpoint = "https://fcm.googleapis.com/fcm/send/ciam-test-endpoint-001"

    # 2. Register subscription
    r_sub = client.post(
        "/api/v1/notifications/subscriptions",
        json={
            "endpoint": endpoint,
            "keys": {"p256dh": sub_pub_b64, "auth": sub_auth_b64},
            "device_label": "Chrome on Windows (Test)",
        },
        headers=headers,
    )
    assert r_sub.status_code == 200
    assert r_sub.json()["is_active"] is True

    # 3. List own subscriptions
    r_list = client.get("/api/v1/notifications/subscriptions/me", headers=headers)
    assert r_list.status_code == 200
    assert any(s["endpoint"] == endpoint for s in r_list.json())

    # 4. Self test push (mocked HTTP 201 in conftest)
    r_test = client.post("/api/v1/notifications/test-self", headers=headers)
    assert r_test.status_code == 200
    assert r_test.json()["success"] is True
    assert r_test.json()["sent_count"] >= 1

    # 5. Admin config GET/PUT & broadcast + Audit Log IP recording
    r_cfg = client.get("/api/v1/notifications/config", headers=headers)
    assert r_cfg.status_code == 200
    assert r_cfg.json()["active_subscriptions_count"] >= 1

    r_cfg_put = client.put(
        "/api/v1/notifications/config",
        json={"notify_on_health_report": True},
        headers=headers,
    )
    assert r_cfg_put.status_code == 200
    assert r_cfg_put.json()["config"]["notify_on_health_report"] is True

    r_bc = client.post(
        "/api/v1/notifications/broadcast",
        json={
            "title": "ทดสอบประกาศ PWA",
            "body": "ระบบพร้อมแจ้งเตือนผ่าน Web Push แล้ว",
            "url": "/portal",
            "target": "admins",
            "severity": "info",
        },
        headers=headers,
    )
    assert r_bc.status_code == 200
    assert r_bc.json()["sent_count"] >= 1

    # Verify Audit Logs recorded non-empty IP addresses
    from app.models.audit import IamAuditLog
    db_chk = SessionLocal()
    try:
        cfg_log = (
            db_chk.query(IamAuditLog)
            .filter_by(action_type="WEB_PUSH_CONFIG_UPDATED")
            .order_by(IamAuditLog.id.desc())
            .first()
        )
        bc_log = (
            db_chk.query(IamAuditLog)
            .filter_by(action_type="WEB_PUSH_BROADCAST")
            .order_by(IamAuditLog.id.desc())
            .first()
        )
        assert cfg_log is not None and bool(cfg_log.ip_address)
        assert bc_log is not None and bool(bc_log.ip_address)
    finally:
        db_chk.close()

    # 6. Verify inbox items & mark read-all
    r_inbox = client.get("/api/v1/notifications/inbox", headers=headers)
    assert r_inbox.status_code == 200
    inbox_data = r_inbox.json()
    assert inbox_data["unread_count"] >= 1
    assert any(it["title"] == "ทดสอบประกาศ PWA" for it in inbox_data["items"])

    r_read_all = client.post("/api/v1/notifications/inbox/read-all", headers=headers)
    assert r_read_all.status_code == 200
    r_inbox_after = client.get("/api/v1/notifications/inbox", headers=headers)
    assert r_inbox_after.json()["unread_count"] == 0

    # 7. Unsubscribe endpoint
    r_del = client.delete(f"/api/v1/notifications/subscriptions?endpoint={endpoint}", headers=headers)
    assert r_del.status_code == 200
    assert r_del.json()["deactivated"] is True


def test_disabled_user_exclusion_and_410_pruning(monkeypatch):
    """Verify disabled users receive no push, offboard revokes subs, and HTTP 410 auto-prunes."""
    import asyncio

    db = SessionLocal()
    try:
        # Prepare test admin user & active subscription
        disabled_admin = db.query(AdminUser).filter_by(username="push.disabled.admin").first()
        if not disabled_admin:
            disabled_admin = AdminUser(
                username="push.disabled.admin",
                hashed_password=hash_password("TempPass#2026"),
                full_name="Disabled Push Admin",
                email="push.disabled@windowasia.com",
                role="ADMIN",
                is_active=False,
            )
            db.add(disabled_admin)
            db.commit()
            db.refresh(disabled_admin)
        else:
            disabled_admin.is_active = False
            db.commit()

        sub_priv = ec.generate_private_key(ec.SECP256R1())
        pub_b64 = _b64url_encode(
            sub_priv.public_key().public_bytes(
                encoding=serialization.Encoding.X962,
                format=serialization.PublicFormat.UncompressedPoint,
            )
        )
        auth_b64 = _b64url_encode(os.urandom(16))

        dis_ep = "https://fcm.googleapis.com/fcm/send/disabled-user-ep"
        dis_sub = db.query(WebPushSubscription).filter_by(endpoint=dis_ep).first()
        if not dis_sub:
            dis_sub = WebPushSubscription(
                user_id=disabled_admin.id,
                username=disabled_admin.username,
                endpoint=dis_ep,
                p256dh=pub_b64,
                auth=auth_b64,
                is_active=True,
            )
            db.add(dis_sub)
        else:
            dis_sub.is_active = True

        # Active admin with an endpoint that will return 410 Gone
        main_admin = db.query(AdminUser).filter_by(username="admin").first()
        gone_ep = "https://fcm.googleapis.com/fcm/send/gone-410-ep"
        gone_sub = db.query(WebPushSubscription).filter_by(endpoint=gone_ep).first()
        if not gone_sub:
            gone_sub = WebPushSubscription(
                user_id=main_admin.id,
                username=main_admin.username,
                endpoint=gone_ep,
                p256dh=pub_b64,
                auth=auth_b64,
                is_active=True,
            )
            db.add(gone_sub)
        else:
            gone_sub.is_active = True
        db.commit()

        called_endpoints = []

        async def _mock_gone_push(endpoint: str, body: bytes, headers: dict):
            called_endpoints.append(endpoint)
            if endpoint == gone_ep:
                return 410, "Gone"
            return 201, "Created"

        monkeypatch.setattr(web_push_service, "_post_web_push_http", _mock_gone_push)

        asyncio.run(
            dispatch_admin_web_push(
                db=db,
                title="Security Test",
                body="Checking disabled exclusion and 410 pruning",
                url="/",
                category="SECURITY",
                persist_inbox=False,
            )
        )

        # Disabled admin endpoint must NOT be called
        assert dis_ep not in called_endpoints
        # 410 endpoint was called once and auto-deactivated
        assert gone_ep in called_endpoints
        db.expire_all()
        refreshed_gone = db.query(WebPushSubscription).filter_by(endpoint=gone_ep).first()
        assert refreshed_gone.is_active is False

        # Test offboard revocation helper
        dis_sub.is_active = True
        db.commit()
        revoked = revoke_user_push_subscriptions(db, "push.disabled.admin")
        assert revoked >= 1
        db.expire_all()
        assert db.query(WebPushSubscription).filter_by(endpoint=dis_ep).first().is_active is False
    finally:
        db.close()


def test_mobile_web_push_high_urgency_badge_and_diagnostics(monkeypatch):
    """Verify high urgency default, unique non-collapsing tags, unread_count payload, and provider diagnostics."""
    import asyncio
    import json as json_mod

    headers = _get_auth_header()
    db = SessionLocal()
    ep_apple = "https://web.push.apple.com/QTestMobilePushEndpoint001"
    ep_fcm_err = "https://fcm.googleapis.com/fcm/send/MobileErrTest002"
    try:
        sub_priv = ec.generate_private_key(ec.SECP256R1())
        pub_b64 = _b64url_encode(
            sub_priv.public_key().public_bytes(
                encoding=serialization.Encoding.X962,
                format=serialization.PublicFormat.UncompressedPoint,
            )
        )
        auth_b64 = _b64url_encode(os.urandom(16))

        for ep, label in ((ep_apple, "Safari on iOS"), (ep_fcm_err, "Chrome on Android")):
            r_reg = client.post(
                "/api/v1/notifications/subscriptions",
                json={"endpoint": ep, "keys": {"p256dh": pub_b64, "auth": auth_b64}, "device_label": label},
                headers=headers,
            )
            assert r_reg.status_code == 200

        # Verify /subscriptions/me exposes provider_host and failure_count
        r_me = client.get("/api/v1/notifications/subscriptions/me", headers=headers)
        assert r_me.status_code == 200
        by_ep = {item["endpoint"]: item for item in r_me.json()}
        assert by_ep[ep_apple]["provider_host"] == "web.push.apple.com"
        assert "failure_count" in by_ep[ep_apple]

        # Capture Urgency header & verify unread_count + non-collapsing tag in _build_push_payload
        captured_headers = []

        async def _capture_push(endpoint: str, body: bytes, hdrs: dict):
            captured_headers.append((endpoint, hdrs))
            if endpoint == ep_fcm_err:
                return 403, "Forbidden Test"
            return 201, "Created"

        monkeypatch.setattr(web_push_service, "_post_web_push_http", _capture_push)

        built_p1 = web_push_service._build_push_payload("T", "B", "/", "SECURITY", "critical", unread_count=5)
        assert built_p1["unread_count"] == 5
        assert built_p1["tag"].startswith("ciam-security-")
        assert built_p1["tag"] != "ciam-security"
        assert json_mod.loads(json_mod.dumps(built_p1))["unread_count"] == 5

        res = asyncio.run(
            dispatch_admin_web_push(
                db=db,
                title="Mobile High Urgency Test",
                body="Should wake locked Android & badge iOS",
                url="/",
                category="SECURITY",
                persist_inbox=True,
            )
        )
        assert res["sent_count"] >= 1
        assert any("Chrome on Android (fcm.googleapis.com): HTTP 403" in e for e in res["errors"])
        apple_calls = [h for ep, h in captured_headers if ep == ep_apple]
        assert apple_calls and apple_calls[0].get("Urgency") == "high"
    finally:
        for ep in (ep_apple, ep_fcm_err):
            row = db.query(WebPushSubscription).filter_by(endpoint=ep).first()
            if row:
                db.delete(row)
        db.commit()
        db.close()
