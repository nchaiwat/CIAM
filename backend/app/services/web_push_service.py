import base64
import json
import logging
import os
import struct
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.models.identity import MasterIdentity
from app.models.setting import SystemSetting
from app.models.user import AdminUser
from app.models.web_push import InAppNotification, WebPushSubscription

logger = logging.getLogger("ciam.web_push")

WEB_PUSH_SETTING_KEY = "web_push_config"

DEFAULT_WEB_PUSH_CONFIG: Dict[str, Any] = {
    "enabled": True,
    "vapid_subject": "mailto:it-security@windowasia.com",
    "notify_on_ad_alert": True,
    "notify_on_sap_alert": True,
    "notify_on_health_report": False,
    "notify_on_daily_digest": True,
    "last_sent_at": None,
    "total_sent": 0,
}


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(val: str) -> bytes:
    cleaned = (val or "").strip()
    padding = "=" * ((4 - len(cleaned) % 4) % 4)
    return base64.urlsafe_b64decode(cleaned + padding)


def generate_vapid_keypair() -> Tuple[str, str]:
    """Generate an ECDSA P-256 VAPID keypair returning (public_b64url, private_pem)."""
    private_key = ec.generate_private_key(ec.SECP256R1())
    public_bytes = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.X962,
        format=serialization.PublicFormat.UncompressedPoint,
    )
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")
    return _b64url_encode(public_bytes), private_pem


def build_vapid_headers(
    endpoint: str,
    vapid_private_pem: str,
    vapid_public_b64url: str,
    subject: str,
    ttl_seconds: int = 43200,
) -> Dict[str, str]:
    """Build RFC 8292 VAPID Authorization header (ES256 JWT + uncompressed public key)."""
    parsed = urlparse(endpoint)
    if not parsed.scheme or not parsed.netloc:
        raise ValueError(f"Invalid push endpoint URL: {endpoint}")
    aud = f"{parsed.scheme}://{parsed.netloc}"

    header_b64 = _b64url_encode(
        json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode("utf-8")
    )
    payload_b64 = _b64url_encode(
        json.dumps(
            {
                "aud": aud,
                "exp": int(time.time()) + ttl_seconds,
                "sub": subject,
            },
            separators=(",", ":"),
        ).encode("utf-8")
    )
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")

    private_key = serialization.load_pem_private_key(
        vapid_private_pem.encode("utf-8"),
        password=None,
    )
    der_sig = private_key.sign(signing_input, ec.ECDSA(hashes.SHA256()))
    r, s = decode_dss_signature(der_sig)
    raw_sig = r.to_bytes(32, "big") + s.to_bytes(32, "big")
    jwt_token = f"{header_b64}.{payload_b64}.{_b64url_encode(raw_sig)}"

    return {
        "Authorization": f"vapid t={jwt_token}, k={vapid_public_b64url}",
    }


def encrypt_web_push_payload(
    payload_bytes: bytes,
    p256dh_b64url: str,
    auth_b64url: str,
) -> bytes:
    """Encrypt push payload using RFC 8291 / RFC 8188 (aes128gcm content coding)."""
    ua_public = _b64url_decode(p256dh_b64url)
    auth_secret = _b64url_decode(auth_b64url)

    if len(ua_public) != 65 or ua_public[0] != 0x04:
        raise ValueError("Invalid subscriber p256dh public key (expected 65-byte uncompressed P-256 point)")
    if len(auth_secret) != 16:
        raise ValueError("Invalid subscriber auth secret (expected 16 bytes)")

    ua_pub_key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_public)

    as_private = ec.generate_private_key(ec.SECP256R1())
    as_public = as_private.public_key().public_bytes(
        encoding=serialization.Encoding.X962,
        format=serialization.PublicFormat.UncompressedPoint,
    )

    ecdh_secret = as_private.exchange(ec.ECDH(), ua_pub_key)
    salt = os.urandom(16)

    key_info = b"WebPush: info\x00" + ua_public + as_public
    ikm = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=auth_secret,
        info=key_info,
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

    ciphertext = AESGCM(cek).encrypt(nonce, payload_bytes + b"\x02", None)
    header = salt + struct.pack("!IB", 4096, len(as_public)) + as_public
    return header + ciphertext


