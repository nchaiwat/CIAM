import logging
import secrets
from datetime import datetime, timezone
from typing import Any, Dict, Optional, List
from urllib.parse import urlencode, urlparse, parse_qs, parse_qsl, urlunparse

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import RedirectResponse, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.schemas.oauth import (
    AuthorizeParams,
    PortalLoginRequest,
    SeamlessAuthorizeRequest,
    OIDCTokenResponse,
    OIDCUserInfo,
    TokenRequest,
    PortalAppItem,
    PortalLaunchRequest,
    PortalLaunchResponse,
    PortalExchangeRequest,
    PortalExchangeResponse
)
from app.models.application import ConnectedApplication
from app.models.oauth import OAuthAuthorizationCode
from app.models.identity import MasterIdentity
from app.models.mapping import AppAccountMapping
from app.models.user import AdminUser
from app.api.deps import get_current_user, extract_token_issued_ms
from app.core.bot_defense import extract_client_ip, oauth_rate_limiter
from sqlalchemy import func
from app.core.security import get_public_base_url, create_access_token, decode_access_token
from app.services.oidc_service import (
    validate_client_and_redirect_uri,
    verify_employee_credentials,
    create_authorization_code,
    exchange_authorization_code,
    get_user_info_from_token
)
from app.services.network_service import get_client_ip, is_client_authorized_for_app_network

logger = logging.getLogger("ciam.oauth")


router = APIRouter(prefix="/oauth", tags=["OAuth 2.0 / OpenID Connect"])


@router.get("/authorize")
def authorize_get(
    request: Request,
    response_type: str = Query("code", description="Must be 'code'"),
    client_id: str = Query(..., description="Registered OAuth client ID"),
    redirect_uri: str = Query(..., description="Callback URL for target spoke app"),
    scope: str = Query("openid profile email", description="Requested OAuth scopes"),
    state: Optional[str] = Query(None, description="Client state token"),
    code_challenge: Optional[str] = Query(None, description="PKCE code challenge (SHA256)"),
    code_challenge_method: Optional[str] = Query("S256", description="'S256' or 'plain'"),
    nonce: Optional[str] = Query(None, description="Client OIDC nonce"),
    prompt: Optional[str] = Query(None, description="OIDC prompt (e.g. 'login')"),
    max_age: Optional[int] = Query(None, description="OIDC max_age in seconds"),
    reason: Optional[str] = Query(None, description="Optional re-authentication reason (e.g. 'idle_timeout')"),
    db: Session = Depends(get_db)
):
    """
    Standard OAuth 2.0 Authorization Endpoint (Browser entry point).
    Validates client and parameters. If called from browser, redirects to Central IAM Portal Login.
    """
    if response_type != "code":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported response_type. Only 'code' is supported."
        )

    app = validate_client_and_redirect_uri(db=db, client_id=client_id, redirect_uri=redirect_uri)

    # Check if request comes from an interactive browser navigation
    accept = request.headers.get("accept", "")
    sec_fetch_dest = request.headers.get("sec-fetch-dest", "")
    sec_fetch_mode = request.headers.get("sec-fetch-mode", "")
    is_browser_nav = (
        "text/html" in accept
        or sec_fetch_dest in ["document", "frame", "iframe"]
        or sec_fetch_mode == "navigate"
    )

    if is_browser_nav and request.query_params.get("format") != "json":
        qs = str(request.query_params)
        return RedirectResponse(url=f"/oauth/authorize?{qs}", status_code=status.HTTP_302_FOUND)

    # Return authorization session metadata for the Portal UI or client validation
    return {
        "client_id": client_id,
        "app_name": app.app_name,
        "redirect_uri": redirect_uri,
        "scope": scope,
        "state": state,
        "nonce": nonce,
        "code_challenge": code_challenge,
        "code_challenge_method": code_challenge_method,
        "prompt": prompt,
        "max_age": max_age,
        "reason": reason,
        "status": "READY_FOR_AUTHENTICATION"
    }


