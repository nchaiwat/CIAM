import base64
import hashlib
import json
import logging
import secrets
import struct
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.audit import IamAuditLog
from app.models.identity import MasterIdentity
from app.models.user import AdminUser
from app.models.webauthn import UserPasskey, WebAuthnChallenge

logger = logging.getLogger("ciam.webauthn")

APPROVED_NON_AD_EXCEPTIONS = {
    "LOCAL_ACCOUNT",
    "SERVICE_ACCOUNT",
    "EXTERNAL_VENDOR",
    "SYSTEM_ACCOUNT",
}


# ---------------------------------------------------------------------------
# Base64URL helpers
# ---------------------------------------------------------------------------

def b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def b64url_decode(val: str) -> bytes:
    if not isinstance(val, str) or not val.strip():
        raise ValueError("Empty base64url string")
    clean = val.strip()
    pad = "=" * ((4 - len(clean) % 4) % 4)
    return base64.urlsafe_b64decode(clean + pad)


# ---------------------------------------------------------------------------
# Minimal RFC 8949 CBOR decoder (zero external dependencies)
# ---------------------------------------------------------------------------

_CBOR_BREAK = object()


def _cbor_read_uint(data: bytes, offset: int, addl: int) -> Tuple[Optional[int], int]:
    if addl < 24:
        return addl, offset
    if addl == 24:
        if offset + 1 > len(data):
            raise ValueError("Truncated CBOR uint8")
        return data[offset], offset + 1
    if addl == 25:
        if offset + 2 > len(data):
            raise ValueError("Truncated CBOR uint16")
        return struct.unpack_from(">H", data, offset)[0], offset + 2
    if addl == 26:
        if offset + 4 > len(data):
            raise ValueError("Truncated CBOR uint32")
        return struct.unpack_from(">I", data, offset)[0], offset + 4
    if addl == 27:
        if offset + 8 > len(data):
            raise ValueError("Truncated CBOR uint64")
        return struct.unpack_from(">Q", data, offset)[0], offset + 8
    if addl == 31:
        return None, offset  # indefinite length
    raise ValueError(f"Invalid CBOR additional info: {addl}")


