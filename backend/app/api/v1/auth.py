import json
import logging
from typing import Optional
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.config import settings
from app.core.security import verify_password, create_access_token, hash_password, decode_access_token
from app.models.user import AdminUser
from app.models.audit import IamAuditLog
from app.schemas.auth import (
    LoginRequest,
    LoginChallengeResponse,
    TokenResponse,
    AdminUserOut,
    AdminRoleUpdateRequest,
    AdminProfileUpdateRequest,
    PortalPreferencesUpdateRequest,
)
from app.api.deps import get_current_admin, get_current_user, require_admin_write
from app.models.identity import MasterIdentity
from app.core.bot_defense import (
    auth_rate_limiter,
    create_login_challenge,
    extract_client_ip,
    verify_login_challenge,
    verify_submission_timing,
)
from sqlalchemy import func

logger = logging.getLogger("ciam.auth")
router = APIRouter(prefix="/auth", tags=["Authentication"])

MAX_FAILED_ATTEMPTS = 5
LOCKOUT_MINUTES = 15


def _resolve_is_ad_user(username: str, ident: Optional[MasterIdentity]) -> bool:
    """
    Determine if an account is an Active Directory user or a Local Account.
    - Built-in admins ('admin', 'superadmin'): Local Account (False)
    - Identities explicitly flagged with exception_type == 'LOCAL_ACCOUNT': Local Account (False)
    - All other corporate accounts (e.g. Chaiwat.N, Thanaphat.C, Patcha.S): Active Directory (True)
    """
    clean_u = (username or "").strip().lower()
    if clean_u in ["admin", "superadmin"]:
        return False
    if ident and ident.exception_type == "LOCAL_ACCOUNT":
        return False
    return True


def _enrich_user_out(out: AdminUserOut, user: AdminUser, db: Session, ident: Optional[MasterIdentity] = None) -> AdminUserOut:
    """Populate AD status, department, employee_id, and 90-day password expiry info."""
    if ident is None:
        ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == user.username.lower()).first()

    out.is_ad_user = _resolve_is_ad_user(user.username, ident)
    out.must_change_password = bool(getattr(user, "must_change_password", False))

    if not out.is_ad_user:
        from app.core.security import check_password_expiry
        is_exp, days_left, exp_at = check_password_expiry(user.password_changed_at, user.created_at)
        out.password_changed_at = user.password_changed_at
        out.password_expires_at = exp_at
        out.days_until_password_expiry = days_left
        out.is_password_expired = is_exp

        # If expired, enforce must_change_password
        if is_exp:
            out.must_change_password = True
            if not user.must_change_password:
                user.must_change_password = True
                try:
                    db.commit()
                except Exception:
                    db.rollback()

    if ident:
        out.department = ident.department
        out.employee_id = ident.employee_id
        if ident.full_name and ident.full_name != user.username:
            out.full_name = ident.full_name
        if not out.telegram_id and ident.telegram_id:
            out.telegram_id = ident.telegram_id

    return out


@router.get("/login-challenge", response_model=LoginChallengeResponse)
def get_login_challenge(response: Response):
    """
    Issue a server-signed HMAC timing challenge for Layer 3 Bot Velocity Defense.
    Eliminates client-server clock skew false positives and supports Password Manager autofill.
    """
    response.headers["Cache-Control"] = "no-store"
    return create_login_challenge(settings.SECRET_KEY)