@router.post("/authorize")
def authorize_post(
    request: Request,
    payload: PortalLoginRequest,
    db: Session = Depends(get_db)
):
    """
    Interactive Login & Authorization Handler (called by Employee Portal Login).
    Authenticates employee, verifies client & redirect URI, and returns the one-time code.
    """
    client_ip = extract_client_ip(request)
    is_allowed, _, retry_after = oauth_rate_limiter.is_allowed(client_ip)
    if not is_allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"ตรวจพบคำขอเข้าสู่ระบบ SSO ถี่เกินไป กรุณารอ {retry_after} วินาทีแล้วลองใหม่อีกครั้ง",
            headers={"Retry-After": str(retry_after)},
        )

    # 1. Validate application client and redirect URI
    app = validate_client_and_redirect_uri(
        db=db, client_id=payload.client_id, redirect_uri=payload.redirect_uri
    )

    # 2. Authenticate employee credentials
    user = verify_employee_credentials(
        db=db, username=payload.username, password=payload.password
    )

    # 3. Generate single-use authorization code (60s TTL)
    code = create_authorization_code(
        db=db,
        client_id=payload.client_id,
        username=user["username"],
        redirect_uri=payload.redirect_uri,
        scope=payload.scope or "openid profile email",
        code_challenge=payload.code_challenge,
        code_challenge_method=payload.code_challenge_method or "S256",
        nonce=payload.nonce
    )

    # 4. Construct redirect URI with query parameters
    parsed_url = urlparse(payload.redirect_uri)
    query_dict = parse_qs(parsed_url.query)
    query_dict["code"] = [code]
    if payload.state:
        query_dict["state"] = [payload.state]

    # Flatten query dict for urlencode
    flattened_query = {k: v[0] if isinstance(v, list) else v for k, v in query_dict.items()}
    new_query = urlencode(flattened_query)
    redirect_to = urlunparse((
        parsed_url.scheme,
        parsed_url.netloc,
        parsed_url.path,
        parsed_url.params,
        new_query,
        parsed_url.fragment
    ))

    logger.info("Issued authorization code for user '%s' to client '%s'", user["username"], app.app_code)

    matching_admin = db.query(AdminUser).filter(
        func.lower(AdminUser.username) == user["username"].lower()
    ).first()
    if matching_admin:
        matching_admin.last_activity_at = datetime.now(timezone.utc)
        db.commit()

    session_token = create_access_token(subject=user["username"])

    return {
        "status": "SUCCESS",
        "code": code,
        "state": payload.state,
        "redirect_to": redirect_to,
        "access_token": session_token,
        "token_type": "bearer",
        "user": {
            "username": user["username"],
            "full_name": user["full_name"],
            "department": user["department"]
        }
    }


class OAuthPasskeyAuthorizeRequest(BaseModel):
    client_id: str
    redirect_uri: str
    scope: Optional[str] = "openid profile email"
    state: Optional[str] = None
    nonce: Optional[str] = None
    code_challenge: Optional[str] = None
    code_challenge_method: Optional[str] = "S256"
    assertion: Dict[str, Any]


@router.post("/authorize/passkey")
def authorize_passkey(
    request: Request,
    payload: OAuthPasskeyAuthorizeRequest,
    db: Session = Depends(get_db),
):
    """
    OIDC Interactive Authorization via Face ID / Passkey (WebAuthn).
    Verifies assertion + Zero-Trust AD/HR guardrails + app entitlement, then issues auth code and session JWT.
    """
    from app.services.webauthn_service import verify_authentication_assertion

    client_ip = extract_client_ip(request)
    is_allowed, _, retry_after = oauth_rate_limiter.is_allowed(client_ip)
    if not is_allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"ตรวจพบคำขอเข้าสู่ระบบ SSO ถี่เกินไป กรุณารอ {retry_after} วินาทีแล้วลองใหม่อีกครั้ง",
            headers={"Retry-After": str(retry_after)},
        )

    app = validate_client_and_redirect_uri(
        db=db, client_id=payload.client_id, redirect_uri=payload.redirect_uri
    )

    user_agent = request.headers.get("user-agent", "")[:250]
    current_user, _ = verify_authentication_assertion(
        db=db,
        payload=payload.assertion,
        client_ip=client_ip,
        user_agent=user_agent,
    )

    launch_username = current_user.username
    department = "IT Security & Administration" if current_user.role in ["SUPER_ADMIN", "ADMIN"] else "Employee"
    ident = db.query(MasterIdentity).filter(MasterIdentity.username.ilike(current_user.username)).first()
    if ident and ident.department:
        department = ident.department

    if current_user.role not in ["SUPER_ADMIN", "ADMIN"] and ident:
        mapping = db.query(AppAccountMapping).filter(
            AppAccountMapping.identity_id == ident.id,
            AppAccountMapping.application_id == app.id,
            AppAccountMapping.is_active_in_app == True,
        ).first()
        if not mapping:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"ท่านไม่ได้รับสิทธิ์เข้าใช้งานระบบ '{app.app_name}' กรุณาติดต่อฝ่ายเทคโนโลยีสารสนเทศ",
            )
        launch_username = mapping.app_username or current_user.username

    code = create_authorization_code(
        db=db,
        client_id=payload.client_id,
        username=launch_username,
        redirect_uri=payload.redirect_uri,
        scope=payload.scope or "openid profile email",
        code_challenge=payload.code_challenge,
        code_challenge_method=payload.code_challenge_method or "S256",
        nonce=payload.nonce,
    )

    parsed_url = urlparse(payload.redirect_uri)
    query_dict = parse_qs(parsed_url.query)
    query_dict["code"] = [code]
    if payload.state:
        query_dict["state"] = [payload.state]
    flattened_query = {k: v[0] if isinstance(v, list) else v for k, v in query_dict.items()}
    redirect_to = urlunparse((
        parsed_url.scheme,
        parsed_url.netloc,
        parsed_url.path,
        parsed_url.params,
        urlencode(flattened_query),
        parsed_url.fragment,
    ))

    session_token = create_access_token(subject=current_user.username)
    return {
        "status": "SUCCESS",
        "code": code,
        "state": payload.state,
        "redirect_to": redirect_to,
        "access_token": session_token,
        "token_type": "bearer",
        "user": {
            "username": current_user.username,
            "full_name": current_user.full_name,
            "department": department,
            "role": current_user.role,
        },
    }