def _cbor_decode_from(data: bytes, offset: int = 0, depth: int = 0) -> Tuple[Any, int]:
    if depth > 16:
        raise ValueError("CBOR nesting depth exceeded")
    if offset >= len(data):
        raise ValueError("Unexpected end of CBOR data")

    initial = data[offset]
    offset += 1
    major = initial >> 5
    addl = initial & 0x1F

    if major == 0:  # unsigned integer
        val, offset = _cbor_read_uint(data, offset, addl)
        if val is None:
            raise ValueError("Indefinite length invalid for CBOR uint")
        return val, offset

    if major == 1:  # negative integer
        val, offset = _cbor_read_uint(data, offset, addl)
        if val is None:
            raise ValueError("Indefinite length invalid for CBOR negint")
        return -1 - val, offset

    if major == 2:  # byte string
        length, offset = _cbor_read_uint(data, offset, addl)
        if length is None:
            chunks = bytearray()
            while True:
                item, offset = _cbor_decode_from(data, offset, depth + 1)
                if item is _CBOR_BREAK:
                    break
                if not isinstance(item, (bytes, bytearray)):
                    raise ValueError("Invalid chunk inside indefinite CBOR bytes")
                chunks.extend(item)
            return bytes(chunks), offset
        if offset + length > len(data):
            raise ValueError("Truncated CBOR byte string")
        return data[offset : offset + length], offset + length

    if major == 3:  # text string (UTF-8)
        length, offset = _cbor_read_uint(data, offset, addl)
        if length is None:
            parts: List[str] = []
            while True:
                item, offset = _cbor_decode_from(data, offset, depth + 1)
                if item is _CBOR_BREAK:
                    break
                if not isinstance(item, str):
                    raise ValueError("Invalid chunk inside indefinite CBOR text")
                parts.append(item)
            return "".join(parts), offset
        if offset + length > len(data):
            raise ValueError("Truncated CBOR text string")
        return data[offset : offset + length].decode("utf-8"), offset + length

    if major == 4:  # array
        length, offset = _cbor_read_uint(data, offset, addl)
        arr: List[Any] = []
        if length is None:
            while True:
                item, offset = _cbor_decode_from(data, offset, depth + 1)
                if item is _CBOR_BREAK:
                    break
                arr.append(item)
            return arr, offset
        for _ in range(length):
            item, offset = _cbor_decode_from(data, offset, depth + 1)
            arr.append(item)
        return arr, offset

    if major == 5:  # map
        length, offset = _cbor_read_uint(data, offset, addl)
        mapping: Dict[Any, Any] = {}
        if length is None:
            while True:
                key, offset = _cbor_decode_from(data, offset, depth + 1)
                if key is _CBOR_BREAK:
                    break
                val, offset = _cbor_decode_from(data, offset, depth + 1)
                if val is _CBOR_BREAK:
                    raise ValueError("Unexpected break in CBOR map value")
                mapping[key] = val
            return mapping, offset
        for _ in range(length):
            key, offset = _cbor_decode_from(data, offset, depth + 1)
            val, offset = _cbor_decode_from(data, offset, depth + 1)
            mapping[key] = val
        return mapping, offset

    if major == 6:  # semantic tag -> unwrap inner value
        _, offset = _cbor_read_uint(data, offset, addl)
        return _cbor_decode_from(data, offset, depth + 1)

    if major == 7:  # simple values / floats / break
        if addl == 20:
            return False, offset
        if addl == 21:
            return True, offset
        if addl in (22, 23):
            return None, offset
        if addl == 24:
            if offset + 1 > len(data):
                raise ValueError("Truncated CBOR simple value")
            return data[offset], offset + 1
        if addl == 25:
            if offset + 2 > len(data):
                raise ValueError("Truncated CBOR float16")
            return struct.unpack_from(">e", data, offset)[0], offset + 2
        if addl == 26:
            if offset + 4 > len(data):
                raise ValueError("Truncated CBOR float32")
            return struct.unpack_from(">f", data, offset)[0], offset + 4
        if addl == 27:
            if offset + 8 > len(data):
                raise ValueError("Truncated CBOR float64")
            return struct.unpack_from(">d", data, offset)[0], offset + 8
        if addl == 31:
            return _CBOR_BREAK, offset
        return addl, offset

    raise ValueError(f"Unsupported CBOR major type: {major}")


def cbor_decode(data: bytes) -> Any:
    value, _ = _cbor_decode_from(data, 0, 0)
    return value


# ---------------------------------------------------------------------------
# Origin / RP ID / Device label helpers
# ---------------------------------------------------------------------------

def _is_production() -> bool:
    return (settings.ENVIRONMENT or "").strip().lower() == "production" and not settings.DEBUG


def get_allowed_webauthn_origins() -> set[str]:
    candidates = [
        "https://ciam.windowasia.com",
        settings.FRONTEND_URL,
        *[o.strip() for o in (settings.CORS_ALLOWED_ORIGINS or "").split(",") if o.strip()],
    ]
    if not _is_production():
        candidates.extend([
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:3001",
            "http://127.0.0.1:3001",
        ])
    allowed: set[str] = set()
    for orig in candidates:
        clean = (orig or "").strip().rstrip("/")
        if clean and clean != "*":
            allowed.add(clean.lower())
    return allowed