@router.post("/login", response_model=TokenResponse)
def login(login_req: LoginRequest, request: Request, db: Session = Depends(get_db)):
    """
    Authenticate Admin user and issue JWT Bearer token.
    Compliant with ISO 27001 A.9.4.2 (Secure log-on) & A.12.4.1 (Event logging).
    Features Honeypot bot protection and Brute-force account lockout.
    """
    # Extract client IP via bot defense resolver (honors CF-Connecting-IP, X-Forwarded-For, X-Real-IP)
    client_ip = extract_client_ip(request)
    user_agent = request.headers.get("user-agent", "unknown")[:250]

    # 1. Sliding Window IP Rate Limiting (Anti-DDoS & Brute-Force Bot Spraying)
    is_allowed, remaining, retry_after = auth_rate_limiter.is_allowed(client_ip, limit=10, window_seconds=60)
    if not is_allowed:
        db.add(IamAuditLog(
            actor_username=f"rate-limit:{client_ip}",
            action_type="IP_RATE_LIMITED",
            target_username=login_req.username[:100] if login_req.username else "UNKNOWN",
            execution_mode="BOT_DEFENSE",
            ip_address=client_ip,
            status="FAILED",
            reason=f"Exceeded 10 requests within 60s sliding window (Retry after {retry_after}s)",
            details=f"User-Agent: {user_agent}"
        ))
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"คุณพยายามเข้าสู่ระบบถี่เกินกำหนด กรุณารอ {retry_after} วินาที แล้วลองใหม่อีกครั้ง",
            headers={"Retry-After": str(retry_after)}
        )

    # 2. Honeypot Decoy Trap Evaluation
    # Legitimate users never see or populate corporate_fax or security_honey.
    if login_req.corporate_fax or login_req.security_honey:
        honeypot_val = login_req.corporate_fax or login_req.security_honey
        db.add(IamAuditLog(
            actor_username=f"bot:{client_ip}",
            action_type="BOT_HONEYPOT_DETECTED",
            target_username=login_req.username[:100],
            execution_mode="SECURITY_TRAP",
            ip_address=client_ip,
            status="FAILED",
            reason="Automated bot detected via honeypot decoy submission",
            details=f"Trap value: '{honeypot_val[:100]}', User-Agent: {user_agent}"
        ))
        db.commit()
        # Return generic error to prevent revealing trap trigger
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง"
        )

    # 3. Submission Velocity & Timing Guard (Server-Signed Challenge -> Monotonic Elapsed -> Legacy Fallback)
    if login_req.login_challenge:
        is_timing_valid, elapsed_ms, reason_code = verify_login_challenge(
            login_req.login_challenge,
            settings.SECRET_KEY,
            min_elapsed_ms=350,
            max_elapsed_hours=24,
        )
        if not is_timing_valid:
            db.add(IamAuditLog(
                actor_username=f"bot:{client_ip}",
                action_type="BOT_TIMING_VIOLATION",
                target_username=login_req.username[:100] if login_req.username else "UNKNOWN",
                execution_mode="BOT_DEFENSE",
                ip_address=client_ip,
                status="FAILED",
                reason=f"Challenge timing rejected ({reason_code}, Elapsed: {elapsed_ms}ms, Threshold: 350ms)",
                details=f"Reason: {reason_code}, User-Agent: {user_agent}"
            ))
            db.commit()
            if reason_code == "EXPIRED_CHALLENGE":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="หน้าเข้าสู่ระบบเปิดค้างไว้นานเกินกำหนด ระบบได้รีเฟรชความปลอดภัยให้แล้ว กรุณากดเข้าสู่ระบบอีกครั้ง",
                    headers={"X-Challenge-Expired": "1"},
                )
            if reason_code == "INVALID_SIGNATURE":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="ข้อมูลตรวจสอบความปลอดภัยไม่ถูกต้อง กรุณารีเฟรชหน้าแล้วลองใหม่อีกครั้ง",
                    headers={"X-Challenge-Expired": "1"},
                )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="ตรวจพบความเร็วการส่งข้อมูลผิดปกติของมนุษย์ กรุณารอสักครู่แล้วลองใหม่อีกครั้ง"
            )
    elif login_req.client_elapsed_ms is not None:
        if login_req.client_elapsed_ms < 0 or login_req.client_elapsed_ms < 350:
            db.add(IamAuditLog(
                actor_username=f"bot:{client_ip}",
                action_type="BOT_TIMING_VIOLATION",
                target_username=login_req.username[:100] if login_req.username else "UNKNOWN",
                execution_mode="BOT_DEFENSE",
                ip_address=client_ip,
                status="FAILED",
                reason=f"Suspicious monotonic client_elapsed_ms (Elapsed: {login_req.client_elapsed_ms}ms, Threshold: 350ms)",
                details=f"client_elapsed_ms: {login_req.client_elapsed_ms}, User-Agent: {user_agent}"
            ))
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="ตรวจพบความเร็วการส่งข้อมูลผิดปกติของมนุษย์ กรุณารอสักครู่แล้วลองใหม่อีกครั้ง"
            )
    elif login_req.form_render_ts is not None:
        is_timing_valid, elapsed_ms = verify_submission_timing(login_req.form_render_ts, min_elapsed_ms=400)
        if not is_timing_valid:
            db.add(IamAuditLog(
                actor_username=f"bot:{client_ip}",
                action_type="BOT_TIMING_VIOLATION",
                target_username=login_req.username[:100] if login_req.username else "UNKNOWN",
                execution_mode="BOT_DEFENSE",
                ip_address=client_ip,
                status="FAILED",
                reason=f"Suspicious submission velocity detected (Elapsed: {elapsed_ms}ms, Threshold: 400ms)",
                details=f"Form render ts: {login_req.form_render_ts}, User-Agent: {user_agent}"
            ))
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="ตรวจพบความเร็วการส่งข้อมูลผิดปกติของมนุษย์ กรุณารอสักครู่แล้วลองใหม่อีกครั้ง"
            )

    now = datetime.now(timezone.utc)
    raw_username = login_req.username.strip()
    clean_username = raw_username
    if "\\" in clean_username:
        clean_username = clean_username.split("\\")[-1]
    if "@" in clean_username:
        clean_username = clean_username.split("@")[0]

    user = db.query(AdminUser).filter(AdminUser.username.ilike(clean_username)).first()

    # 2. Account Lockout Check (Brute-Force Prevention)
    if user and user.locked_until:
        locked_until_aware = user.locked_until
        if locked_until_aware.tzinfo is None:
            locked_until_aware = locked_until_aware.replace(tzinfo=timezone.utc)
        if locked_until_aware > now:
            remaining_mins = max(1, int((locked_until_aware - now).total_seconds() // 60) + 1)
            db.add(IamAuditLog(
                actor_username=f"user:{user.username}",
                action_type="ADMIN_LOGIN_LOCKED",
                target_username=user.username,
                execution_mode="PASSWORD_AUTH",
                ip_address=client_ip,
                status="FAILED",
                reason=f"Login rejected: Account locked until {locked_until_aware.isoformat()}",
                details=f"Remaining lockout: ~{remaining_mins} minutes, IP: {client_ip}"
            ))
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_423_LOCKED,
                detail=f"บัญชีถูกระงับชั่วคราวเนื่องจากใส่รหัสผ่านผิดเกินกำหนด ({MAX_FAILED_ATTEMPTS} ครั้ง) กรุณาลองใหม่อีกครั้งใน {remaining_mins} นาที"
            )
        else:
            # Lockout expired, reset counter
            user.locked_until = None
            user.failed_login_attempts = 0
            db.commit()

    # 3. Credential Verification
    auth_mode = "PASSWORD_AUTH"
    is_valid = user and verify_password(login_req.password, user.hashed_password)

    # If local admin auth failed or user not in AdminUser, attempt Active Directory verification
    if not is_valid:
        ad_auth_success = False
        ad_err_detail = ""
        try:
            from app.models.application import ConnectedApplication
            from app.connectors.ad_proxy import get_ad_gateway_candidates, get_ad_gateway_cluster_config
            import httpx

            ad_app = db.query(ConnectedApplication).filter(ConnectedApplication.app_code == "ad").first()
            url_candidates = get_ad_gateway_candidates(db, primary_override=ad_app.base_url if ad_app else None)
            cluster_cfg = get_ad_gateway_cluster_config(db)
            timeout_map = {s["url"]: float(s.get("timeout_seconds") or 3.5) for s in cluster_cfg.get("servers", [])}

            # Active Directory Authentication for Central IAM
            # Strict Enterprise Rule: When authenticating from Central IAM, identify strictly as 'CIAM'.
            # Do NOT probe other spoke applications.
            ad_app_id = (ad_app.client_id if ad_app and ad_app.client_id else None) or getattr(settings, "AD_APP_ID", "CIAM") or "CIAM"
            ad_secret = (
                (ad_app.client_secret or ad_app.api_key) if ad_app else None
            ) or getattr(settings, "AD_SECRET_KEY", None) or "aa0a27f191208cbe6543c88636d18ff40b9bea422dfc51d426bf920ca54c1823"
            origin_ip = (ad_app.sap_company_db if ad_app and ad_app.sap_company_db else None) or getattr(settings, "AD_ORIGIN_IP", "157.173.219.153")

            # Standard ISO 8601 UTC timestamp per AD Gateway requirements (avoids clock drift 403)
            utc_timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

            ad_probe_logs: list = []

            for ad_base_candidate in url_candidates:
                ad_url = f"{ad_base_candidate}/api/v2/login"
                req_timeout = timeout_map.get(ad_base_candidate, 3.5)
                payload = {
                    "app_id": ad_app_id,
                    "app_name": ad_app_id,
                    "secret_key": ad_secret,
                    "username": clean_username,
                    "password": login_req.password,
                    "timestamp": utc_timestamp
                }
                headers = {
                    "Content-Type": "application/json",
                    "X-Forwarded-For": origin_ip,
                    "x-forwarded-for": origin_ip,
                    "X-Request-Timestamp": utc_timestamp,
                    "X-Timestamp": utc_timestamp,
                    "timestamp": utc_timestamp,
                    "X-App-Id": ad_app_id,
                    "x-app-id": ad_app_id,
                    "X-App-Name": ad_app_id,
                    "x-app-name": ad_app_id,
                    "X-Secret-Key": ad_secret,
                    "x-secret-key": ad_secret,
                    "X-Management-API-Key": ad_secret,
                    "x-management-api-key": ad_secret,
                }
                try:
                    with httpx.Client(timeout=req_timeout) as client:
                        ad_resp = client.post(ad_url, json=payload, headers=headers)
                    resp_text_preview = ad_resp.text[:500]
                    ad_probe_logs.append({
                        "url": ad_url,
                        "app_id": ad_app_id,
                        "user": clean_username,
                        "status_code": ad_resp.status_code,
                        "response": resp_text_preview,
                        "timestamp": utc_timestamp
                    })
                    logger.info(
                        "AD Gateway auth request URL=%s app_id=%s user=%s ts=%s → HTTP %s: %s",
                        ad_url, ad_app_id, clean_username, utc_timestamp, ad_resp.status_code, resp_text_preview[:200]
                    )
                    if ad_resp.status_code == 200:
                        try:
                            resp_data = ad_resp.json()
                        except Exception:
                            resp_data = {}

                        is_auth_ok = (
                            resp_data.get("success") in [True, "true", "True", 1]
                            or resp_data.get("authenticated") in [True, "true", "True", 1]
                            or resp_data.get("status") in ["success", "OK", "ok", True, 200]
                            or resp_data.get("code") in [200, "200"]
                            or ("user" in resp_data and not resp_data.get("error"))
                            or ("userData" in resp_data and not resp_data.get("error"))
                            or ("sAMAccountName" in resp_data and not resp_data.get("error"))
                            or ("data" in resp_data and not resp_data.get("error"))
                        )
                        if is_auth_ok and not resp_data.get("error"):
                            ad_auth_success = True
                            break  # success — authenticated via AD Gateway
                        else:
                            ad_err_detail = resp_data.get("message") or resp_data.get("error") or "AD Gateway rejected credentials"
                            break  # AD explicitly rejected credentials — do not double-count against Domain Controller
                    elif ad_resp.status_code in (400, 401, 403, 404, 422):
                        ad_err_detail = f"AD Gateway HTTP {ad_resp.status_code}: {resp_text_preview}"
                        break  # Smart failover: stop on credential/policy error so AD bad-password lockout counter isn't doubled
                    else:
                        ad_err_detail = f"AD Gateway HTTP {ad_resp.status_code}: {resp_text_preview}"
                        continue  # 5xx server error -> try next VPN / AD Gateway channel
                except (httpx.ConnectError, httpx.ConnectTimeout) as conn_err:
                    err_str = str(conn_err)
                    ad_probe_logs.append({
                        "url": ad_url,
                        "app_id": ad_app_id,
                        "user": clean_username,
                        "error": f"Connection unreachable: {err_str}",
                        "timestamp": utc_timestamp
                    })
                    ad_err_detail = f"AD Gateway connection error ({ad_base_candidate}): {err_str[:120]}"
                except Exception as probe_err:
                    err_str = str(probe_err)
                    ad_probe_logs.append({
                        "url": ad_url,
                        "app_id": ad_app_id,
                        "user": clean_username,
                        "error": err_str,
                        "timestamp": utc_timestamp
                    })
                    ad_err_detail = f"AD Gateway connection error ({ad_base_candidate}): {err_str[:120]}"
                    logger.warning("AD Gateway request exception URL=%s app_id=%s: %s", ad_url, ad_app_id, probe_err)
                if ad_auth_success:
                    break

            # Fail-safe Direct LDAP Bind Fallback (per HANDOFF.md Section 1)
            # If REST Gateway probe didn't succeed (e.g. app_id not found in registry.json or group restriction in index.js),
            # attempt direct LDAP bind against the Domain Controller (172.18.0.1:389).
            if not ad_auth_success:
                try:
                    import ldap3
                    ad_host = getattr(settings, "AD_HOST", "172.18.0.1")
                    domain = "wa.net"
                    ldap_user_candidates = [
                        f"{clean_username}@{domain}",
                        f"WA\\{clean_username}",
                        clean_username
                    ]
                    server = ldap3.Server(ad_host, port=389, connect_timeout=1)
                    for upn_user in ldap_user_candidates:
                        try:
                            ldap_conn = ldap3.Connection(server, user=upn_user, password=login_req.password, auto_bind=False)
                            if ldap_conn.bind():
                                ad_auth_success = True
                                auth_mode = "ACTIVE_DIRECTORY_LDAP"
                                logger.info("Direct LDAP Bind succeeded for user '%s' via %s", clean_username, upn_user)
                                ldap_conn.unbind()
                                break
                        except Exception as bind_err:
                            logger.debug("LDAP bind candidate '%s' error: %s", upn_user, bind_err)
                except Exception as ldap_probe_err:
                    logger.debug("Direct LDAP probe exception: %s", ldap_probe_err)

        except Exception as ad_err:
            logger.warning("Active Directory login verification exception: %s", ad_err)
            ad_err_detail = str(ad_err)[:150]

        if ad_auth_success:
            is_valid = True
            auth_mode = "ACTIVE_DIRECTORY_AUTH"
            # Check if this user should have admin privileges
            is_default_admin = clean_username.lower() in ["admin", "superadmin", "chaiwat.n"]

            # Ensure AdminUser record exists for access token & profile resolution
            ident = db.query(MasterIdentity).filter(MasterIdentity.username.ilike(clean_username)).first()
            if ident and getattr(ident, "hr_status", "ACTIVE") == "RESIGNED" and clean_username.lower() not in {"admin", "superadmin"}:
                if user and user.is_active:
                    user.is_active = False
                db.add(IamAuditLog(
                    actor_username=f"user:{clean_username}",
                    action_type="HR_RESIGNED_LOGIN_BLOCKED",
                    target_username=clean_username,
                    affected_app_code="SSO",
                    execution_mode="PASSWORD_AUTH",
                    ip_address=client_ip,
                    status="FAILED",
                    reason=f"Blocked AD login for HR-resigned employee (resignation_date={ident.resignation_date})",
                    details=f"User-Agent: {user_agent}"
                ))
                db.commit()
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="บัญชีนี้ถูกระงับสิทธิ์อัตโนมัติตามสถานะลาออกในระบบ HR กรุณาติดต่อฝ่ายเทคโนโลยีสารสนเทศหรือฝ่ายบุคคล"
                )
            try:
                if not user:
                    from app.core.security import hash_password
                    import secrets

                    full_name = ident.full_name if ident else clean_username
                    email = ident.email if ident else f"{clean_username.lower()}@windowasia.com"
                    user_role = "SUPER_ADMIN" if is_default_admin else "PORTAL_USER"

                    user = AdminUser(
                        username=clean_username,
                        email=email,
                        full_name=full_name,
                        hashed_password=hash_password(secrets.token_urlsafe(32)),
                        role=user_role,
                        is_active=True,
                        failed_login_attempts=0
                    )
                    db.add(user)
                    db.commit()
                    db.refresh(user)
                else:
                    user.failed_login_attempts = 0
                    user.locked_until = None
                    user.is_active = True
                    # Preserve existing role configured in AdminUser table without overwriting
                    db.commit()
                logger.info("AD Authentication succeeded for user '%s' (Role: %s)", clean_username, user.role)
            except Exception as user_provision_err:
                logger.error("Error creating/updating AdminUser on AD login: %s", user_provision_err)
                db.rollback()
                # Re-query existing user in case of race condition
                user = db.query(AdminUser).filter(AdminUser.username.ilike(clean_username)).first()

    if not is_valid:
        if user:
            user.failed_login_attempts = (user.failed_login_attempts or 0) + 1
            if user.failed_login_attempts >= MAX_FAILED_ATTEMPTS:
                user.locked_until = now + timedelta(minutes=LOCKOUT_MINUTES)
                db.add(IamAuditLog(
                    actor_username=f"user:{user.username}",
                    action_type="ADMIN_ACCOUNT_LOCKED",
                    target_username=user.username,
                    execution_mode="PASSWORD_AUTH",
                    ip_address=client_ip,
                    status="FAILED",
                    reason=f"Account locked for {LOCKOUT_MINUTES} minutes after {user.failed_login_attempts} failed attempts",
                    details=f"User-Agent: {user_agent}"
                ))
            audit_details_obj = {
                "user_agent": user_agent,
                "ip": client_ip,
                "ad_gateway_probes": locals().get("ad_probe_logs", []),
                "ad_error": locals().get("ad_err_detail", None),
            }
            audit_details_json = json.dumps(audit_details_obj, ensure_ascii=False)

            if user:
                db.add(IamAuditLog(
                    actor_username=f"user:{user.username}",
                    action_type="ADMIN_LOGIN_FAILED",
                    target_username=user.username,
                    execution_mode="PASSWORD_AUTH",
                    ip_address=client_ip,
                    status="FAILED",
                    reason=f"Invalid credentials (AD/Local): {ad_err_detail or 'Password mismatch'} (Attempt {user.failed_login_attempts}/{MAX_FAILED_ATTEMPTS})",
                    details=audit_details_json
                ))
            else:
                db.add(IamAuditLog(
                    actor_username=f"ip:{client_ip}",
                    action_type="ADMIN_LOGIN_FAILED",
                    target_username=login_req.username[:100],
                    execution_mode="PASSWORD_AUTH",
                    ip_address=client_ip,
                    status="FAILED",
                    reason=f"Authentication failed (AD/Local): {ad_err_detail or 'User not found in directory'}",
                    details=audit_details_json
                ))
            db.commit()

        # ISO 27001 A.9.4.2: Generic error message to prevent username enumeration
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง"
        )

    # 4. Account Inactive Check & HR Resignation Guard
    if clean_username.lower() not in {"admin", "superadmin"}:
        hr_ident = db.query(MasterIdentity).filter(MasterIdentity.username.ilike(clean_username)).first()
        if hr_ident and getattr(hr_ident, "hr_status", "ACTIVE") == "RESIGNED":
            if user and user.is_active:
                user.is_active = False
            db.add(IamAuditLog(
                actor_username=f"user:{clean_username}",
                action_type="HR_RESIGNED_LOGIN_BLOCKED",
                target_username=clean_username,
                affected_app_code="SSO",
                execution_mode="PASSWORD_AUTH",
                ip_address=client_ip,
                status="FAILED",
                reason=f"Blocked login for HR-resigned employee (resignation_date={hr_ident.resignation_date})",
                details=f"User-Agent: {user_agent}"
            ))
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="บัญชีนี้ถูกระงับสิทธิ์อัตโนมัติตามสถานะลาออกในระบบ HR กรุณาติดต่อฝ่ายเทคโนโลยีสารสนเทศหรือฝ่ายบุคคล"
            )

    if not user.is_active:
        db.add(IamAuditLog(
            actor_username=f"user:{user.username}",
            action_type="ADMIN_LOGIN_INACTIVE",
            target_username=user.username,
            execution_mode="PASSWORD_AUTH",
            ip_address=client_ip,
            status="FAILED",
            reason="Admin account is marked inactive / disabled",
            details=f"User-Agent: {user_agent}"
        ))
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="บัญชีผู้ดูแลระบบนี้ถูกปิดการใช้งาน กรุณาติดต่อผู้ดูแลระบบสูงสุด"
        )

    # 5. Success: Reset failed attempts & Update last login + sliding activity timestamp
    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = now
    user.last_activity_at = now
    success_details_obj = {
        "role": user.role,
        "ip": client_ip,
        "user_agent": user_agent,
        "ad_gateway_probes": locals().get("ad_probe_logs", []),
    }
    db.add(IamAuditLog(
        actor_username=f"user:{user.username}",
        action_type="ADMIN_LOGIN_SUCCESS",
        target_username=user.username,
        execution_mode=auth_mode,
        ip_address=client_ip,
        status="SUCCESS",
        reason=f"User '{user.username}' authenticated successfully via {auth_mode} (Role: {user.role}, IP: {client_ip})",
        details=json.dumps(success_details_obj, ensure_ascii=False)
    ))
    db.commit()

    user_out = AdminUserOut.model_validate(user)
    ident_login = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == user.username.lower()).first()
    user_out = _enrich_user_out(user_out, user, db, ident_login)

    token = create_access_token(subject=user.username)
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        user=user_out
    )