@router.post("/authorize/seamless")
def authorize_seamless(
    request: Request,
    payload: SeamlessAuthorizeRequest,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user)
):
    """
    Seamless Single Sign-On (True SSO) for already authenticated employees.
    Validates client and grants authorization code without requiring credentials again,
    unless OIDC prompt=login / max_age / idle_timeout requires fresh re-authentication.
    """
    prompt_norm = (payload.prompt or "").strip().lower()
    reason_norm = (payload.reason or "").strip().lower()
    if prompt_norm == "login" or reason_norm == "idle_timeout" or (payload.max_age is not None and payload.max_age <= 0):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="จำเป็นต้องยืนยันตัวตนใหม่ (กรุณากรอกชื่อผู้ใช้และรหัสผ่านอีกครั้ง)",
            headers={"WWW-Authenticate": "Bearer", "X-Session-Expired": "reauth_required"},
        )

    if payload.max_age is not None and payload.max_age > 0:
        auth_header = request.headers.get("authorization", "")
        raw_token = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else None
        token_payload = decode_access_token(raw_token) if raw_token else None
        issued_ms = extract_token_issued_ms(token_payload) if token_payload else None
        if issued_ms is None or ((datetime.now(timezone.utc).timestamp() * 1000 - issued_ms) / 1000.0) > payload.max_age:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="อายุการยืนยันตัวตนเกิน max_age ที่ระบบกำหนด กรุณาเข้าสู่ระบบใหม่อีกครั้ง",
                headers={"WWW-Authenticate": "Bearer", "X-Session-Expired": "max_age_exceeded"},
            )

    app = validate_client_and_redirect_uri(
        db=db, client_id=payload.client_id, redirect_uri=payload.redirect_uri
    )

    launch_username = current_user.username
    if current_user.role not in ["SUPER_ADMIN", "ADMIN"]:
        ident = db.query(MasterIdentity).filter(
            MasterIdentity.username.ilike(current_user.username)
        ).first()
        if ident and getattr(ident, "hr_status", "ACTIVE") == "RESIGNED":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"บัญชี '{current_user.username}' ถูกระงับสิทธิ์อัตโนมัติตามสถานะลาออกในระบบ HR"
            )
        is_approved_non_ad = bool(
            ident
            and (
                (ident.exception_type or "").upper() == "LOCAL_ACCOUNT"
                or (
                    ident.is_approved_exception
                    and (ident.exception_type or "").upper()
                    in {"LOCAL_ACCOUNT", "SERVICE_ACCOUNT", "EXTERNAL_VENDOR", "SYSTEM_ACCOUNT"}
                )
            )
        )
        if ident and not ident.is_active_in_ad and not is_approved_non_ad:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"บัญชี '{current_user.username}' ถูกระงับการใช้งานใน Active Directory"
            )
        if ident:
            mapping = db.query(AppAccountMapping).filter(
                AppAccountMapping.identity_id == ident.id,
                AppAccountMapping.application_id == app.id,
                AppAccountMapping.is_active_in_app == True
            ).first()
            if not mapping:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"ท่านไม่ได้รับสิทธิ์เข้าใช้งานระบบ '{app.app_name}' กรุณาติดต่อฝ่ายเทคโนโลยีสารสนเทศ"
                )
            launch_username = mapping.app_username or current_user.username

    code = create_authorization_code(
        db=db,
        client_id=payload.client_id,
        username=launch_username,
        redirect_uri=payload.redirect_uri,
        scope=payload.scope or "openid profile email",
        code_challenge=payload.code_challenge,
        code_challenge_method=payload.code_challenge_method or "S256",
        nonce=payload.nonce
    )

    parsed_url = urlparse(payload.redirect_uri)
    query_dict = parse_qs(parsed_url.query)
    query_dict["code"] = [code]
    if payload.state:
        query_dict["state"] = [payload.state]

    flattened_query = {k: v[0] if isinstance(v, list) else v for k, v in query_dict.items()}
    new_query = urlencode(flattened_query)
    redirect_to = urlunparse((
        parsed_url.scheme,
        parsed_url.netloc,
        parsed_url.path,
        parsed_url.params,
        new_query,
        parsed_url.fragment
    ))

    logger.info("Issued seamless SSO authorization code for user '%s' to client '%s'", launch_username, app.app_code)

    return {
        "status": "SUCCESS",
        "code": code,
        "state": payload.state,
        "redirect_to": redirect_to,
        "user": {
            "username": current_user.username,
            "full_name": current_user.full_name,
            "department": getattr(current_user, "department", "General") or "General"
        }
    }