def get_or_init_web_push_config(db: Session) -> Dict[str, Any]:
    """Load Web Push config from system_settings, auto-generating VAPID keys if missing."""
    setting = db.query(SystemSetting).filter_by(setting_key=WEB_PUSH_SETTING_KEY).first()
    if not setting:
        pub_key, priv_pem = generate_vapid_keypair()
        val = {
            **DEFAULT_WEB_PUSH_CONFIG,
            "vapid_public_key": pub_key,
            "vapid_private_key_pem": priv_pem,
        }
        setting = SystemSetting(
            setting_key=WEB_PUSH_SETTING_KEY,
            setting_value=val,
            description="PWA Web Push VAPID keys and hybrid alert configuration",
        )
        db.add(setting)
        db.commit()
        db.refresh(setting)
        return dict(val)

    val = {**DEFAULT_WEB_PUSH_CONFIG, **(setting.setting_value or {})}
    if not val.get("vapid_public_key") or not val.get("vapid_private_key_pem"):
        pub_key, priv_pem = generate_vapid_keypair()
        val["vapid_public_key"] = pub_key
        val["vapid_private_key_pem"] = priv_pem
        setting.setting_value = dict(val)
        flag_modified(setting, "setting_value")
        db.commit()
        db.refresh(setting)
    return val


def get_public_web_push_config(db: Session) -> Dict[str, Any]:
    """Return non-secret Web Push config + live subscription counters."""
    cfg = get_or_init_web_push_config(db)
    active_subs_count = (
        db.query(WebPushSubscription)
        .filter(WebPushSubscription.is_active == True)
        .count()
    )
    subscribed_users_count = (
        db.query(func.count(func.distinct(WebPushSubscription.user_id)))
        .filter(WebPushSubscription.is_active == True)
        .scalar()
        or 0
    )
    return {
        "enabled": bool(cfg.get("enabled", True)),
        "vapid_public_key": cfg.get("vapid_public_key", ""),
        "vapid_subject": cfg.get("vapid_subject", "mailto:it-security@windowasia.com"),
        "notify_on_ad_alert": bool(cfg.get("notify_on_ad_alert", True)),
        "notify_on_sap_alert": bool(cfg.get("notify_on_sap_alert", True)),
        "notify_on_health_report": bool(cfg.get("notify_on_health_report", False)),
        "notify_on_daily_digest": bool(cfg.get("notify_on_daily_digest", True)),
        "last_sent_at": cfg.get("last_sent_at"),
        "total_sent": int(cfg.get("total_sent", 0) or 0),
        "active_subscriptions_count": active_subs_count,
        "subscribed_users_count": int(subscribed_users_count),
    }


def save_web_push_config(db: Session, update_data: Dict[str, Any]) -> Dict[str, Any]:
    """Persist editable Web Push settings while preserving VAPID private key."""
    cfg = get_or_init_web_push_config(db)
    for key in (
        "enabled",
        "notify_on_ad_alert",
        "notify_on_sap_alert",
        "notify_on_health_report",
        "notify_on_daily_digest",
    ):
        if key in update_data and update_data[key] is not None:
            cfg[key] = bool(update_data[key])

    if "vapid_subject" in update_data and update_data["vapid_subject"]:
        subj = str(update_data["vapid_subject"]).strip()
        if subj.startswith("mailto:") or subj.startswith("https://"):
            cfg["vapid_subject"] = subj

    setting = db.query(SystemSetting).filter_by(setting_key=WEB_PUSH_SETTING_KEY).first()
    if setting:
        setting.setting_value = dict(cfg)
        flag_modified(setting, "setting_value")
        db.commit()
    return get_public_web_push_config(db)


async def _post_web_push_http(
    endpoint: str,
    body: bytes,
    headers: Dict[str, str],
) -> Tuple[int, str]:
    """Isolated outbound HTTP transport for Web Push delivery (mocked in tests)."""
    async with httpx.AsyncClient(timeout=10.0, follow_redirects=False) as client:
        resp = await client.post(endpoint, content=body, headers=headers)
        return resp.status_code, (resp.text or "")[:300]