@router.get("/me", response_model=AdminUserOut)
def get_current_user_profile(
    current_user: AdminUser = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Return currently logged in user profile with MasterIdentity details and 90-day password expiry."""
    out = AdminUserOut.model_validate(current_user)
    ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == current_user.username.lower()).first()
    return _enrich_user_out(out, current_user, db, ident)


@router.post("/logout")
async def logout_session(
    request: Request,
    reason: Optional[str] = Query(None, description="Logout reason e.g. manual, idle_timeout, reauth"),
    db: Session = Depends(get_db),
):
    """
    Revoke active Central IAM JWT sessions for the caller so idle-timed-out or logged-out
    tokens can no longer be reused for Portal access or Seamless SSO.
    """
    logout_reason = (reason or "").strip().lower()
    try:
        raw_body = await request.body()
        if raw_body:
            parsed = json.loads(raw_body.decode("utf-8"))
            if isinstance(parsed, dict) and parsed.get("reason"):
                logout_reason = str(parsed.get("reason")).strip().lower()
    except Exception:
        pass

    final_reason = logout_reason or "manual"
    auth_header = request.headers.get("authorization", "")
    token = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else None

    revoked_username = None
    if token:
        payload = decode_access_token(token)
        sub = payload.get("sub") if payload else None
        if sub:
            user = db.query(AdminUser).filter(func.lower(AdminUser.username) == str(sub).lower()).first()
            if user:
                now = datetime.now(timezone.utc)
                user.session_revoked_before = now
                user.last_activity_at = None
                revoked_username = user.username
                client_ip = extract_client_ip(request)
                action_type = (
                    "SESSION_IDLE_TIMEOUT_LOGOUT"
                    if final_reason == "idle_timeout"
                    else "USER_LOGOUT"
                )
                db.add(IamAuditLog(
                    actor_username=f"user:{user.username}",
                    action_type=action_type,
                    target_username=user.username,
                    affected_app_code="CIAM",
                    execution_mode="SESSION_GOVERNANCE",
                    ip_address=client_ip,
                    status="SUCCESS",
                    reason=(
                        "เพิกถอนเซสชันอัตโนมัติเนื่องจาก Idle Timeout เกินกำหนด"
                        if final_reason == "idle_timeout"
                        else f"ผู้ใช้งานออกจากระบบและเพิกถอน Token (reason={final_reason})"
                    ),
                ))
                db.commit()

    return {
        "status": "LOGGED_OUT",
        "reason": final_reason,
        "revoked_username": revoked_username,
    }


@router.put("/portal-preferences", response_model=AdminUserOut)
def update_portal_preferences(
    payload: PortalPreferencesUpdateRequest,
    current_user: AdminUser = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Save current user's personal SSO Portal preferences (app_order & light/dark theme)."""
    existing: dict = {}
    if current_user.portal_preferences:
        try:
            parsed = json.loads(current_user.portal_preferences)
            if isinstance(parsed, dict):
                existing = parsed
        except Exception:
            existing = {}

    if payload.app_order is not None:
        cleaned_order: list = []
        seen_codes: set = set()
        for code in payload.app_order:
            c = str(code or "").strip().lower()
            if c and c not in seen_codes:
                seen_codes.add(c)
                cleaned_order.append(c)
        existing["app_order"] = cleaned_order

    if payload.theme is not None:
        existing["theme"] = payload.theme

    current_user.portal_preferences = json.dumps(existing, ensure_ascii=False)
    db.commit()
    db.refresh(current_user)

    out = AdminUserOut.model_validate(current_user)
    ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == current_user.username.lower()).first()
    return _enrich_user_out(out, current_user, db, ident)