@router.post("/token", response_model=OIDCTokenResponse)
async def token_endpoint(
    request: Request,
    response: Response,
    db: Session = Depends(get_db)
):
    """
    Standard OAuth 2.0 / OIDC Token Endpoint.
    Accepts application/x-www-form-urlencoded or application/json.
    Exchanges authorization code + PKCE code_verifier for RS256 ID Token & Access Token.
    """
    client_ip = extract_client_ip(request)
    is_allowed, _, retry_after = oauth_rate_limiter.is_allowed(f"token:{client_ip}", limit=60)
    if not is_allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"คำขอแลกเปลี่ยน Token เกินอัตราที่กำหนด กรุณารอ {retry_after} วินาที",
            headers={"Retry-After": str(retry_after)},
        )

    content_type = request.headers.get("content-type", "")

    # Support both RFC 6749 form-encoded and modern JSON requests
    if "application/x-www-form-urlencoded" in content_type:
        form = await request.form()
        grant_type = form.get("grant_type")
        code = form.get("code")
        redirect_uri = form.get("redirect_uri")
        client_id = form.get("client_id")
        client_secret = form.get("client_secret")
        code_verifier = form.get("code_verifier")
    else:
        try:
            body = await request.json()
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Request body must be valid JSON or form-urlencoded"
            )
        grant_type = body.get("grant_type")
        code = body.get("code")
        redirect_uri = body.get("redirect_uri")
        client_id = body.get("client_id")
        client_secret = body.get("client_secret")
        code_verifier = body.get("code_verifier")

    if grant_type != "authorization_code":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported grant_type. Only 'authorization_code' is supported."
        )

    if not code or not redirect_uri:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing required parameters: 'code' and 'redirect_uri'"
        )

    base_url = get_public_base_url(request)

    tokens = exchange_authorization_code(
        db=db,
        code_str=str(code),
        redirect_uri=str(redirect_uri),
        client_id=str(client_id) if client_id else None,
        client_secret=str(client_secret) if client_secret else None,
        code_verifier=str(code_verifier) if code_verifier else None,
        issuer_url=base_url
    )

    response.headers["X-CIAM-Origin-IP"] = tokens.get(
        "ciam_origin_ip",
        getattr(settings, "AD_ORIGIN_IP", "157.173.219.153") or "157.173.219.153"
    )
    return OIDCTokenResponse(**tokens)


@router.get("/userinfo", response_model=OIDCUserInfo)
def userinfo_endpoint(
    request: Request,
    response: Response,
    db: Session = Depends(get_db)
):
    """
    Standard OIDC UserInfo endpoint.
    Accepts Bearer Access Token in Authorization header and returns user profile claims.
    """
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header. Expected 'Bearer <token>'"
        )

    token = auth_header.split(" ", 1)[1].strip()
    user_info = get_user_info_from_token(db=db, token=token)
    response.headers["X-CIAM-Origin-IP"] = user_info.get(
        "ciam_origin_ip",
        getattr(settings, "AD_ORIGIN_IP", "157.173.219.153") or "157.173.219.153"
    )
    return OIDCUserInfo(**user_info)