def resolve_rp_id_and_origin(
    origin_header: Optional[str],
    host_header: Optional[str] = None,
) -> Tuple[str, str]:
    allowed = get_allowed_webauthn_origins()
    if origin_header:
        origin_clean = origin_header.strip().rstrip("/")
        if origin_clean.lower() in allowed:
            parsed = urlparse(origin_clean)
            if parsed.hostname:
                return parsed.hostname, origin_clean

    # Fallback to configured FRONTEND_URL or canonical production domain
    fe_clean = (settings.FRONTEND_URL or "").strip().rstrip("/")
    if fe_clean:
        parsed_fe = urlparse(fe_clean)
        if parsed_fe.hostname:
            if not _is_production() or parsed_fe.hostname not in ("localhost", "127.0.0.1"):
                return parsed_fe.hostname, fe_clean

    if _is_production():
        return "ciam.windowasia.com", "https://ciam.windowasia.com"
    if host_header:
        h = host_header.split(":")[0].strip()
        if h in ("localhost", "127.0.0.1"):
            return h, f"http://{host_header}"
    return "localhost", "http://localhost:3000"


def infer_device_label(user_agent: str) -> str:
    ua = (user_agent or "").lower()
    if "iphone" in ua:
        return "iPhone (Face ID / Touch ID)"
    if "ipad" in ua:
        return "iPad (Face ID / Touch ID)"
    if "android" in ua:
        return "Android (Biometrics)"
    if "macintosh" in ua or "mac os x" in ua:
        return "Mac (Touch ID)"
    if "windows" in ua:
        return "Windows Hello"
    return "Passkey Device"


def _normalize_username(username: Optional[str]) -> str:
    clean = (username or "").strip()
    if "\\" in clean:
        clean = clean.split("\\")[-1]
    if "@" in clean:
        clean = clean.split("@")[0]
    return clean.strip()


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _cose_key_to_pem(cose: Any) -> Tuple[str, int]:
    if not isinstance(cose, dict):
        raise ValueError("Invalid COSE key structure")
    kty = cose.get(1)
    alg = cose.get(3)

    if kty == 2:  # EC2 (P-256 / ES256)
        crv = cose.get(-1)
        x_bytes = cose.get(-2)
        y_bytes = cose.get(-3)
        if crv != 1 or not isinstance(x_bytes, bytes) or not isinstance(y_bytes, bytes):
            raise ValueError("Unsupported EC curve or missing coordinates (requires P-256)")
        if alg not in (-7, None):
            raise ValueError(f"Unsupported EC algorithm: {alg}")
        x_int = int.from_bytes(x_bytes, "big")
        y_int = int.from_bytes(y_bytes, "big")
        pub_key = ec.EllipticCurvePublicNumbers(x_int, y_int, ec.SECP256R1()).public_key()
        pem = pub_key.public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        ).decode("ascii")
        return pem, -7

    if kty == 3:  # RSA (RS256)
        n_bytes = cose.get(-1)
        e_bytes = cose.get(-2)
        if not isinstance(n_bytes, bytes) or not isinstance(e_bytes, bytes):
            raise ValueError("Missing RSA modulus or exponent")
        if alg not in (-257, None):
            raise ValueError(f"Unsupported RSA algorithm: {alg}")
        n_int = int.from_bytes(n_bytes, "big")
        e_int = int.from_bytes(e_bytes, "big")
        pub_key = rsa.RSAPublicNumbers(e_int, n_int).public_key()
        pem = pub_key.public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        ).decode("ascii")
        return pem, -257

    raise ValueError(f"Unsupported COSE key type: {kty}")


# ---------------------------------------------------------------------------
# Challenge persistence (single-use anti-replay)
# ---------------------------------------------------------------------------

def create_challenge(
    db: Session,
    challenge_type: str,
    rp_id: str,
    username: Optional[str] = None,
    ttl_seconds: int = 180,
) -> str:
    now = datetime.now(timezone.utc)
    # Opportunistic cleanup of stale challenges older than 1 hour
    try:
        cutoff = now - timedelta(hours=1)
        db.query(WebAuthnChallenge).filter(WebAuthnChallenge.expires_at < cutoff).delete(synchronize_session=False)
    except Exception:
        pass

    chal_str = b64url_encode(secrets.token_bytes(32))
    record = WebAuthnChallenge(
        challenge=chal_str,
        challenge_type=challenge_type,
        username=username,
        rp_id=rp_id,
        expires_at=now + timedelta(seconds=ttl_seconds),
        is_used=False,
    )
    db.add(record)
    db.commit()
    return chal_str