@router.put("/profile", response_model=AdminUserOut)
def update_current_user_profile(
    payload: AdminProfileUpdateRequest,
    request: Request,
    current_user: AdminUser = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Update logged in user's profile (Admin: Full Name, Email, Telegram ID, Password; Portal User: Password, Telegram ID)."""
    is_portal_user = (current_user.role or "").upper() == "PORTAL_USER"
    if not is_portal_user:
        if payload.full_name is not None and payload.full_name.strip():
            current_user.full_name = payload.full_name.strip()
        if payload.email is not None:
            current_user.email = str(payload.email).strip() or None
    if payload.telegram_id is not None:
        t_id = payload.telegram_id.strip()
        current_user.telegram_id = t_id if t_id else None
    if payload.new_password:
        from app.core.security import validate_password_complexity
        pwd_err = validate_password_complexity(payload.new_password, username=current_user.username)
        if pwd_err:
            raise HTTPException(status_code=400, detail=pwd_err)
        current_user.hashed_password = hash_password(payload.new_password)
        current_user.password_changed_at = datetime.now(timezone.utc)
        current_user.must_change_password = False

    # Also sync to MasterIdentity if exists (never let PORTAL_USER overwrite AD/HR email or full_name)
    ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == current_user.username.lower()).first()
    if ident:
        if not is_portal_user:
            if payload.full_name is not None and payload.full_name.strip():
                ident.full_name = payload.full_name.strip()
            if payload.email is not None:
                ident.email = str(payload.email).strip() or None
        if payload.telegram_id is not None:
            t_id = payload.telegram_id.strip()
            ident.telegram_id = t_id if t_id else None

    db.commit()
    db.refresh(current_user)

    client_ip = extract_client_ip(request)
    # Audit log
    db.add(IamAuditLog(
        actor_username=current_user.username,
        action_type="UPDATE_ADMIN_PROFILE",
        target_username=current_user.username,
        affected_app_code="CIAM",
        execution_mode="PORTAL_ADMIN",
        ip_address=client_ip,
        reason=f"อัปเดตข้อมูลโปรไฟล์ผู้ดูแลระบบ (Telegram ID: {current_user.telegram_id or 'N/A'}{', เปลี่ยนรหัสผ่านใหม่' if payload.new_password else ''})",
        status="SUCCESS"
    ))
    db.commit()

    out = AdminUserOut.model_validate(current_user)
    return _enrich_user_out(out, current_user, db, ident)