@router.get("/portal/apps", response_model=List[PortalAppItem])
def get_portal_apps(
    request: Request,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user)
):
    """
    Returns enterprise spoke applications available for SSO launch on the Employee Portal.
    Filters applications based on the authenticated user's authorization:
    - Admins see all active SSO-enabled applications.
    - Regular employees only see applications where they have an active account mapping.
    - Evaluates Network Policy (VPN / On-Prem restrictions): Hides apps or flags as VPN locked.
    """
    base_query = db.query(ConnectedApplication).filter(
        ConnectedApplication.is_active == True,
        ConnectedApplication.sso_enabled == True
    ).order_by(ConnectedApplication.id.asc())

    if current_user.role not in ["SUPER_ADMIN", "ADMIN"]:
        # Find employee's MasterIdentity
        ident = db.query(MasterIdentity).filter(
            func.lower(MasterIdentity.username) == current_user.username.lower()
        ).first()

        if ident:
            active_mappings = db.query(AppAccountMapping).filter(
                AppAccountMapping.identity_id == ident.id,
                AppAccountMapping.is_active_in_app == True
            ).all()
            authorized_app_ids = {m.application_id for m in active_mappings}

            # If user has an active SAP B1 mapping, grant access to WA-RDT2 Remote Desktop
            sap_app = db.query(ConnectedApplication).filter(ConnectedApplication.app_code == "sap_b1").first()
            if sap_app and sap_app.id in authorized_app_ids:
                rdt2_app = db.query(ConnectedApplication).filter(ConnectedApplication.app_code == "wa_rdt2").first()
                if rdt2_app:
                    authorized_app_ids.add(rdt2_app.id)

            apps = base_query.filter(ConnectedApplication.id.in_(authorized_app_ids)).all()
        else:
            apps = []
    else:
        apps = base_query.all()

    category_map = {
        "irm": "คลังสินค้าและผลิต (Warehouse & Production)",
        "qms": "การควบคุมคุณภาพ (Quality Control)",
        "qol": "การขายและใบเสนอราคา (Sales & Quotations)",
        "sap_b1": "การเงินและ ERP (Enterprise Resource Planning)",
        "wa_rdt2": "การเงินและ ERP (Enterprise Resource Planning)",
    }

    desc_map = {
        "irm": "ระบบรับและตรวจสอบวัตถุดิบขาเข้า (Incoming Raw Material Management)",
        "qms": "ระบบบริหารจัดการคุณภาพและมาตรฐานสินค้า (Quality Management System)",
        "qol": "ระบบเสนอราคาและติดตามสถานะใบสั่งซื้อ (QT-Online Platform)",
        "sap_b1": "ระบบบริหารทรัพยากรองค์กรหลัก (SAP Business One ERP)",
        "wa_rdt2": "เครื่องแม่ข่าย Remote Desktop สำหรับเข้าใช้งานระบบ SAP Business One (WA-RDT2)",
    }

    client_ip = get_client_ip(request)

    items = []
    for app in apps:
        category = category_map.get(app.app_code, "ระบบสารสนเทศองค์กร (Enterprise System)")
        desc = desc_map.get(app.app_code, f"ระบบงาน {app.app_name} ในเครือบริษัท วินโดว์ เอเชีย จำกัด (มหาชน)")

        # Network Policy & VPN Restriction evaluation
        is_net_authorized = is_client_authorized_for_app_network(client_ip, app, db)
        is_vpn_locked = False
        vpn_lock_message = None

        if not is_net_authorized:
            restriction_mode = (getattr(app, "vpn_restriction_mode", "HIDE") or "HIDE").upper()
            if restriction_mode == "HIDE":
                # Option 1: Completely hide app from Portal if not in allowed corporate network/VPN
                continue
            else:
                # Option 2: Show with lock banner and disabled launch button
                is_vpn_locked = True
                vpn_lock_message = f"กรุณาเชื่อมต่อ VPN หรือเข้าใช้งานจากเครือข่ายองค์กร (ตรวจพบ IP: {client_ip})"

        launch_url = app.portal_launch_url or app.base_url
        if not app.portal_launch_url and app.redirect_uris:
            first_uri = app.redirect_uris.split(",")[0].strip()
            if first_uri:
                launch_url = first_uri

        items.append(
            PortalAppItem(
                id=app.id,
                app_code=app.app_code,
                app_name=app.app_name,
                category=category,
                description=desc,
                connector_type=app.connector_type,
                base_url=app.base_url,
                client_id=app.client_id or f"{app.app_code}-spoke-client",
                sso_enabled=app.sso_enabled,
                spoke_sso_status=getattr(app, "spoke_sso_status", "UNKNOWN") or "UNKNOWN",
                health_status=app.health_status,
                latency_ms=app.latency_ms,
                launch_url=launch_url,
                portal_launch_url=app.portal_launch_url,
                portal_color=getattr(app, "portal_color", None),
                portal_icon=getattr(app, "portal_icon", None),
                portal_logo_url=getattr(app, "portal_logo_url", None),
                redirect_uris=app.redirect_uris,
                network_policy=getattr(app, "network_policy", "ANYWHERE") or "ANYWHERE",
                is_vpn_locked=is_vpn_locked,
                vpn_lock_message=vpn_lock_message,
                detected_client_ip=client_ip
            )
        )
    return items


