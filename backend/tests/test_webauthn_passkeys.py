import hashlib
import json
import secrets
import struct
from typing import Any, Tuple

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from fastapi.testclient import TestClient
from sqlalchemy import func

from app.core.database import SessionLocal
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models.application import ConnectedApplication
from app.models.audit import IamAuditLog
from app.models.identity import MasterIdentity
from app.models.mapping import AppAccountMapping
from app.models.user import AdminUser
from app.models.webauthn import UserPasskey, WebAuthnChallenge
from app.services.webauthn_service import b64url_encode, revoke_user_passkeys

client = TestClient(app)
ORIGIN = "https://ciam.windowasia.com"
RP_ID = "ciam.windowasia.com"


# Minimal CBOR encoder for test fixtures
def _cbor_uint(major: int, n: int) -> bytes:
    if n < 24:
        return bytes([(major << 5) | n])
    if n < 256:
        return bytes([(major << 5) | 24, n])
    if n < 65536:
        return bytes([(major << 5) | 25]) + struct.pack(">H", n)
    return bytes([(major << 5) | 26]) + struct.pack(">I", n)


def _cbor_encode(val: Any) -> bytes:
    if isinstance(val, int) and not isinstance(val, bool):
        if val >= 0:
            return _cbor_uint(0, val)
        return _cbor_uint(1, -1 - val)
    if isinstance(val, (bytes, bytearray)):
        b = bytes(val)
        return _cbor_uint(2, len(b)) + b
    if isinstance(val, str):
        b = val.encode("utf-8")
        return _cbor_uint(3, len(b)) + b
    if isinstance(val, dict):
        out = bytearray(_cbor_uint(5, len(val)))
        for k, v in val.items():
            out.extend(_cbor_encode(k))
            out.extend(_cbor_encode(v))
        return bytes(out)
    raise TypeError(f"Unsupported type: {type(val)}")


def _make_es256_attestation(
    challenge_b64: str,
    origin: str = ORIGIN,
    rp_id: str = RP_ID,
    flags: int = 0x45 | 0x18,  # UP + UV + BE + BS + AT
    sign_count: int = 0,
) -> Tuple[ec.EllipticCurvePrivateKey, str, dict]:
    priv = ec.generate_private_key(ec.SECP256R1())
    pub_nums = priv.public_key().public_numbers()
    cose_key = {
        1: 2,  # EC2
        3: -7,  # ES256
        -1: 1,  # P-256
        -2: pub_nums.x.to_bytes(32, "big"),
        -3: pub_nums.y.to_bytes(32, "big"),
    }
    cred_id = secrets.token_bytes(32)
    rp_hash = hashlib.sha256(rp_id.encode("utf-8")).digest()
    aaguid = b"\x00" * 16
    auth_data = (
        rp_hash
        + bytes([flags])
        + struct.pack(">I", sign_count)
        + aaguid
        + struct.pack(">H", len(cred_id))
        + cred_id
        + _cbor_encode(cose_key)
    )
    att_obj = _cbor_encode({"fmt": "none", "attStmt": {}, "authData": auth_data})
    client_data = json.dumps(
        {"type": "webauthn.create", "challenge": challenge_b64, "origin": origin}
    ).encode("utf-8")
    cred_id_b64 = b64url_encode(cred_id)
    payload = {
        "id": cred_id_b64,
        "rawId": cred_id_b64,
        "type": "public-key",
        "device_label": "iPhone Test (Face ID)",
        "response": {
            "clientDataJSON": b64url_encode(client_data),
            "attestationObject": b64url_encode(att_obj),
            "transports": ["internal"],
        },
    }
    return priv, cred_id_b64, payload