@router.get("/admins", response_model=list[AdminUserOut])
def list_admin_users(
    current_admin: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db)
):
    """List all registered administrators and power users."""
    users = db.query(AdminUser).order_by(AdminUser.role, AdminUser.username).all()
    results = []
    for u in users:
        out = AdminUserOut.model_validate(u)
        ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == u.username.lower()).first()
        if ident:
            out.department = ident.department
            out.employee_id = ident.employee_id
            if ident.full_name and ident.full_name != u.username:
                out.full_name = ident.full_name
            if not out.telegram_id and ident.telegram_id:
                out.telegram_id = ident.telegram_id
        results.append(out)
    return results


@router.patch("/admins/{username}/role", response_model=AdminUserOut)
def update_user_role(
    username: str,
    payload: AdminRoleUpdateRequest,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """
    Assign or update Administrator / Power User role for a user.
    Permitted roles: SUPER_ADMIN, ADMIN (Power User), IT_HELPDESK, AUDITOR, PORTAL_USER.
    """
    allowed_roles = ["SUPER_ADMIN", "ADMIN", "IT_HELPDESK", "AUDITOR", "PORTAL_USER"]
    target_role = payload.role.upper().strip()
    if target_role not in allowed_roles:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid role '{payload.role}'. Allowed: {', '.join(allowed_roles)}"
        )

    # Only SUPER_ADMIN can grant SUPER_ADMIN or change other admins
    if current_admin.role != "SUPER_ADMIN" and target_role in ["SUPER_ADMIN", "ADMIN"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Super Administrators can assign Admin/Power User privileges"
        )

    user = db.query(AdminUser).filter(func.lower(AdminUser.username) == username.lower().strip()).first()
    if user and (user.role or "").upper() == "SUPER_ADMIN" and (current_admin.role or "").upper() != "SUPER_ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Super Administrators can modify a Super Administrator's role"
        )
    if not user:
        # Check if user exists in MasterIdentity, then create AdminUser record
        ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == username.lower().strip()).first()
        import secrets
        from app.core.security import hash_password
        full_name = ident.full_name if ident else username
        email = ident.email if ident else f"{username.lower()}@windowasia.com"
        user = AdminUser(
            username=ident.username if ident else username,
            email=email,
            full_name=full_name,
            hashed_password=hash_password(secrets.token_urlsafe(32)),
            role=target_role,
            is_active=True
        )
        db.add(user)
    else:
        user.role = target_role

    client_ip = extract_client_ip(request)
    db.add(IamAuditLog(
        actor_username=current_admin.username,
        action_type="USER_ROLE_UPDATED",
        target_username=user.username,
        execution_mode="ADMIN_MANAGEMENT",
        ip_address=client_ip,
        status="SUCCESS",
        reason=f"Role updated to '{target_role}' by {current_admin.username}",
        details=f"Target: {user.username}, New Role: {target_role}"
    ))
    db.commit()
    db.refresh(user)

    out = AdminUserOut.model_validate(user)
    ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == user.username.lower()).first()
    if ident:
        out.department = ident.department
        out.employee_id = ident.employee_id
    return out