async def send_web_push_to_subscription(
    db: Session,
    sub: WebPushSubscription,
    payload_dict: Dict[str, Any],
    config: Dict[str, Any],
    urgency: str = "high",
) -> Tuple[bool, str]:
    """Encrypt and deliver a single Web Push message to one subscription."""
    provider_host = urlparse(sub.endpoint or "").hostname or "push-provider"
    device_label = (sub.device_label or f"Device #{sub.id}").strip()
    try:
        payload_bytes = json.dumps(payload_dict, ensure_ascii=False).encode("utf-8")
        encrypted_body = encrypt_web_push_payload(payload_bytes, sub.p256dh, sub.auth)
        vapid_headers = build_vapid_headers(
            endpoint=sub.endpoint,
            vapid_private_pem=config["vapid_private_key_pem"],
            vapid_public_b64url=config["vapid_public_key"],
            subject=config.get("vapid_subject") or "mailto:it-security@windowasia.com",
        )
        headers = {
            **vapid_headers,
            "Content-Encoding": "aes128gcm",
            "Content-Type": "application/octet-stream",
            "TTL": "43200",
            "Urgency": urgency,
        }
        status_code, resp_text = await _post_web_push_http(sub.endpoint, encrypted_body, headers)

        if status_code in (200, 201, 202):
            sub.last_used_at = datetime.now(timezone.utc)
            sub.failure_count = 0
            return True, f"HTTP {status_code}"

        if status_code in (404, 410):
            sub.is_active = False
            sub.failure_count = (sub.failure_count or 0) + 1
            logger.info("Deactivated expired Web Push subscription id=%s (HTTP %s)", sub.id, status_code)
            return False, f"{device_label} ({provider_host}): Subscription expired (HTTP {status_code})"

        sub.failure_count = (sub.failure_count or 0) + 1
        if sub.failure_count >= 5:
            sub.is_active = False
        return False, f"{device_label} ({provider_host}): HTTP {status_code}: {resp_text}"
    except Exception as exc:
        sub.failure_count = (sub.failure_count or 0) + 1
        if sub.failure_count >= 5:
            sub.is_active = False
        logger.warning("Web Push delivery error for subscription id=%s: %s", sub.id, exc)
        return False, f"{device_label} ({provider_host}): {exc}"


def _is_admin_user_eligible_for_push(db: Session, user: AdminUser) -> bool:
    """Verify AdminUser is active and linked MasterIdentity (if any) is not disabled."""
    if not user or not user.is_active:
        return False
    uname_clean = (user.username or "").strip().lower()
    if uname_clean and uname_clean not in {"admin", "superadmin"}:
        from app.services.daily_digest_service import is_identity_effectively_active

        linked_ident = (
            db.query(MasterIdentity)
            .filter(func.lower(MasterIdentity.username) == uname_clean)
            .first()
        )
        if linked_ident:
            ident_active, _ = is_identity_effectively_active(db, linked_ident)
            if not ident_active:
                return False
    return True


def revoke_user_push_subscriptions(db: Session, username: str) -> int:
    """Deactivate all Web Push subscriptions belonging to an offboarded or disabled user."""
    uname_clean = (username or "").strip().lower()
    if not uname_clean:
        return 0
    subs = (
        db.query(WebPushSubscription)
        .filter(
            func.lower(WebPushSubscription.username) == uname_clean,
            WebPushSubscription.is_active == True,
        )
        .all()
    )
    count = 0
    for s in subs:
        s.is_active = False
        count += 1
    if count > 0:
        db.commit()
    return count


def _record_push_stats(db: Session, sent_count: int) -> None:
    if sent_count <= 0:
        return
    setting = db.query(SystemSetting).filter_by(setting_key=WEB_PUSH_SETTING_KEY).first()
    if setting and isinstance(setting.setting_value, dict):
        val = dict(setting.setting_value)
        val["last_sent_at"] = datetime.now(timezone.utc).isoformat()
        val["total_sent"] = int(val.get("total_sent", 0) or 0) + sent_count
        setting.setting_value = val
        flag_modified(setting, "setting_value")