def _consume_challenge(
    db: Session,
    challenge_b64: str,
    expected_type: str,
    expected_username: Optional[str] = None,
) -> WebAuthnChallenge:
    record = (
        db.query(WebAuthnChallenge)
        .filter(WebAuthnChallenge.challenge == challenge_b64)
        .first()
    )
    if not record or record.challenge_type != expected_type:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="WebAuthn challenge ไม่ถูกต้องหรือหมดอายุ กรุณาลองใหม่อีกครั้ง",
        )
    if record.is_used:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="WebAuthn challenge นี้ถูกใช้งานไปแล้ว (Anti-Replay)",
        )
    if _as_utc(record.expires_at) < datetime.now(timezone.utc):
        record.is_used = True
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="WebAuthn challenge หมดเวลาแล้ว กรุณาลองใหม่อีกครั้ง",
        )
    if expected_username and record.username and record.username.lower() != expected_username.lower():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="WebAuthn challenge ไม่ตรงกับบัญชีผู้ใช้งาน",
        )
    record.is_used = True
    db.flush()
    return record


def _parse_client_data(client_data_b64: str, expected_type: str) -> Tuple[bytes, Dict[str, Any]]:
    try:
        client_data_bytes = b64url_decode(client_data_b64)
        client_data = json.loads(client_data_bytes.decode("utf-8"))
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="ข้อมูล clientDataJSON ไม่ถูกต้อง",
        )
    if client_data.get("type") != expected_type:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"ประเภทคำขอ WebAuthn ไม่ถูกต้อง (คาดหวัง {expected_type})",
        )
    origin = str(client_data.get("origin") or "").strip().rstrip("/").lower()
    if origin not in get_allowed_webauthn_origins():
        logger.warning("Rejected WebAuthn origin not in allowlist: %s", origin)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Origin ที่ส่งคำขอ WebAuthn ไม่ได้รับอนุญาต",
        )
    if not client_data.get("challenge"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="ไม่พบ challenge ใน clientDataJSON",
        )
    return client_data_bytes, client_data


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------

def create_registration_options(db: Session, user: AdminUser, rp_id: str) -> Dict[str, Any]:
    existing = (
        db.query(UserPasskey)
        .filter(UserPasskey.user_id == user.id, UserPasskey.is_active == True)
        .all()
    )
    exclude_credentials = []
    for cred in existing:
        item: Dict[str, Any] = {"type": "public-key", "id": cred.credential_id}
        if cred.transports:
            try:
                parsed_tr = json.loads(cred.transports)
                if isinstance(parsed_tr, list) and parsed_tr:
                    item["transports"] = parsed_tr
            except Exception:
                pass
        exclude_credentials.append(item)

    challenge = create_challenge(
        db=db,
        challenge_type="registration",
        rp_id=rp_id,
        username=user.username,
        ttl_seconds=180,
    )

    return {
        "rp": {"name": "Window Asia Central IAM", "id": rp_id},
        "user": {
            "id": b64url_encode(f"ciam-user-{user.id}".encode("utf-8")),
            "name": user.username,
            "displayName": user.full_name or user.username,
        },
        "challenge": challenge,
        "timeout": 120000,
        "attestation": "none",
        "pubKeyCredParams": [
            {"type": "public-key", "alg": -7},   # ES256 (iOS Face ID / Touch ID / Android / Windows Hello)
            {"type": "public-key", "alg": -257}, # RS256 fallback
        ],
        "authenticatorSelection": {
            "authenticatorAttachment": "platform",
            "residentKey": "required",
            "requireResidentKey": True,
            "userVerification": "required",
        },
        "excludeCredentials": exclude_credentials,
    }