def _make_rs256_attestation(
    challenge_b64: str,
    origin: str = ORIGIN,
    rp_id: str = RP_ID,
    flags: int = 0x45,  # UP + UV + AT
    sign_count: int = 1,
) -> Tuple[rsa.RSAPrivateKey, str, dict]:
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_nums = priv.public_key().public_numbers()
    n_bytes = pub_nums.n.to_bytes((pub_nums.n.bit_length() + 7) // 8, "big")
    e_bytes = pub_nums.e.to_bytes((pub_nums.e.bit_length() + 7) // 8, "big")
    cose_key = {1: 3, 3: -257, -1: n_bytes, -2: e_bytes}
    cred_id = secrets.token_bytes(32)
    rp_hash = hashlib.sha256(rp_id.encode("utf-8")).digest()
    aaguid = b"\x00" * 16
    auth_data = (
        rp_hash
        + bytes([flags])
        + struct.pack(">I", sign_count)
        + aaguid
        + struct.pack(">H", len(cred_id))
        + cred_id
        + _cbor_encode(cose_key)
    )
    att_obj = _cbor_encode({"fmt": "none", "attStmt": {}, "authData": auth_data})
    client_data = json.dumps(
        {"type": "webauthn.create", "challenge": challenge_b64, "origin": origin}
    ).encode("utf-8")
    cred_id_b64 = b64url_encode(cred_id)
    payload = {
        "id": cred_id_b64,
        "rawId": cred_id_b64,
        "type": "public-key",
        "device_label": "Windows Hello Test",
        "response": {
            "clientDataJSON": b64url_encode(client_data),
            "attestationObject": b64url_encode(att_obj),
        },
    }
    return priv, cred_id_b64, payload


def _make_assertion(
    priv,
    cred_id_b64: str,
    challenge_b64: str,
    origin: str = ORIGIN,
    rp_id: str = RP_ID,
    flags: int = 0x1D,  # UP + UV + BE + BS
    sign_count: int = 0,
    tamper_sig: bool = False,
) -> dict:
    rp_hash = hashlib.sha256(rp_id.encode("utf-8")).digest()
    auth_data = rp_hash + bytes([flags]) + struct.pack(">I", sign_count)
    client_data = json.dumps(
        {"type": "webauthn.get", "challenge": challenge_b64, "origin": origin}
    ).encode("utf-8")
    signed_data = auth_data + hashlib.sha256(client_data).digest()
    if isinstance(priv, ec.EllipticCurvePrivateKey):
        sig = priv.sign(signed_data, ec.ECDSA(hashes.SHA256()))
    else:
        sig = priv.sign(signed_data, padding.PKCS1v15(), hashes.SHA256())
    if tamper_sig:
        sig = bytes([sig[0] ^ 0xFF]) + sig[1:]
    return {
        "id": cred_id_b64,
        "rawId": cred_id_b64,
        "type": "public-key",
        "response": {
            "clientDataJSON": b64url_encode(client_data),
            "authenticatorData": b64url_encode(auth_data),
            "signature": b64url_encode(sig),
        },
    }


def _cleanup_user(db, username: str):
    u = db.query(AdminUser).filter(func.lower(AdminUser.username) == username.lower()).first()
    if u:
        db.query(UserPasskey).filter(UserPasskey.user_id == u.id).delete()
    db.query(UserPasskey).filter(func.lower(UserPasskey.username) == username.lower()).delete()
    db.query(WebAuthnChallenge).filter(func.lower(WebAuthnChallenge.username) == username.lower()).delete()
    db.query(IamAuditLog).filter(func.lower(IamAuditLog.target_username) == username.lower()).delete()
    ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == username.lower()).first()
    if ident:
        db.query(AppAccountMapping).filter(AppAccountMapping.identity_id == ident.id).delete()
        db.delete(ident)
    if u:
        db.delete(u)
    db.commit()


def test_passkey_es256_register_login_icloud_zero_counter_and_bola():
    db = SessionLocal()
    u1_name = "pk.es256.user1"
    u2_name = "pk.es256.user2"
    try:
        _cleanup_user(db, u1_name)
        _cleanup_user(db, u2_name)
        pwd = hash_password("Wa@Pass2026!")
        db.add(AdminUser(username=u1_name, full_name="Passkey User 1", email="pk1@windowasia.com", hashed_password=pwd, role="PORTAL_USER", is_active=True))
        db.add(AdminUser(username=u2_name, full_name="Passkey User 2", email="pk2@windowasia.com", hashed_password=pwd, role="PORTAL_USER", is_active=True))
        db.add(MasterIdentity(username=u1_name, full_name="Passkey User 1", is_active_in_ad=True, hr_status="ACTIVE"))
        db.commit()

        h1 = {"Authorization": f"Bearer {create_access_token(u1_name)}", "Origin": ORIGIN}
        h2 = {"Authorization": f"Bearer {create_access_token(u2_name)}", "Origin": ORIGIN}

        # 1. Registration options & verify (ES256)
        opt_res = client.post("/api/v1/auth/webauthn/register/options", headers=h1)
        assert opt_res.status_code == 200, opt_res.text
        opt = opt_res.json()
        assert opt["rp"]["id"] == RP_ID

        priv, cred_id, att_payload = _make_es256_attestation(opt["challenge"])
        reg_res = client.post("/api/v1/auth/webauthn/register/verify", json=att_payload, headers=h1)
        assert reg_res.status_code == 200, reg_res.text
        pk_id = reg_res.json()["id"]
        assert reg_res.json()["device_label"] == "iPhone Test (Face ID)"
        assert reg_res.json()["backup_state"] is True

        # Replay of registration challenge must fail
        dup_res = client.post("/api/v1/auth/webauthn/register/verify", json=att_payload, headers=h1)
        assert dup_res.status_code == 400

        # 2. BOLA check: user2 cannot rename or delete user1's passkey
        assert client.patch(f"/api/v1/auth/webauthn/credentials/{pk_id}", json={"device_label": "Hacked"}, headers=h2).status_code == 404
        assert client.delete(f"/api/v1/auth/webauthn/credentials/{pk_id}", headers=h2).status_code == 404

        # 3. Discoverable (usernameless) login with iCloud 0->0 counter succeeds
        for _ in range(2):
            l_opt = client.post("/api/v1/auth/webauthn/login/options", json={}, headers={"Origin": ORIGIN}).json()
            assertion = _make_assertion(priv, cred_id, l_opt["challenge"], sign_count=0)
            l_res = client.post("/api/v1/auth/webauthn/login/verify", json=assertion, headers={"Origin": ORIGIN})
            assert l_res.status_code == 200, l_res.text
            assert l_res.json()["user"]["username"] == u1_name
            assert l_res.json()["access_token"]

        # 4. Tampered signature rejected
        l_opt2 = client.post("/api/v1/auth/webauthn/login/options", json={}, headers={"Origin": ORIGIN}).json()
        bad_sig = _make_assertion(priv, cred_id, l_opt2["challenge"], tamper_sig=True)
        assert client.post("/api/v1/auth/webauthn/login/verify", json=bad_sig, headers={"Origin": ORIGIN}).status_code == 401

        # 5. Wrong origin rejected
        l_opt3 = client.post("/api/v1/auth/webauthn/login/options", json={}, headers={"Origin": ORIGIN}).json()
        bad_orig = _make_assertion(priv, cred_id, l_opt3["challenge"], origin="https://evil.example.com")
        assert client.post("/api/v1/auth/webauthn/login/verify", json=bad_orig, headers={"Origin": ORIGIN}).status_code == 400

        # 6. Wrong RP ID hash rejected
        l_opt4 = client.post("/api/v1/auth/webauthn/login/options", json={}, headers={"Origin": ORIGIN}).json()
        bad_rp = _make_assertion(priv, cred_id, l_opt4["challenge"], rp_id="evil.example.com")
        assert client.post("/api/v1/auth/webauthn/login/verify", json=bad_rp, headers={"Origin": ORIGIN}).status_code == 400

        # 7. Missing UV flag (biometric bypassed) rejected
        l_opt5 = client.post("/api/v1/auth/webauthn/login/options", json={}, headers={"Origin": ORIGIN}).json()
        no_uv = _make_assertion(priv, cred_id, l_opt5["challenge"], flags=0x01)
        assert client.post("/api/v1/auth/webauthn/login/verify", json=no_uv, headers={"Origin": ORIGIN}).status_code == 401

        # 8. Replay of authentication challenge rejected
        assert client.post("/api/v1/auth/webauthn/login/verify", json=assertion, headers={"Origin": ORIGIN}).status_code == 400

        # 9. Audit log entries recorded
        actions = {
            r.action_type
            for r in db.query(IamAuditLog).filter(func.lower(IamAuditLog.target_username) == u1_name).all()
        }
        assert "PASSKEY_REGISTERED" in actions
        assert "PASSKEY_LOGIN_SUCCESS" in actions
        assert "PASSKEY_LOGIN_FAILED" in actions
    finally:
        _cleanup_user(db, u1_name)
        _cleanup_user(db, u2_name)
        db.close()


def test_passkey_rs256_clone_detection_and_zero_trust_revocation():
    db = SessionLocal()
    uname = "pk.rs256.user"
    try:
        _cleanup_user(db, uname)
        pwd = hash_password("Wa@Pass2026!")
        db.add(AdminUser(username=uname, full_name="RSA Passkey User", email="rsa@windowasia.com", hashed_password=pwd, role="PORTAL_USER", is_active=True))
        ident = MasterIdentity(username=uname, full_name="RSA Passkey User", is_active_in_ad=True, hr_status="ACTIVE")
        db.add(ident)
        db.commit()
        db.refresh(ident)

        headers = {"Authorization": f"Bearer {create_access_token(uname)}", "Origin": ORIGIN}
        opt = client.post("/api/v1/auth/webauthn/register/options", headers=headers).json()
        priv, cred_id, att = _make_rs256_attestation(opt["challenge"], sign_count=5)
        reg = client.post("/api/v1/auth/webauthn/register/verify", json=att, headers=headers)
        assert reg.status_code == 200, reg.text

        # Increasing counter (5 -> 6) succeeds
        l_opt = client.post("/api/v1/auth/webauthn/login/options", json={"username": uname}, headers={"Origin": ORIGIN}).json()
        assert len(l_opt["allowCredentials"]) == 1
        ok_a = _make_assertion(priv, cred_id, l_opt["challenge"], sign_count=6)
        assert client.post("/api/v1/auth/webauthn/login/verify", json=ok_a, headers={"Origin": ORIGIN}).status_code == 200

        # Cloned/regressed counter (6 -> 6) rejected + logged
        l_opt2 = client.post("/api/v1/auth/webauthn/login/options", json={"username": uname}, headers={"Origin": ORIGIN}).json()
        clone_a = _make_assertion(priv, cred_id, l_opt2["challenge"], sign_count=6)
        assert client.post("/api/v1/auth/webauthn/login/verify", json=clone_a, headers={"Origin": ORIGIN}).status_code == 401
        clone_log = db.query(IamAuditLog).filter(
            func.lower(IamAuditLog.target_username) == uname,
            IamAuditLog.action_type == "PASSKEY_CLONE_DETECTED",
        ).first()
        assert clone_log is not None

        # HR Resigned blocks login & auto-revokes passkey
        ident.hr_status = "RESIGNED"
        db.commit()
        l_opt3 = client.post("/api/v1/auth/webauthn/login/options", json={"username": uname}, headers={"Origin": ORIGIN}).json()
        res_a = _make_assertion(priv, cred_id, l_opt3["challenge"], sign_count=7)
        assert client.post("/api/v1/auth/webauthn/login/verify", json=res_a, headers={"Origin": ORIGIN}).status_code == 403
        active_pks = db.query(UserPasskey).filter(func.lower(UserPasskey.username) == uname, UserPasskey.is_active == True).count()
        assert active_pks == 0
    finally:
        _cleanup_user(db, uname)
        db.close()


def test_oauth_authorize_passkey_flow_and_entitlement():
    db = SessionLocal()
    uname = "pk.oidc.user"
    app_code = "pk_oidc_test_app"
    try:
        _cleanup_user(db, uname)
        db.query(ConnectedApplication).filter(ConnectedApplication.app_code == app_code).delete()
        db.commit()

        pwd = hash_password("Wa@Pass2026!")
        db.add(AdminUser(username=uname, full_name="OIDC Passkey User", email="pkoidc@windowasia.com", hashed_password=pwd, role="PORTAL_USER", is_active=True))
        ident = MasterIdentity(username=uname, full_name="OIDC Passkey User", is_active_in_ad=True, hr_status="ACTIVE")
        test_app = ConnectedApplication(
            app_code=app_code,
            app_name="Passkey OIDC App",
            connector_type="REST_API",
            base_url="https://pktest.windowasia.com",
            client_id="pk-oidc-client",
            client_secret="pk-oidc-secret",
            redirect_uris="https://pktest.windowasia.com/auth/callback",
            is_active=True,
            sso_enabled=True,
        )
        db.add_all([ident, test_app])
        db.commit()
        db.refresh(ident)
        db.refresh(test_app)

        headers = {"Authorization": f"Bearer {create_access_token(uname)}", "Origin": ORIGIN}
        opt = client.post("/api/v1/auth/webauthn/register/options", headers=headers).json()
        priv, cred_id, att = _make_es256_attestation(opt["challenge"])
        assert client.post("/api/v1/auth/webauthn/register/verify", json=att, headers=headers).status_code == 200

        # 1. Without AppAccountMapping -> 403
        l_opt = client.post("/api/v1/auth/webauthn/login/options", json={}, headers={"Origin": ORIGIN}).json()
        a1 = _make_assertion(priv, cred_id, l_opt["challenge"], sign_count=0)
        deny_res = client.post(
            "/api/v1/oauth/authorize/passkey",
            json={
                "client_id": "pk-oidc-client",
                "redirect_uri": "https://pktest.windowasia.com/auth/callback",
                "state": "xyz123",
                "assertion": a1,
            },
            headers={"Origin": ORIGIN},
        )
        assert deny_res.status_code == 403

        # 2. With active AppAccountMapping -> 200 + code + redirect_to
        db.add(AppAccountMapping(identity_id=ident.id, application_id=test_app.id, app_username=uname, is_active_in_app=True))
        db.commit()
        l_opt2 = client.post("/api/v1/auth/webauthn/login/options", json={}, headers={"Origin": ORIGIN}).json()
        a2 = _make_assertion(priv, cred_id, l_opt2["challenge"], sign_count=0)
        ok_res = client.post(
            "/api/v1/oauth/authorize/passkey",
            json={
                "client_id": "pk-oidc-client",
                "redirect_uri": "https://pktest.windowasia.com/auth/callback",
                "state": "xyz456",
                "assertion": a2,
            },
            headers={"Origin": ORIGIN},
        )
        assert ok_res.status_code == 200, ok_res.text
        data = ok_res.json()
        assert data["status"] == "SUCCESS"
        assert data["code"]
        assert "code=" in data["redirect_to"]
        assert "state=xyz456" in data["redirect_to"]

        # 3. Direct helper revoke_user_passkeys works cleanly
        assert revoke_user_passkeys(db, uname) == 1
        db.commit()
    finally:
        _cleanup_user(db, uname)
        db.query(ConnectedApplication).filter(ConnectedApplication.app_code == app_code).delete()
        db.commit()
        db.close()