def _build_push_payload(
    title: str,
    body: str,
    url: str,
    category: str,
    severity: str,
    unread_count: Optional[int] = None,
) -> Dict[str, Any]:
    ts_ms = int(time.time() * 1000)
    payload: Dict[str, Any] = {
        "title": title,
        "body": body,
        "url": url or "/",
        "category": category,
        "severity": severity,
        "icon": "/icons/icon-192x192.png",
        "badge": "/icons/icon-192x192.png",
        "tag": f"ciam-{(category or 'notification').lower()}-{ts_ms}",
        "timestamp": ts_ms,
    }
    if unread_count is not None:
        payload["unread_count"] = int(unread_count)
    return payload


async def dispatch_admin_web_push(
    db: Session,
    title: str,
    body: str,
    url: str = "/",
    category: str = "SECURITY",
    severity: str = "info",
    urgency: str = "high",
    persist_inbox: bool = True,
    event_flag: Optional[str] = None,
) -> Dict[str, Any]:
    """Send Web Push & persist Inbox item for all eligible active administrator roles."""
    from app.services.daily_digest_service import ADMIN_NOTIFICATION_ROLES

    cfg = get_or_init_web_push_config(db)
    if not cfg.get("enabled", True):
        return {"sent_count": 0, "total_devices": 0, "skipped": True, "reason": "Web Push disabled"}
    if event_flag and not cfg.get(event_flag, True):
        return {"sent_count": 0, "total_devices": 0, "skipped": True, "reason": f"Event {event_flag} disabled"}

    admins = (
        db.query(AdminUser)
        .filter(
            AdminUser.is_active == True,
            AdminUser.role.in_(list(ADMIN_NOTIFICATION_ROLES)),
        )
        .all()
    )
    eligible_ids = [a.id for a in admins if _is_admin_user_eligible_for_push(db, a)]

    subs: List[WebPushSubscription] = []
    if eligible_ids:
        subs = (
            db.query(WebPushSubscription)
            .filter(
                WebPushSubscription.is_active == True,
                WebPushSubscription.user_id.in_(eligible_ids),
            )
            .all()
        )

    notif: Optional[InAppNotification] = None
    unread_count: Optional[int] = None
    if persist_inbox:
        notif = InAppNotification(
            user_id=None,
            target_role="ADMIN",
            category=category,
            severity=severity,
            title=title[:200],
            body=body[:1000],
            url=url[:300],
            is_read=False,
            push_sent_count=0,
        )
        db.add(notif)
        db.flush()
        unread_count = (
            db.query(InAppNotification)
            .filter(
                InAppNotification.target_role.in_(["ADMIN", "ALL"]),
                InAppNotification.is_read == False,
            )
            .count()
        )

    payload = _build_push_payload(
        title=title,
        body=body,
        url=url,
        category=category,
        severity=severity,
        unread_count=unread_count,
    )
    sent_count = 0
    errors: List[str] = []
    for sub in subs:
        ok, msg = await send_web_push_to_subscription(db, sub, payload, cfg, urgency=urgency)
        if ok:
            sent_count += 1
        else:
            errors.append(msg)

    if notif is not None:
        notif.push_sent_count = sent_count

    _record_push_stats(db, sent_count)
    db.commit()
    return {
        "sent_count": sent_count,
        "total_devices": len(subs),
        "skipped": False,
        "errors": errors,
    }


