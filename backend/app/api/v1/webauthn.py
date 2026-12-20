from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.api.v1.auth import _enrich_user_out
from app.core.bot_defense import auth_rate_limiter, extract_client_ip
from app.core.database import get_db
from app.core.security import create_access_token
from app.models.audit import IamAuditLog
from app.models.user import AdminUser
from app.models.webauthn import UserPasskey
from app.schemas.auth import AdminUserOut, TokenResponse
from app.services.webauthn_service import (
    create_authentication_options,
    create_registration_options,
    resolve_rp_id_and_origin,
    verify_and_store_registration,
    verify_authentication_assertion,
)

router = APIRouter(prefix="/auth/webauthn", tags=["WebAuthn / Passkeys"])


class PasskeyCredentialOut(BaseModel):
    id: int
    credential_id: str
    device_label: str
    backup_eligible: bool = False
    backup_state: bool = False
    created_at: Optional[str] = None
    last_used_at: Optional[str] = None


class PasskeyRenameRequest(BaseModel):
    device_label: str


class PasskeyLoginOptionsRequest(BaseModel):
    username: Optional[str] = None


def _serialize_passkey(p: UserPasskey) -> PasskeyCredentialOut:
    return PasskeyCredentialOut(
        id=p.id,
        credential_id=p.credential_id,
        device_label=p.device_label,
        backup_eligible=bool(p.backup_eligible),
        backup_state=bool(p.backup_state),
        created_at=p.created_at.isoformat() if p.created_at else None,
        last_used_at=p.last_used_at.isoformat() if p.last_used_at else None,
    )


@router.post("/register/options")
def register_options(
    request: Request,
    current_user: AdminUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Generate WebAuthn PublicKeyCredentialCreationOptions to enroll Face ID / Passkey."""
    rp_id, _ = resolve_rp_id_and_origin(
        request.headers.get("origin"),
        request.headers.get("host"),
    )
    return create_registration_options(db=db, user=current_user, rp_id=rp_id)


@router.post("/register/verify", response_model=PasskeyCredentialOut)
def register_verify(
    payload: Dict[str, Any],
    request: Request,
    current_user: AdminUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Verify attestationObject and bind the Passkey / Face ID device to the current user."""
    client_ip = extract_client_ip(request)
    user_agent = request.headers.get("user-agent", "")[:250]
    passkey = verify_and_store_registration(
        db=db,
        user=current_user,
        payload=payload,
        client_ip=client_ip,
        user_agent=user_agent,
    )
    return _serialize_passkey(passkey)


@router.get("/credentials", response_model=List[PasskeyCredentialOut])
def list_my_passkeys(
    current_user: AdminUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List active Passkey / Face ID devices owned by the authenticated user."""
    rows = (
        db.query(UserPasskey)
        .filter(UserPasskey.user_id == current_user.id, UserPasskey.is_active == True)
        .order_by(UserPasskey.created_at.desc())
        .all()
    )
    return [_serialize_passkey(r) for r in rows]


@router.patch("/credentials/{passkey_id}", response_model=PasskeyCredentialOut)
def rename_my_passkey(
    passkey_id: int,
    payload: PasskeyRenameRequest,
    current_user: AdminUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Rename a Passkey owned by the current user (strict BOLA check)."""
    passkey = (
        db.query(UserPasskey)
        .filter(
            UserPasskey.id == passkey_id,
            UserPasskey.user_id == current_user.id,
            UserPasskey.is_active == True,
        )
        .first()
    )
    if not passkey:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ไม่พบ Passkey ที่ระบุ")
    new_label = (payload.device_label or "").strip()[:150]
    if not new_label:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="กรุณาระบุชื่ออุปกรณ์")
    passkey.device_label = new_label
    db.commit()
    db.refresh(passkey)
    return _serialize_passkey(passkey)


@router.delete("/credentials/{passkey_id}")
def delete_my_passkey(
    passkey_id: int,
    request: Request,
    current_user: AdminUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Revoke a Passkey owned by the current user (strict BOLA check)."""
    passkey = (
        db.query(UserPasskey)
        .filter(
            UserPasskey.id == passkey_id,
            UserPasskey.user_id == current_user.id,
            UserPasskey.is_active == True,
        )
        .first()
    )
    if not passkey:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ไม่พบ Passkey ที่ระบุ")
    passkey.is_active = False
    db.add(
        IamAuditLog(
            actor_username=f"user:{current_user.username}",
            action_type="PASSKEY_REVOKED",
            target_username=current_user.username,
            affected_app_code="CIAM",
            execution_mode="WEBAUTHN_PASSKEY",
            ip_address=extract_client_ip(request),
            status="SUCCESS",
            reason=f"ยกเลิก Passkey / Face ID ({passkey.device_label})",
        )
    )
    db.commit()
    return {"status": "REVOKED", "id": passkey_id}


@router.post("/login/options")
def login_options(
    request: Request,
    payload: Optional[PasskeyLoginOptionsRequest] = None,
    db: Session = Depends(get_db),
):
    """Generate WebAuthn PublicKeyCredentialRequestOptions for Face ID / Passkey login."""
    client_ip = extract_client_ip(request)
    is_allowed, _, retry_after = auth_rate_limiter.is_allowed(f"webauthn-opt:{client_ip}", limit=20, window_seconds=60)
    if not is_allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"ส่งคำขอถี่เกินกำหนด กรุณารอ {retry_after} วินาทีแล้วลองใหม่อีกครั้ง",
            headers={"Retry-After": str(retry_after)},
        )
    rp_id, _ = resolve_rp_id_and_origin(
        request.headers.get("origin"),
        request.headers.get("host"),
    )
    username = payload.username if payload else None
    return create_authentication_options(db=db, rp_id=rp_id, username=username)


@router.post("/login/verify", response_model=TokenResponse)
def login_verify(
    payload: Dict[str, Any],
    request: Request,
    db: Session = Depends(get_db),
):
    """Verify WebAuthn assertion (Face ID / Passkey) and issue a Central IAM JWT session."""
    client_ip = extract_client_ip(request)
    is_allowed, _, retry_after = auth_rate_limiter.is_allowed(f"webauthn-login:{client_ip}", limit=15, window_seconds=60)
    if not is_allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"คุณพยายามเข้าสู่ระบบถี่เกินกำหนด กรุณารอ {retry_after} วินาทีแล้วลองใหม่อีกครั้ง",
            headers={"Retry-After": str(retry_after)},
        )
    user_agent = request.headers.get("user-agent", "")[:250]
    user, _ = verify_authentication_assertion(
        db=db,
        payload=payload,
        client_ip=client_ip,
        user_agent=user_agent,
    )
    user_out = _enrich_user_out(AdminUserOut.model_validate(user), user, db)
    token = create_access_token(subject=user.username)
    return TokenResponse(access_token=token, token_type="bearer", user=user_out)