@router.post("/portal/launch", response_model=PortalLaunchResponse)
def launch_portal_app(
    request: Request,
    payload: PortalLaunchRequest,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user)
):
    """
    Generates a single-use authorization code for 1-Click SSO Launch from the Employee Portal.
    Uses the authenticated employee identity to issue tokens.
    """
    app = db.query(ConnectedApplication).filter(
        ConnectedApplication.client_id == payload.client_id
    ).first()
    if not app:
        # Fallback: check if payload.client_id matches {app_code}-spoke-client
        candidate_code = payload.client_id.replace("-spoke-client", "").strip().lower()
        app = db.query(ConnectedApplication).filter(
            (ConnectedApplication.client_id == payload.client_id) |
            (ConnectedApplication.app_code == candidate_code)
        ).first()
        if app:
            if not app.client_id:
                app.client_id = f"{app.app_code}-spoke-client"
            if not app.client_secret:
                app.client_secret = f"sec_{app.app_code}_oauth_secret_2026"
            if not app.redirect_uris:
                app.redirect_uris = f"http://localhost:3000/portal/callback,https://{app.app_code}.windowasia.com/auth/callback"
            db.commit()
            db.refresh(app)

    if not app:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"App with client_id '{payload.client_id}' not found"
        )
    if not app.is_active or not app.sso_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Application '{app.app_name}' is not currently available for SSO"
        )
    is_sso_client_mode = (app.connector_type or "").upper() in ["SSO_ONLY", "SSO_CLIENT", "CLIENT_MODE", "ON_PREM_SSO"]
    if app.health_status == "OFFLINE" and not is_sso_client_mode:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"ระบบ '{app.app_name}' ขณะนี้อยู่ในสถานะออฟไลน์ (ปิดปรับปรุงชั่วคราว) ไม่สามารถเปิดใช้งานผ่าน SSO ได้"
        )
    if getattr(app, "spoke_sso_status", "UNKNOWN") == "DISABLED" and not is_sso_client_mode:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"ระบบ '{app.app_name}' ปิดรับการเข้าใช้งานผ่าน Single Sign-On ชั่วคราว (Break-Glass Active) กรุณาเข้าสู่ระบบผ่านหน้าเว็บหลักของระบบดังกล่าว"
        )

    # Validate authorization for authenticated user BEFORE network policy check
    if current_user.username.lower() not in {"admin", "superadmin"}:
        hr_ident = db.query(MasterIdentity).filter(
            func.lower(MasterIdentity.username) == current_user.username.lower()
        ).first()
        if hr_ident and getattr(hr_ident, "hr_status", "ACTIVE") == "RESIGNED":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"บัญชี '{current_user.username}' ถูกระงับสิทธิ์อัตโนมัติตามสถานะลาออกในระบบ HR"
            )
    if current_user.role not in ["SUPER_ADMIN", "ADMIN"]:
        ident = db.query(MasterIdentity).filter(
            func.lower(MasterIdentity.username) == current_user.username.lower()
        ).first()
        if not ident:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"ไม่พบข้อมูลตัวตนของบัญชี '{current_user.username}' ในระบบ Central IAM"
            )
        target_app_id = app.id
        if app.app_code == "wa_rdt2":
            sap_app = db.query(ConnectedApplication).filter(ConnectedApplication.app_code == "sap_b1").first()
            if sap_app:
                target_app_id = sap_app.id

        mapping = db.query(AppAccountMapping).filter(
            AppAccountMapping.identity_id == ident.id,
            (AppAccountMapping.application_id == target_app_id) | (AppAccountMapping.application_id == app.id),
            AppAccountMapping.is_active_in_app == True
        ).first()
        if not mapping:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"ท่านไม่ได้รับสิทธิ์เข้าใช้งานระบบ '{app.app_name}' กรุณาติดต่อฝ่ายเทคโนโลยีสารสนเทศ (ต้องมีสิทธิ์ในระบบ SAP B1)"
            )
        launch_username = mapping.app_username or current_user.username
    else:
        launch_username = current_user.username

    # Validate Network Policy & VPN Authorization Guard
    client_ip = get_client_ip(request)
    client_verified = bool(getattr(payload, "client_vpn_verified", False))
    if not is_client_authorized_for_app_network(client_ip, app, db) and not client_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"แอปพลิเคชัน '{app.app_name}' อนุญาตให้เข้าใช้งานเฉพาะเมื่อเชื่อมต่อ VPN องค์กร หรือใช้งานจากเครือข่ายภายในสำนักงานเท่านั้น"
        )

    # 1. Dedicated Portal Launch URL (RFC 9700 Seamless SSO Initiation Bounce, e.g. /auth/start)
    if app.portal_launch_url:
        launch_target = app.portal_launch_url
        parsed_launch = urlparse(launch_target)
        launch_params = parse_qsl(parsed_launch.query, keep_blank_values=True)
        existing_keys = {k for k, _ in launch_params}
        if app.connector_type != "RDP" and app.app_code != "wa_rdt2" and "launch" not in existing_keys:
            launch_params.append(("launch", "portal"))
        if app.app_code == "wa_rdt2" and client_verified and "vpn_verified" not in existing_keys:
            launch_params.append(("vpn_verified", "1"))
        launch_target = urlunparse((
            parsed_launch.scheme,
            parsed_launch.netloc,
            parsed_launch.path,
            parsed_launch.params,
            urlencode(launch_params),
            parsed_launch.fragment,
        ))

        logger.info(
            "Portal launch for user '%s' to app '%s' via configured portal_launch_url: %s",
            launch_username, app.app_code, launch_target
        )
        return PortalLaunchResponse(
            status="SUCCESS",
            app_code=app.app_code,
            app_name=app.app_name,
            launch_url=launch_target,
            code=None,
            expires_in=60
        )

    # Determine callback URI
    redirect_uri = None
    if payload.target_redirect_uri:
        candidate = payload.target_redirect_uri.strip()
        allowed = [u.strip() for u in (app.redirect_uris or "").split(",") if u.strip()]
        if app.base_url:
            allowed.append(app.base_url.rstrip("/"))
        if any(candidate.startswith(a) or a.startswith(candidate) for a in allowed) or "localhost:3000/portal/callback" in candidate:
            redirect_uri = candidate

    if not redirect_uri:
        uris = [u.strip() for u in (app.redirect_uris or "").split(",") if u.strip()]
        origin = request.headers.get("origin", "")
        referer = request.headers.get("referer", "")
        is_local_request = (
            "localhost" in origin
            or "127.0.0.1" in origin
            or "localhost" in referer
            or "127.0.0.1" in referer
        )

        spoke_uris = [u for u in uris if "portal/callback" not in u]

        if is_local_request:
            local_spoke = next(
                (u for u in spoke_uris if "localhost" in u or "127.0.0.1" in u), None
            )
            if local_spoke:
                redirect_uri = local_spoke

        if not redirect_uri:
            # Prioritize production / live enterprise URI (*.windowasia.com)
            prod_uri = next((u for u in spoke_uris if "windowasia.com" in u), None)
            if prod_uri:
                redirect_uri = prod_uri
            elif spoke_uris:
                redirect_uri = spoke_uris[0]
            elif app.base_url:
                redirect_uri = app.base_url
            elif uris:
                redirect_uri = uris[0]
            else:
                redirect_uri = "http://localhost:3000/portal/callback"

    # Issue one-time code for current user with deterministic portal nonce
    portal_nonce = f"ciam_portal_{secrets.token_hex(16)}"
    code = create_authorization_code(
        db=db,
        client_id=payload.client_id,
        username=launch_username,
        redirect_uri=redirect_uri,
        scope="openid profile email",
        code_challenge=None,
        code_challenge_method="plain",
        nonce=portal_nonce
    )

    state = payload.state or f"ciam_launch_{secrets.token_hex(6)}"
    separator = "&" if "?" in (redirect_uri or "") else "?"
    launch_url = f"{redirect_uri}{separator}code={code}&state={state}&launch=portal"

    return PortalLaunchResponse(
        status="SUCCESS",
        app_code=app.app_code,
        app_name=app.app_name,
        launch_url=launch_url,
        code=code,
        expires_in=60
    )