def verify_and_store_registration(
    db: Session,
    user: AdminUser,
    payload: Dict[str, Any],
    client_ip: str,
    user_agent: str,
) -> UserPasskey:
    resp = payload.get("response") or {}
    client_data_b64 = resp.get("clientDataJSON") or ""
    attestation_b64 = resp.get("attestationObject") or ""
    if not client_data_b64 or not attestation_b64:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="ข้อมูลการลงทะเบียน Passkey ไม่ครบถ้วน",
        )

    _, client_data = _parse_client_data(client_data_b64, expected_type="webauthn.create")
    challenge = _consume_challenge(
        db=db,
        challenge_b64=str(client_data["challenge"]),
        expected_type="registration",
        expected_username=user.username,
    )

    try:
        attestation_bytes = b64url_decode(attestation_b64)
        attestation_obj = cbor_decode(attestation_bytes)
        auth_data = attestation_obj["authData"]
        if not isinstance(auth_data, (bytes, bytearray)):
            raise ValueError("authData is not bytes")
        auth_data = bytes(auth_data)
    except Exception as exc:
        logger.warning("Failed decoding attestationObject for %s: %s", user.username, exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="ไม่สามารถถอดรหัส attestationObject ได้",
        )

    if len(auth_data) < 55:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="authenticatorData สั้นเกินกำหนด")

    expected_rp_hash = hashlib.sha256(challenge.rp_id.encode("utf-8")).digest()
    if auth_data[0:32] != expected_rp_hash:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="RP ID Hash ไม่ตรงกับโดเมนระบบ")

    flags = auth_data[32]
    if not (flags & 0x01):  # UP - User Present
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="ไม่พบการยืนยันตัวตนจากผู้ใช้ (UP flag)")
    if not (flags & 0x04):  # UV - User Verified (Face ID / Biometrics / PIN)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="จำเป็นต้องเปิดการยืนยันตัวตนด้วย Biometrics / Face ID (UV flag)")
    if not (flags & 0x40):  # AT - Attested credential data included
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="ไม่พบข้อมูลกุญแจสาธารณะในข้อมูลลงทะเบียน (AT flag)")

    sign_count = int.from_bytes(auth_data[33:37], "big")
    aaguid_hex = auth_data[37:53].hex()
    cred_id_len = int.from_bytes(auth_data[53:55], "big")
    cred_id_end = 55 + cred_id_len
    if cred_id_end > len(auth_data):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="credentialId ใน authData เสียหาย")

    cred_id_bytes = auth_data[55:cred_id_end]
    cred_id_b64 = b64url_encode(cred_id_bytes)

    try:
        cose_key, _ = _cbor_decode_from(auth_data, cred_id_end, 0)
        public_key_pem, alg = _cose_key_to_pem(cose_key)
    except Exception as exc:
        logger.warning("Failed parsing COSE public key for %s: %s", user.username, exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"ไม่รองรับรูปแบบกุญแจสาธารณะของอุปกรณ์นี้: {exc}",
        )

    dup = db.query(UserPasskey).filter(UserPasskey.credential_id == cred_id_b64).first()
    if dup:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="อุปกรณ์หรือ Passkey นี้ถูกลงทะเบียนไว้ในระบบแล้ว",
        )

    custom_label = str(payload.get("device_label") or "").strip()[:150]
    device_label = custom_label or infer_device_label(user_agent)
    transports_raw = resp.get("transports") or payload.get("transports")
    transports_json = None
    if isinstance(transports_raw, list):
        transports_json = json.dumps([str(t)[:40] for t in transports_raw[:10]])

    passkey = UserPasskey(
        user_id=user.id,
        username=user.username,
        credential_id=cred_id_b64,
        public_key_pem=public_key_pem,
        algorithm=alg,
        sign_count=sign_count,
        aaguid=aaguid_hex,
        device_label=device_label,
        transports=transports_json,
        backup_eligible=bool(flags & 0x08),
        backup_state=bool(flags & 0x10),
        is_active=True,
    )
    db.add(passkey)
    db.add(
        IamAuditLog(
            actor_username=f"user:{user.username}",
            action_type="PASSKEY_REGISTERED",
            target_username=user.username,
            affected_app_code="CIAM",
            execution_mode="WEBAUTHN_PASSKEY",
            ip_address=client_ip,
            status="SUCCESS",
            reason=f"ลงทะเบียน Passkey / Face ID สำเร็จ ({device_label})",
            details=json.dumps(
                {
                    "device_label": device_label,
                    "algorithm": alg,
                    "backup_eligible": passkey.backup_eligible,
                    "backup_state": passkey.backup_state,
                    "user_agent": (user_agent or "")[:200],
                },
                ensure_ascii=False,
            ),
        )
    )
    db.commit()
    db.refresh(passkey)
    return passkey