async def dispatch_user_web_push(
    db: Session,
    user: AdminUser,
    title: str,
    body: str,
    url: str = "/portal",
    category: str = "PERSONAL",
    severity: str = "info",
    urgency: str = "high",
    persist_inbox: bool = True,
) -> Dict[str, Any]:
    """Send Web Push & persist Inbox item to a specific active user's devices."""
    from app.services.daily_digest_service import ADMIN_NOTIFICATION_ROLES

    if not _is_admin_user_eligible_for_push(db, user):
        return {"sent_count": 0, "total_devices": 0, "skipped": True, "reason": "User account disabled"}

    cfg = get_or_init_web_push_config(db)
    if not cfg.get("enabled", True):
        return {"sent_count": 0, "total_devices": 0, "skipped": True, "reason": "Web Push disabled"}

    subs = (
        db.query(WebPushSubscription)
        .filter(
            WebPushSubscription.user_id == user.id,
            WebPushSubscription.is_active == True,
        )
        .all()
    )

    notif: Optional[InAppNotification] = None
    unread_count: Optional[int] = None
    if persist_inbox:
        notif = InAppNotification(
            user_id=user.id,
            target_role="USER",
            category=category,
            severity=severity,
            title=title[:200],
            body=body[:1000],
            url=url[:300],
            is_read=False,
            push_sent_count=0,
        )
        db.add(notif)
        db.flush()
        is_admin_user = (user.role or "").upper() in ADMIN_NOTIFICATION_ROLES
        scope_filter = (
            or_(InAppNotification.user_id == user.id, InAppNotification.target_role.in_(["ADMIN", "ALL"]))
            if is_admin_user
            else or_(InAppNotification.user_id == user.id, InAppNotification.target_role == "ALL")
        )
        unread_count = (
            db.query(InAppNotification)
            .filter(scope_filter, InAppNotification.is_read == False)
            .count()
        )

    payload = _build_push_payload(
        title=title,
        body=body,
        url=url,
        category=category,
        severity=severity,
        unread_count=unread_count,
    )
    sent_count = 0
    errors: List[str] = []
    for sub in subs:
        ok, msg = await send_web_push_to_subscription(db, sub, payload, cfg, urgency=urgency)
        if ok:
            sent_count += 1
        else:
            errors.append(msg)

    if notif is not None:
        notif.push_sent_count = sent_count

    _record_push_stats(db, sent_count)
    db.commit()
    return {
        "sent_count": sent_count,
        "total_devices": len(subs),
        "skipped": False,
        "errors": errors,
    }


async def dispatch_broadcast_web_push(
    db: Session,
    title: str,
    body: str,
    url: str = "/",
    target: str = "admins",
    category: str = "BROADCAST",
    severity: str = "info",
    actor_username: str = "admin",
) -> Dict[str, Any]:
    """Broadcast Web Push & Inbox entry to either 'admins' or 'all' active users."""
    target_norm = (target or "admins").strip().lower()
    if target_norm != "all":
        res = await dispatch_admin_web_push(
            db=db,
            title=title,
            body=body,
            url=url,
            category=category,
            severity=severity,
            urgency="high",
            persist_inbox=True,
        )
        return {**res, "target": "admins"}

    cfg = get_or_init_web_push_config(db)
    if not cfg.get("enabled", True):
        return {"sent_count": 0, "total_devices": 0, "skipped": True, "reason": "Web Push disabled", "target": "all"}

    users = db.query(AdminUser).filter(AdminUser.is_active == True).all()
    eligible_ids = [u.id for u in users if _is_admin_user_eligible_for_push(db, u)]

    subs: List[WebPushSubscription] = []
    if eligible_ids:
        subs = (
            db.query(WebPushSubscription)
            .filter(
                WebPushSubscription.is_active == True,
                WebPushSubscription.user_id.in_(eligible_ids),
            )
            .all()
        )

    notif = InAppNotification(
        user_id=None,
        target_role="ALL",
        category=category,
        severity=severity,
        title=title[:200],
        body=body[:1000],
        url=url[:300],
        is_read=False,
        push_sent_count=0,
    )
    db.add(notif)
    db.flush()
    unread_count = (
        db.query(InAppNotification)
        .filter(
            InAppNotification.target_role == "ALL",
            InAppNotification.is_read == False,
        )
        .count()
    )

    payload = _build_push_payload(
        title=title,
        body=body,
        url=url,
        category=category,
        severity=severity,
        unread_count=unread_count,
    )
    sent_count = 0
    errors: List[str] = []
    for sub in subs:
        ok, msg = await send_web_push_to_subscription(db, sub, payload, cfg, urgency="high")
        if ok:
            sent_count += 1
        else:
            errors.append(msg)

    notif.push_sent_count = sent_count
    _record_push_stats(db, sent_count)
    db.commit()
    return {
        "sent_count": sent_count,
        "total_devices": len(subs),
        "skipped": False,
        "errors": errors,
        "target": "all",
        "actor": actor_username,
    }