@router.post("/portal/exchange", response_model=PortalExchangeResponse)
def portal_exchange_code(
    payload: PortalExchangeRequest,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Exchanges an authorization code for Portal verification or simulation.
    Verifies the auth code, burns it, issues RS256 token, and returns user identity claims.
    """
    auth_code = db.query(OAuthAuthorizationCode).filter(OAuthAuthorizationCode.code == payload.code).first()
    if not auth_code:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Authorization code not found or expired"
        )

    app = db.query(ConnectedApplication).filter(ConnectedApplication.client_id == auth_code.client_id).first()
    if not app:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Application for client '{auth_code.client_id}' not found"
        )

    base_url = get_public_base_url(request)
    tokens = exchange_authorization_code(
        db=db,
        code_str=payload.code,
        redirect_uri=payload.redirect_uri,
        client_id=app.client_id,
        client_secret=app.client_secret,
        code_verifier=None,
        issuer_url=base_url
    )

    user_info = get_user_info_from_token(db=db, token=tokens["access_token"])

    return PortalExchangeResponse(
        status="SUCCESS",
        app_code=app.app_code,
        app_name=app.app_name,
        access_token=tokens["access_token"],
        id_token=tokens["id_token"],
        token_type=tokens.get("token_type", "bearer"),
        expires_in=tokens.get("expires_in", 3600),
        user_info=user_info
    )


def _is_allowed_post_logout_redirect_uri(
    uri: Optional[str],
    db: Session,
    client_id: Optional[str] = None,
) -> bool:
    """Validate post_logout_redirect_uri against registered Spoke origins to prevent Open Redirect."""
    if not uri or not isinstance(uri, str):
        return False
    cleaned = uri.strip()
    if not cleaned or any(ch in cleaned for ch in ("\r", "\n", "\x00")):
        return False
    if cleaned.startswith("/"):
        return not cleaned.startswith("//") and "\\" not in cleaned

    parsed = urlparse(cleaned)
    scheme = (parsed.scheme or "").lower()
    netloc = (parsed.netloc or "").lower()
    if scheme not in ("http", "https") or not netloc:
        return False

    allowed_origins = set()
    frontend_url = getattr(settings, "FRONTEND_URL", "") or ""
    if frontend_url:
        fp = urlparse(frontend_url.strip())
        if fp.scheme in ("http", "https") and fp.netloc:
            allowed_origins.add((fp.scheme.lower(), fp.netloc.lower()))

    query = db.query(ConnectedApplication).filter(ConnectedApplication.is_active == True)
    if client_id:
        matched_app = query.filter(ConnectedApplication.client_id == client_id).all()
        apps = matched_app if matched_app else query.all()
    else:
        apps = query.all()

    for app_row in apps:
        candidates = []
        if app_row.base_url:
            candidates.append(app_row.base_url.strip())
        if app_row.portal_launch_url:
            candidates.append(app_row.portal_launch_url.strip())
        if app_row.redirect_uris:
            candidates.extend(u.strip() for u in app_row.redirect_uris.split(",") if u.strip())
        for cand in candidates:
            cp = urlparse(cand)
            if cp.scheme in ("http", "https") and cp.netloc:
                allowed_origins.add((cp.scheme.lower(), cp.netloc.lower()))

    if (scheme, netloc) in allowed_origins:
        return True

    if (
        getattr(settings, "ENVIRONMENT", "development").lower() != "production"
        and (parsed.hostname or "").lower() in ("localhost", "127.0.0.1")
    ):
        return True

    return False


@router.get("/logout")
@router.post("/logout")
def oidc_end_session_logout(
    request: Request,
    post_logout_redirect_uri: Optional[str] = Query(None, description="Optional URI to redirect after logout"),
    client_id: Optional[str] = Query(None, description="Optional OIDC client_id"),
    state: Optional[str] = Query(None, description="Optional state parameter"),
    full_logout: Optional[str] = Query(None, description="Set '1' to force full CIAM logout"),
    return_to_portal: Optional[str] = Query(None, description="Set '1' when returning from a portal-launched Spoke App"),
    reason: Optional[str] = Query(None, description="Logout reason e.g. 'idle_timeout'"),
    db: Session = Depends(get_db),
):
    """
    OIDC RP-Initiated Logout (End-Session) Endpoint.
    Redirects the browser to the Central IAM Frontend Logout handler (/oauth/logout)
    which clears the browser's CIAM session storage and redirects to /login (or post_logout_redirect_uri).
    """
    params = {}
    if post_logout_redirect_uri:
        if _is_allowed_post_logout_redirect_uri(post_logout_redirect_uri, db=db, client_id=client_id):
            params["post_logout_redirect_uri"] = post_logout_redirect_uri.strip()
        else:
            logger.warning(
                "Rejected untrusted post_logout_redirect_uri in /oauth/logout: %s",
                post_logout_redirect_uri,
            )
    if client_id:
        params["client_id"] = client_id
    if state:
        params["state"] = state
    if full_logout:
        params["full_logout"] = full_logout
    if return_to_portal == "1":
        params["return_to_portal"] = "1"
    if reason:
        params["reason"] = reason

    qs = urlencode(params)
    target = f"/oauth/logout?{qs}" if qs else "/oauth/logout"

    if request.query_params.get("format") == "json":
        return {"status": "LOGGED_OUT", "redirect_to": target}

    return RedirectResponse(url=target, status_code=status.HTTP_302_FOUND)


@router.get("/portal/rdp/{filename}")
def download_rdp_file(
    filename: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user)
):
    """
    Dynamically generates and returns an enterprise Remote Desktop Protocol (.rdp) connection file.
    Restricted to corporate network / VPN and authenticated users with SAP B1 access.
    """
    server_host = "WA-RDT2"
    app = db.query(ConnectedApplication).filter(ConnectedApplication.app_code == "wa_rdt2").first()
    if not app:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Remote Desktop application not found")

    # Entitlement authorization check (enforced strictly before network/VPN check)
    target_username = ""
    if current_user.username.lower() not in {"admin", "superadmin"}:
        hr_ident = db.query(MasterIdentity).filter(
            func.lower(MasterIdentity.username) == current_user.username.lower()
        ).first()
        if hr_ident and getattr(hr_ident, "hr_status", "ACTIVE") == "RESIGNED":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"บัญชี '{current_user.username}' ถูกระงับสิทธิ์อัตโนมัติตามสถานะลาออกในระบบ HR"
            )
    if current_user.role not in ["SUPER_ADMIN", "ADMIN"]:
        ident = db.query(MasterIdentity).filter(
            func.lower(MasterIdentity.username) == current_user.username.lower()
        ).first()
        if not ident:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="ไม่พบข้อมูลตัวตนในระบบ")

        sap_app = db.query(ConnectedApplication).filter(ConnectedApplication.app_code == "sap_b1").first()
        has_sap = False
        if sap_app:
            mapping = db.query(AppAccountMapping).filter(
                AppAccountMapping.identity_id == ident.id,
                AppAccountMapping.application_id == sap_app.id,
                AppAccountMapping.is_active_in_app == True
            ).first()
            if mapping:
                has_sap = True
                target_username = mapping.app_username or current_user.username

        if not has_sap:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"ท่านไม่ได้รับสิทธิ์เข้าใช้งานเครื่องแม่ข่าย {server_host} เนื่องจากไม่มีบัญชีในระบบ SAP B1"
            )
    else:
        target_username = current_user.username

    # Network authorization check
    client_ip = get_client_ip(request)
    client_vpn_verified = request.query_params.get("vpn_verified") == "1" or request.headers.get("x-vpn-verified") == "1"
    if not is_client_authorized_for_app_network(client_ip, app, db) and not client_vpn_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"การเข้าถึงเครื่องแม่ข่าย {server_host} ได้เฉพาะเครือข่ายภายในองค์กร (HO, FAC) หรือผ่าน VPN เท่านั้น"
        )

    # Build RDP config
    username_line = f"username:s:WINDOWASIA\\{target_username}\n" if target_username else "username:s:WINDOWASIA\\\n"
    rdp_content = (
        f"full address:s:{server_host}\n"
        f"prompt for credentials:i:1\n"
        f"administrative session:i:0\n"
        f"{username_line}"
        f"screen mode id:i:2\n"
        f"use multimon:i:1\n"
        f"session bpp:i:32\n"
        f"compression:i:1\n"
        f"keyboardhook:i:2\n"
        f"audiomode:i:0\n"
        f"redirectprinters:i:1\n"
        f"redirectcomports:i:0\n"
        f"redirectsmartcards:i:1\n"
        f"redirectclipboard:i:1\n"
        f"redirectposdevices:i:0\n"
        f"autoreconnection enabled:i:1\n"
        f"authentication level:i:2\n"
        f"enablecredsspsupport:i:1\n"
    )

    clean_filename = f"{server_host.lower()}.rdp"
    return Response(
        content=rdp_content,
        media_type="application/x-rdp",
        headers={
            "Content-Disposition": f'attachment; filename="{clean_filename}"',
            "Cache-Control": "no-store, no-cache, must-revalidate",
        }
    )