# ---------------------------------------------------------------------------
# Authentication (Face ID / Passkey sign-in)
# ---------------------------------------------------------------------------

def create_authentication_options(
    db: Session,
    rp_id: str,
    username: Optional[str] = None,
) -> Dict[str, Any]:
    clean_username = _normalize_username(username)
    allow_creds: List[Dict[str, Any]] = []
    challenge_username: Optional[str] = None

    if clean_username:
        creds = (
            db.query(UserPasskey)
            .filter(
                func.lower(UserPasskey.username) == clean_username.lower(),
                UserPasskey.is_active == True,
            )
            .all()
        )
        for cred in creds:
            item: Dict[str, Any] = {"type": "public-key", "id": cred.credential_id}
            if cred.transports:
                try:
                    parsed_tr = json.loads(cred.transports)
                    if isinstance(parsed_tr, list) and parsed_tr:
                        item["transports"] = parsed_tr
                except Exception:
                    pass
            allow_creds.append(item)
        if allow_creds:
            challenge_username = creds[0].username

    challenge = create_challenge(
        db=db,
        challenge_type="authentication",
        rp_id=rp_id,
        username=challenge_username,
        ttl_seconds=180,
    )

    return {
        "challenge": challenge,
        "timeout": 120000,
        "rpId": rp_id,
        "userVerification": "required",
        "allowCredentials": allow_creds,
    }


def _verify_assertion_signature(
    public_key_pem: str,
    algorithm: int,
    signed_data: bytes,
    signature: bytes,
) -> bool:
    pub_key = serialization.load_pem_public_key(public_key_pem.encode("ascii"))
    try:
        if algorithm == -7 and isinstance(pub_key, ec.EllipticCurvePublicKey):
            pub_key.verify(signature, signed_data, ec.ECDSA(hashes.SHA256()))
            return True
        if algorithm == -257 and isinstance(pub_key, rsa.RSAPublicKey):
            pub_key.verify(signature, signed_data, padding.PKCS1v15(), hashes.SHA256())
            return True
        return False
    except InvalidSignature:
        return False
    except Exception as exc:
        logger.warning("Passkey signature verification error: %s", exc)
        return False


def revoke_user_passkeys(db: Session, username: str) -> int:
    """Deactivate all registered Passkeys / Face ID credentials belonging to an offboarded or disabled user."""
    uname_clean = (username or "").strip().lower()
    if not uname_clean:
        return 0
    rows = (
        db.query(UserPasskey)
        .filter(
            func.lower(UserPasskey.username) == uname_clean,
            UserPasskey.is_active == True,
        )
        .all()
    )
    count = 0
    for row in rows:
        row.is_active = False
        count += 1
    if count > 0:
        logger.info("Revoked %d Passkey credential(s) for user '%s'", count, username)
    return count


