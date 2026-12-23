from datetime import datetime, timezone
from typing import Generator, Optional, Tuple
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.security import CIAM_SESSION_IDLE_TIMEOUT_MINUTES, decode_access_token
from app.models.user import AdminUser

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


def _to_utc_aware(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def extract_token_issued_ms(payload: dict) -> Optional[int]:
    """Extract token issuance timestamp in milliseconds from auth_ts_ms or iat."""
    auth_ts_ms = payload.get("auth_ts_ms")
    if isinstance(auth_ts_ms, (int, float)) and auth_ts_ms > 0:
        return int(auth_ts_ms)
    iat = payload.get("iat")
    if isinstance(iat, (int, float)) and iat > 0:
        return int(iat * 1000)
    return None


def validate_session_freshness(
    user: AdminUser,
    payload: dict,
    now: Optional[datetime] = None,
) -> Tuple[bool, Optional[str]]:
    """
    Enforce server-side token revocation and 30-minute sliding inactivity timeout.
    Returns (True, None) when valid, or (False, "revoked" | "idle_timeout").
    """
    if now is None:
        now = datetime.now(timezone.utc)

    token_issued_ms = extract_token_issued_ms(payload)

    revoked_dt = _to_utc_aware(getattr(user, "session_revoked_before", None))
    if revoked_dt is not None:
        revoked_ms = int(revoked_dt.timestamp() * 1000)
        if token_issued_ms is None or token_issued_ms < revoked_ms:
            return False, "revoked"

    token_issued_dt = (
        datetime.fromtimestamp(token_issued_ms / 1000.0, tz=timezone.utc)
        if token_issued_ms is not None
        else None
    )
    last_activity_dt = _to_utc_aware(getattr(user, "last_activity_at", None))

    if last_activity_dt is not None and token_issued_dt is not None:
        effective_last_active = max(last_activity_dt, token_issued_dt)
    else:
        effective_last_active = last_activity_dt or token_issued_dt

    if effective_last_active is not None:
        idle_seconds = (now - effective_last_active).total_seconds()
        if idle_seconds > CIAM_SESSION_IDLE_TIMEOUT_MINUTES * 60:
            return False, "idle_timeout"

    return True, None


def _resolve_authenticated_user(
    token: Optional[str],
    db: Session,
) -> Tuple[Optional[AdminUser], Optional[str]]:
    """Validate Bearer token, HR status, revocation, and server-side idle timeout."""
    if not token:
        return None, None

    payload = decode_access_token(token)
    if not payload:
        return None, "token_expired"

    username: str = payload.get("sub")
    if not username:
        return None, "token_expired"

    user = db.query(AdminUser).filter(func.lower(AdminUser.username) == username.lower()).first()
    if not user or not user.is_active:
        return None, "revoked"

    if username.lower() not in {"admin", "superadmin"}:
        from app.models.identity import MasterIdentity
        ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == username.lower()).first()
        if ident and getattr(ident, "hr_status", "ACTIVE") == "RESIGNED":
            return None, "revoked"

    now = datetime.now(timezone.utc)
    is_fresh, reason = validate_session_freshness(user, payload, now=now)
    if not is_fresh:
        return None, reason

    # Throttled sliding activity update (at most once per 60s) without interfering with active transactions
    last_activity_dt = _to_utc_aware(getattr(user, "last_activity_at", None))
    if last_activity_dt is None or (now - last_activity_dt).total_seconds() >= 60:
        user.last_activity_at = now
        try:
            other_dirty = bool(db.new or db.deleted or (set(db.dirty) - {user}))
            if other_dirty:
                db.flush()
            else:
                db.commit()
        except Exception:
            db.rollback()

    return user, None


def get_current_user_optional(
    token: Optional[str] = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
) -> Optional[AdminUser]:
    """Validate Bearer token and return current AdminUser (or None if unauthenticated/expired)."""
    user, _ = _resolve_authenticated_user(token=token, db=db)
    return user


def get_current_user(
    token: Optional[str] = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
) -> AdminUser:
    """Validate Bearer token and return current authenticated user (Admin or Portal User)."""
    user, reason = _resolve_authenticated_user(token=token, db=db)
    if user:
        return user

    headers = {"WWW-Authenticate": "Bearer"}
    if reason:
        headers["X-Session-Expired"] = reason
    detail = (
        "เซสชันหมดเวลาเนื่องจากไม่มีการใช้งานเกิน 30 นาที กรุณาเข้าสู่ระบบใหม่อีกครั้ง"
        if reason == "idle_timeout"
        else "กรุณาเข้าสู่ระบบก่อนดำเนินการ (Authentication required)"
    )
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers=headers,
    )


def get_current_admin(
    current_user: AdminUser = Depends(get_current_user)
) -> AdminUser:
    """Validate that the current user has Administrator/Console privileges (rejects PORTAL_USER)."""
    if (current_user.role or "").upper() == "PORTAL_USER":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="การเข้าถึงถูกปฏิเสธ: ส่วนนี้สำหรับผู้ดูแลระบบเท่านั้น (Administrator privileges required)"
        )
    return current_user


def require_roles(*allowed_roles: str):
    """Build a FastAPI dependency enforcing explicit role allowlist (BFLA prevention)."""
    allowed = {r.upper() for r in allowed_roles}

    def _dependency(current_user: AdminUser = Depends(get_current_user)) -> AdminUser:
        role = (current_user.role or "").upper()
        if role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"การเข้าถึงถูกปฏิเสธ: สิทธิ์ '{role or 'UNKNOWN'}' ไม่ได้รับอนุญาตให้ดำเนินการนี้",
            )
        return current_user

    return _dependency


ADMIN_ONLY_ROLES = {"SUPER_ADMIN", "ADMIN"}

require_super_admin = require_roles("SUPER_ADMIN")
require_system_admin = require_roles("SUPER_ADMIN", "ADMIN")
require_admin_write = require_roles("SUPER_ADMIN", "ADMIN")
require_ops_write = require_roles("SUPER_ADMIN", "ADMIN", "IT_HELPDESK")