def verify_authentication_assertion(
    db: Session,
    payload: Dict[str, Any],
    client_ip: str,
    user_agent: str,
) -> Tuple[AdminUser, UserPasskey]:
    resp = payload.get("response") or {}
    client_data_b64 = resp.get("clientDataJSON") or ""
    auth_data_b64 = resp.get("authenticatorData") or ""
    sig_b64 = resp.get("signature") or ""
    raw_cred_id = str(payload.get("id") or payload.get("rawId") or "").strip()

    if not client_data_b64 or not auth_data_b64 or not sig_b64 or not raw_cred_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="ข้อมูลยืนยันตัวตนด้วย Face ID / Passkey ไม่ครบถ้วน",
        )

    client_data_bytes, client_data = _parse_client_data(client_data_b64, expected_type="webauthn.get")
    challenge = _consume_challenge(
        db=db,
        challenge_b64=str(client_data["challenge"]),
        expected_type="authentication",
    )

    try:
        cred_id_norm = b64url_encode(b64url_decode(raw_cred_id))
        auth_data = b64url_decode(auth_data_b64)
        signature = b64url_decode(sig_b64)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="รูปแบบข้อมูล WebAuthn Assertion ไม่ถูกต้อง",
        )

    passkey = (
        db.query(UserPasskey)
        .filter(UserPasskey.credential_id == cred_id_norm, UserPasskey.is_active == True)
        .first()
    )
    if not passkey:
        db.commit()  # persist challenge consumption
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="ไม่พบ Passkey นี้ในระบบ หรือถูกยกเลิกไปแล้ว กรุณาเข้าสู่ระบบด้วยรหัสผ่าน",
        )

    if challenge.username and passkey.username.lower() != challenge.username.lower():
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Passkey ไม่ตรงกับบัญชีที่ร้องขอ",
        )

    if len(auth_data) < 37:
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="authenticatorData สั้นเกินกำหนด")

    expected_rp_hash = hashlib.sha256(challenge.rp_id.encode("utf-8")).digest()
    if auth_data[0:32] != expected_rp_hash:
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="RP ID Hash ไม่ตรงกับโดเมนระบบ")

    flags = auth_data[32]
    if not (flags & 0x01) or not (flags & 0x04):
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="ต้องผ่านการยืนยันตัวตนด้วย Face ID / Biometrics ก่อนเข้าใช้งาน",
        )

    signed_data = auth_data + hashlib.sha256(client_data_bytes).digest()
    if not _verify_assertion_signature(passkey.public_key_pem, passkey.algorithm, signed_data, signature):
        db.add(
            IamAuditLog(
                actor_username=f"user:{passkey.username}",
                action_type="PASSKEY_LOGIN_FAILED",
                target_username=passkey.username,
                affected_app_code="CIAM",
                execution_mode="WEBAUTHN_PASSKEY",
                ip_address=client_ip,
                status="FAILED",
                reason="ลายเซ็นดิจิทัลของ Passkey ไม่ถูกต้อง",
                details=json.dumps({"passkey_id": passkey.id, "user_agent": (user_agent or "")[:200]}),
            )
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="การยืนยันตัวตนด้วย Passkey ล้มเหลว",
        )

    # Clone detection: iCloud/platform synced passkeys report 0->0, which MUST be allowed
    new_sign_count = int.from_bytes(auth_data[33:37], "big")
    if (passkey.sign_count > 0 or new_sign_count > 0) and new_sign_count <= passkey.sign_count:
        db.add(
            IamAuditLog(
                actor_username=f"user:{passkey.username}",
                action_type="PASSKEY_CLONE_DETECTED",
                target_username=passkey.username,
                affected_app_code="CIAM",
                execution_mode="WEBAUTHN_PASSKEY",
                ip_address=client_ip,
                status="FAILED",
                reason=f"ตรวจพบ sign_count ผิดปกติ ({passkey.sign_count} -> {new_sign_count})",
                details=json.dumps({"passkey_id": passkey.id, "device_label": passkey.device_label}),
            )
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="ตรวจพบความผิดปกติของ Passkey เพื่อความปลอดภัยกรุณาเข้าสู่ระบบด้วยรหัสผ่าน",
        )
    passkey.sign_count = new_sign_count

    # Zero-Trust Account & Directory Status Guardrails
    now = datetime.now(timezone.utc)
    user = db.query(AdminUser).filter(AdminUser.id == passkey.user_id).first()
    if not user:
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="ไม่พบบัญชีผู้ใช้งาน")

    if user.locked_until and _as_utc(user.locked_until) > now:
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail="บัญชีถูกระงับชั่วคราวเนื่องจากใส่รหัสผ่านผิดเกินกำหนด",
        )

    if not user.is_active:
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="บัญชีนี้ถูกปิดการใช้งาน กรุณาติดต่อผู้ดูแลระบบ",
        )

    if user.username.lower() not in {"admin", "superadmin"}:
        ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == user.username.lower()).first()
        if ident and getattr(ident, "hr_status", "ACTIVE") == "RESIGNED":
            user.is_active = False
            revoke_user_passkeys(db, user.username)
            db.add(
                IamAuditLog(
                    actor_username=f"user:{user.username}",
                    action_type="HR_RESIGNED_LOGIN_BLOCKED",
                    target_username=user.username,
                    affected_app_code="CIAM",
                    execution_mode="WEBAUTHN_PASSKEY",
                    ip_address=client_ip,
                    status="FAILED",
                    reason=f"Blocked Face ID/Passkey login for HR-resigned employee (resignation_date={ident.resignation_date})",
                )
            )
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="บัญชีนี้ถูกระงับสิทธิ์อัตโนมัติตามสถานะลาออกในระบบ HR กรุณาติดต่อฝ่ายเทคโนโลยีสารสนเทศหรือฝ่ายบุคคล",
            )
        if ident and not ident.is_active_in_ad:
            is_approved_non_ad = (
                (ident.exception_type or "").upper() == "LOCAL_ACCOUNT"
                or (
                    ident.is_approved_exception
                    and (ident.exception_type or "").upper() in APPROVED_NON_AD_EXCEPTIONS
                )
            )
            if not is_approved_non_ad:
                revoke_user_passkeys(db, user.username)
                db.add(
                    IamAuditLog(
                        actor_username=f"user:{user.username}",
                        action_type="PASSKEY_LOGIN_BLOCKED_INACTIVE_AD",
                        target_username=user.username,
                        affected_app_code="CIAM",
                        execution_mode="WEBAUTHN_PASSKEY",
                        ip_address=client_ip,
                        status="FAILED",
                        reason="Blocked Face ID/Passkey login because AD account is disabled; revoked user passkeys",
                    )
                )
                db.commit()
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="บัญชีนี้ถูกปิดการใช้งานใน Active Directory แล้ว และ Passkey ถูกยกเลิกอัตโนมัติ",
                )

    passkey.last_used_at = now
    passkey.backup_state = bool(flags & 0x10)
    user.last_login_at = now
    user.last_activity_at = now
    user.failed_login_attempts = 0
    user.locked_until = None

    db.add(
        IamAuditLog(
            actor_username=f"user:{user.username}",
            action_type="PASSKEY_LOGIN_SUCCESS",
            target_username=user.username,
            affected_app_code="CIAM",
            execution_mode="WEBAUTHN_PASSKEY",
            ip_address=client_ip,
            status="SUCCESS",
            reason=f"เข้าสู่ระบบด้วย Face ID / Passkey สำเร็จ ({passkey.device_label})",
            details=json.dumps(
                {
                    "passkey_id": passkey.id,
                    "device_label": passkey.device_label,
                    "algorithm": passkey.algorithm,
                    "user_agent": (user_agent or "")[:200],
                },
                ensure_ascii=False,
            ),
        )
    )
    db.commit()
    db.refresh(user)
    db.refresh(passkey)
    return user, passkey
