import asyncio
import logging
import os
import secrets
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Body, Request
from fastapi.responses import FileResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

logger = logging.getLogger("ciam.applications")
from app.core.database import get_db
from app.api.deps import get_current_admin, require_admin_write, require_ops_write, require_system_admin
from app.core.url_security import validate_outbound_service_url
from app.core.portal_branding import (
    validate_portal_color,
    validate_portal_icon,
    validate_portal_logo_url,
)
from app.models.user import AdminUser
from app.models.application import ConnectedApplication
from app.models.mapping import AppAccountMapping
from app.models.audit import IamAuditLog
from app.services.network_service import get_client_ip
from app.schemas.application import (
    AppCreate,
    AppUpdate,
    AppOut,
    PingResult,
    AppCredentialOut,
    SyncScheduleOut,
    SyncScheduleUpdate,
    SyncAllResult
)
from app.connectors.factory import get_connector_for_app
from app.services.scheduler import (
    AdMassDisableBlockedError,
    get_sync_schedule,
    update_sync_schedule,
    execute_sync_all,
    persist_spoke_inventory as _persist_inventory,
    push_pending_provisions_to_spoke,
    sync_single_application,
)

router = APIRouter(prefix="/applications", tags=["Connected Applications"])


@router.get("", response_model=List[AppOut])
def list_applications(
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin)
):
    """List all registered child applications (REST and RPA)."""
    from app.models.identity import MasterIdentity
    from collections import defaultdict

    apps = db.query(ConnectedApplication).order_by(ConnectedApplication.id.asc()).all()

    # Fetch mapping data joined with MasterIdentity for exact breakdown calculation
    mapping_rows = (
        db.query(
            AppAccountMapping.application_id,
            AppAccountMapping.is_active_in_app,
            AppAccountMapping.last_sync_status,
            AppAccountMapping.is_approved_exception,
            AppAccountMapping.exception_type,
            MasterIdentity.is_active_in_ad,
            MasterIdentity.ad_guid,
            MasterIdentity.employee_id,
            MasterIdentity.department,
            MasterIdentity.email,
            MasterIdentity.username,
        )
        .join(MasterIdentity, AppAccountMapping.identity_id == MasterIdentity.id)
        .all()
    )

    stats = defaultdict(lambda: {
        "total": 0,
        "active": 0,
        "inactive": 0,
        "synced_ad": 0,
        "unsynced_ad": 0,
        "local": 0,
    })

    for row in mapping_rows:
        app_id = row.application_id
        is_active = row.is_active_in_app
        sync_status = row.last_sync_status
        is_exc = row.is_approved_exception
        exc_type = row.exception_type
        ad_active = row.is_active_in_ad
        ad_guid = row.ad_guid
        emp_id = row.employee_id
        email = (row.email or "").lower()

        s = stats[app_id]
        s["total"] += 1
        if is_active:
            s["active"] += 1
        else:
            s["inactive"] += 1

        is_corp_ad = bool(ad_guid or emp_id or "@windowasia.com" in email or row.department)
        is_local = (is_exc and exc_type == "LOCAL_ACCOUNT") or not is_corp_ad

        if is_local:
            s["local"] += 1
        elif sync_status == "IN_SYNC" and (is_active == ad_active):
            s["synced_ad"] += 1
        else:
            s["unsynced_ad"] += 1

    results = []
    for app in apps:
        s = stats[app.id]
        # For the primary Active Directory gateway app itself
        if app.app_code.lower() == "ad":
            # In AD spoke, active status is strictly MasterIdentity's is_active_in_ad
            ad_act = sum(1 for r in mapping_rows if r.application_id == app.id and r.is_active_in_ad)
            ad_inact = s["total"] - ad_act
            act_count = ad_act
            inact_count = ad_inact
            synced_count = s["total"] - s["local"]
            unsynced_count = 0
        else:
            act_count = s["active"]
            inact_count = s["inactive"]
            synced_count = s["synced_ad"]
            unsynced_count = s["unsynced_ad"]

        app_out = AppOut(
            id=app.id,
            app_code=app.app_code,
            app_name=app.app_name,
            connector_type=app.connector_type,
            base_url=app.base_url,
            rpa_adapter_name=app.rpa_adapter_name,
            is_active=app.is_active,
            health_status=app.health_status,
            latency_ms=app.latency_ms,
            last_health_check_at=app.last_health_check_at,
            last_sync_at=app.last_sync_at,
            client_id=app.client_id,
            redirect_uris=app.redirect_uris,
            portal_launch_url=getattr(app, "portal_launch_url", None),
            portal_color=getattr(app, "portal_color", None),
            portal_icon=getattr(app, "portal_icon", None),
            portal_logo_url=getattr(app, "portal_logo_url", None),
            sso_enabled=app.sso_enabled,
            spoke_sso_status=getattr(app, "spoke_sso_status", "UNKNOWN") or "UNKNOWN",
            spoke_framework_version=getattr(app, "spoke_framework_version", None),
            sap_company_db=app.sap_company_db,
            sap_username=app.sap_username,
            ad_allow_status_patch=app.ad_allow_status_patch,
            network_policy=getattr(app, "network_policy", "ANYWHERE") or "ANYWHERE",
            vpn_restriction_mode=getattr(app, "vpn_restriction_mode", "HIDE") or "HIDE",
            allowed_network_cidrs=getattr(app, "allowed_network_cidrs", None),
            idle_timeout_minutes=getattr(app, "idle_timeout_minutes", 30) or 30,
            total_linked_accounts=s["total"],
            active_accounts_count=act_count,
            inactive_accounts_count=inact_count,
            synced_ad_accounts_count=synced_count,
            unsynced_ad_accounts_count=unsynced_count,
            local_accounts_count=s["local"],
            created_at=app.created_at
        )
        results.append(app_out)
    return results

@router.post("", response_model=AppOut)
def register_application(
    data: AppCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_admin_write)
):
    """Register a new child application (REST API or RPA Worker)."""
    existing = db.query(ConnectedApplication).filter(ConnectedApplication.app_code == data.app_code).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"Application code '{data.app_code}' already exists.")

    clean_base_url = data.base_url.strip() if data.base_url else None
    if clean_base_url:
        try:
            clean_base_url = validate_outbound_service_url(clean_base_url, allow_mock=True)
        except ValueError as ve:
            raise HTTPException(status_code=400, detail=str(ve))

    try:
        clean_portal_color = validate_portal_color(data.portal_color)
        clean_portal_icon = validate_portal_icon(data.portal_icon)
        clean_portal_logo_url = validate_portal_logo_url(data.portal_logo_url)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))

    # Generate M2M API Key if not supplied
    api_key = data.api_key or f"sec_{data.app_code}_{secrets.token_hex(16)}"
    client_id = data.client_id or f"{data.app_code}-spoke-client"
    client_secret = data.client_secret or f"sec_{data.app_code}_oauth_{secrets.token_hex(12)}"
    idle_mins = data.idle_timeout_minutes if data.idle_timeout_minutes and data.idle_timeout_minutes > 0 else 30

    new_app = ConnectedApplication(
        app_code=data.app_code.lower().strip(),
        app_name=data.app_name.strip(),
        connector_type=data.connector_type,
        base_url=clean_base_url,
        api_key=api_key,
        client_id=client_id,
        client_secret=client_secret,
        redirect_uris=data.redirect_uris,
        portal_launch_url=data.portal_launch_url.strip() if data.portal_launch_url else None,
        portal_color=clean_portal_color,
        portal_icon=clean_portal_icon,
        portal_logo_url=clean_portal_logo_url,
        sso_enabled=data.sso_enabled,
        sap_company_db=data.sap_company_db.strip() if data.sap_company_db else None,
        sap_username=data.sap_username.strip() if data.sap_username else None,
        sap_password=data.sap_password.strip() if data.sap_password else None,
        rpa_adapter_name=data.rpa_adapter_name,
        ad_allow_status_patch=data.ad_allow_status_patch or False,
        network_policy=data.network_policy or "ANYWHERE",
        vpn_restriction_mode=data.vpn_restriction_mode or "HIDE",
        allowed_network_cidrs=data.allowed_network_cidrs.strip() if data.allowed_network_cidrs else None,
        idle_timeout_minutes=idle_mins,
        health_status="ONLINE" if data.connector_type in ["RPA_WORKER", "SSO_ONLY", "SSO_CLIENT", "CLIENT_MODE", "ON_PREM_SSO"] else "UNKNOWN",
        latency_ms=1 if data.connector_type in ["SSO_ONLY", "SSO_CLIENT", "CLIENT_MODE", "ON_PREM_SSO"] else None,
        spoke_sso_status="ACTIVE" if data.connector_type in ["SSO_ONLY", "SSO_CLIENT", "CLIENT_MODE", "ON_PREM_SSO"] else "UNKNOWN"
    )
    db.add(new_app)

    client_ip = get_client_ip(request)
    db.add(IamAuditLog(
        actor_username=current_admin.username,
        action_type="CREATE_APP",
        target_username=f"APP_{new_app.app_code.upper()}",
        affected_app_code=new_app.app_code,
        execution_mode=new_app.connector_type,
        ip_address=client_ip,
        reason=f"Registered child application '{new_app.app_name}' (Code: {new_app.app_code}, Idle: {idle_mins}m)",
        status="SUCCESS"
    ))

    db.commit()
    db.refresh(new_app)

    return AppOut(
        id=new_app.id,
        app_code=new_app.app_code,
        app_name=new_app.app_name,
        connector_type=new_app.connector_type,
        base_url=new_app.base_url,
        rpa_adapter_name=new_app.rpa_adapter_name,
        is_active=new_app.is_active,
        health_status=new_app.health_status,
        latency_ms=new_app.latency_ms,
        last_health_check_at=new_app.last_health_check_at,
        last_sync_at=new_app.last_sync_at,
        client_id=new_app.client_id,
        redirect_uris=new_app.redirect_uris,
        portal_launch_url=new_app.portal_launch_url,
        portal_color=new_app.portal_color,
        portal_icon=new_app.portal_icon,
        portal_logo_url=new_app.portal_logo_url,
        sso_enabled=new_app.sso_enabled,
        spoke_sso_status=getattr(new_app, "spoke_sso_status", "UNKNOWN") or "UNKNOWN",
        spoke_framework_version=getattr(new_app, "spoke_framework_version", None),
        sap_company_db=new_app.sap_company_db,
        sap_username=new_app.sap_username,
        ad_allow_status_patch=new_app.ad_allow_status_patch,
        network_policy=new_app.network_policy,
        vpn_restriction_mode=new_app.vpn_restriction_mode,
        allowed_network_cidrs=new_app.allowed_network_cidrs,
        idle_timeout_minutes=new_app.idle_timeout_minutes,
        total_linked_accounts=0,
        created_at=new_app.created_at
    )

@router.post("/sync-all", response_model=SyncAllResult)
async def sync_all_applications(
    request: Request,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_ops_write)
):
    """Trigger manual synchronization across all active connected applications simultaneously."""
    res = await execute_sync_all(
        db,
        actor_username=current_admin.username,
        client_ip=get_client_ip(request),
    )
    return res

@router.get("/sync-schedule", response_model=SyncScheduleOut)
def get_automated_sync_schedule(
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_system_admin)
):
    """Get the current automated daily synchronization schedule and status."""
    return get_sync_schedule(db)

@router.put("/sync-schedule", response_model=SyncScheduleOut)
def update_automated_sync_schedule(
    data: SyncScheduleUpdate,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_admin_write)
):
    """Update automated daily synchronization schedule (enabled flag and HH:MM time)."""
    return update_sync_schedule(db, data.model_dump(exclude_unset=True))


@router.get("/ad-cluster/config")
def get_ad_cluster_config_endpoint(
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_system_admin)
):
    """Retrieve Redundant Multi-Server / Multi-VPN Active Directory Gateway cluster configuration."""
    from app.connectors.ad_proxy import get_ad_gateway_cluster_config
    return get_ad_gateway_cluster_config(db)


@router.put("/ad-cluster/config")
def update_ad_cluster_config_endpoint(
    request: Request,
    payload: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_admin_write)
):
    """Update Redundant AD Gateway cluster servers, priorities, Base DN, and PATCH guardrail."""
    from app.connectors.ad_proxy import save_ad_gateway_cluster_config
    if isinstance(payload.get("servers"), list):
        for srv in payload["servers"]:
            if isinstance(srv, dict) and srv.get("url"):
                try:
                    srv["url"] = validate_outbound_service_url(str(srv["url"]), allow_mock=True)
                except ValueError as ve:
                    raise HTTPException(status_code=400, detail=str(ve))
    try:
        cfg = save_ad_gateway_cluster_config(db, payload, updated_by=current_admin.username)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err))

    db.add(IamAuditLog(
        actor_username=current_admin.username,
        action_type="UPDATE_AD_CLUSTER",
        target_username="AD_GATEWAY_CLUSTER",
        affected_app_code="AD",
        execution_mode="SYSTEM_SETTING",
        ip_address=get_client_ip(request),
        reason=f"อัปเดตการตั้งค่า AD Gateway Cluster ({len(cfg.get('servers', []))} servers, Allow PATCH={cfg.get('allow_status_patch')})",
        status="SUCCESS"
    ))
    db.commit()
    return {
        "status": "SUCCESS",
        "message": "บันทึกการตั้งค่า AD Gateway Cluster สำเร็จ",
        "config": cfg
    }


@router.post("/ad-cluster/ping")
async def ping_ad_cluster_endpoint(
    payload: Optional[Dict[str, Any]] = Body(default=None),
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_ops_write)
):
    """Concurrently test reachability and latency of all AD Gateway servers in the cluster."""
    from app.connectors.ad_proxy import get_ad_gateway_cluster_config, ping_ad_gateway_server

    ad_app = db.query(ConnectedApplication).filter(func.lower(ConnectedApplication.app_code) == "ad").first()
    api_key = ad_app.api_key if ad_app else None
    secret_key = ad_app.client_secret if ad_app else None
    origin_ip = ad_app.sap_company_db if ad_app else None

    if payload and isinstance(payload.get("servers"), list) and len(payload["servers"]) > 0:
        servers = payload["servers"]
    else:
        servers = get_ad_gateway_cluster_config(db).get("servers", [])

    results = await asyncio.gather(*[
        ping_ad_gateway_server(srv, api_key=api_key, secret_key=secret_key, origin_ip=origin_ip)
        for srv in servers
    ])
    online_count = sum(1 for r in results if r.get("is_online"))
    return {
        "results": list(results),
        "online_count": online_count,
        "total_count": len(results)
    }


@router.get("/{app_id}/credentials", response_model=AppCredentialOut)
def get_application_credentials(
    app_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_admin_write)
):
    """Retrieve M2M API credentials, OIDC client keys, and headers configuration for an application."""
    app = db.query(ConnectedApplication).filter(ConnectedApplication.id == app_id).first()
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")

    db.add(IamAuditLog(
        actor_username=current_admin.username,
        action_type="VIEW_APP_CREDENTIALS",
        target_username=f"APP_{app.app_code.upper()}",
        affected_app_code=app.app_code,
        execution_mode="SECURITY_AUDIT",
        ip_address=get_client_ip(request),
        reason=f"ผู้ดูแลระบบเปิดดูคีย์เชื่อมต่อ (M2M / OIDC Credentials) ของระบบ '{app.app_name}'",
        status="SUCCESS",
    ))
    db.commit()

    return AppCredentialOut(
        id=app.id,
        app_code=app.app_code,
        app_name=app.app_name,
        connector_type=app.connector_type,
        base_url=app.base_url,
        api_key=app.api_key,
        header_name="X-Management-API-Key",
        client_id=app.client_id,
        client_secret=app.client_secret,
        redirect_uris=app.redirect_uris,
        portal_launch_url=getattr(app, "portal_launch_url", None),
        portal_color=getattr(app, "portal_color", None),
        portal_icon=getattr(app, "portal_icon", None),
        portal_logo_url=getattr(app, "portal_logo_url", None),
        sso_enabled=app.sso_enabled,
        sap_company_db=app.sap_company_db,
        sap_username=app.sap_username,
        sap_password=app.sap_password,
        network_policy=getattr(app, "network_policy", "ANYWHERE") or "ANYWHERE",
        vpn_restriction_mode=getattr(app, "vpn_restriction_mode", "HIDE") or "HIDE",
        allowed_network_cidrs=getattr(app, "allowed_network_cidrs", None),
        idle_timeout_minutes=getattr(app, "idle_timeout_minutes", 30) or 30
    )

@router.patch("/{app_id}", response_model=AppOut)
def update_application(
    app_id: int,
    data: AppUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_admin_write)
):
    """Update application details, connection URL, OIDC configuration, or M2M API Secret Key."""
    from app.models.audit import IamAuditLog

    app = db.query(ConnectedApplication).filter(ConnectedApplication.id == app_id).first()
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")

    if data.app_name is not None:
        app.app_name = data.app_name.strip()
    if data.connector_type is not None:
        app.connector_type = data.connector_type
        if data.connector_type in ["SSO_ONLY", "SSO_CLIENT", "CLIENT_MODE", "ON_PREM_SSO"]:
            app.health_status = "ONLINE"
            app.latency_ms = 1
            app.spoke_sso_status = "ACTIVE"
    if data.base_url is not None:
        raw_url = data.base_url.strip()
        if raw_url:
            try:
                app.base_url = validate_outbound_service_url(raw_url, allow_mock=True)
            except ValueError as ve:
                raise HTTPException(status_code=400, detail=str(ve))
        else:
            app.base_url = None
    if data.api_key is not None:
        app.api_key = data.api_key.strip() or None
    if data.client_id is not None:
        app.client_id = data.client_id.strip() or None
    if data.client_secret is not None:
        app.client_secret = data.client_secret.strip() or None
    if data.redirect_uris is not None:
        app.redirect_uris = data.redirect_uris.strip() or None
    if data.portal_launch_url is not None:
        app.portal_launch_url = data.portal_launch_url.strip() or None
    try:
        if "portal_color" in data.model_fields_set:
            app.portal_color = validate_portal_color(data.portal_color)
        if "portal_icon" in data.model_fields_set:
            app.portal_icon = validate_portal_icon(data.portal_icon)
        if "portal_logo_url" in data.model_fields_set:
            app.portal_logo_url = validate_portal_logo_url(data.portal_logo_url)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    if data.sso_enabled is not None:
        app.sso_enabled = data.sso_enabled
    if data.rpa_adapter_name is not None:
        app.rpa_adapter_name = data.rpa_adapter_name
    if data.is_active is not None:
        app.is_active = data.is_active
    if data.sap_company_db is not None:
        app.sap_company_db = data.sap_company_db.strip() or None
    if data.sap_username is not None:
        app.sap_username = data.sap_username.strip() or None
    if data.sap_password is not None:
        app.sap_password = data.sap_password.strip() or None
    if data.ad_allow_status_patch is not None:
        app.ad_allow_status_patch = data.ad_allow_status_patch
    if data.network_policy is not None:
        app.network_policy = data.network_policy
    if data.vpn_restriction_mode is not None:
        app.vpn_restriction_mode = data.vpn_restriction_mode
    if data.allowed_network_cidrs is not None:
        app.allowed_network_cidrs = data.allowed_network_cidrs.strip() or None
    if data.idle_timeout_minutes is not None:
        app.idle_timeout_minutes = max(1, data.idle_timeout_minutes)

    client_ip = get_client_ip(request)
    db.add(IamAuditLog(
        actor_username=current_admin.username,
        action_type="UPDATE_APP",
        target_username=f"APP_{app.app_code.upper()}",
        affected_app_code=app.app_code,
        execution_mode=app.connector_type,
        ip_address=client_ip,
        reason=f"Updated application configuration for {app.app_name} (Idle Timeout: {app.idle_timeout_minutes}m)",
        status="SUCCESS"
    ))

    db.commit()
    db.refresh(app)

    total_accounts = db.query(AppAccountMapping).filter(AppAccountMapping.application_id == app.id).count()
    return AppOut(
        id=app.id,
        app_code=app.app_code,
        app_name=app.app_name,
        connector_type=app.connector_type,
        base_url=app.base_url,
        rpa_adapter_name=app.rpa_adapter_name,
        is_active=app.is_active,
        health_status=app.health_status,
        latency_ms=app.latency_ms,
        last_health_check_at=app.last_health_check_at,
        last_sync_at=app.last_sync_at,
        client_id=app.client_id,
        redirect_uris=app.redirect_uris,
        portal_launch_url=app.portal_launch_url,
        portal_color=getattr(app, "portal_color", None),
        portal_icon=getattr(app, "portal_icon", None),
        portal_logo_url=getattr(app, "portal_logo_url", None),
        sso_enabled=app.sso_enabled,
        spoke_sso_status=getattr(app, "spoke_sso_status", "UNKNOWN") or "UNKNOWN",
        spoke_framework_version=getattr(app, "spoke_framework_version", None),
        sap_company_db=app.sap_company_db,
        sap_username=app.sap_username,
        ad_allow_status_patch=app.ad_allow_status_patch,
        network_policy=getattr(app, "network_policy", "ANYWHERE") or "ANYWHERE",
        vpn_restriction_mode=getattr(app, "vpn_restriction_mode", "HIDE") or "HIDE",
        allowed_network_cidrs=getattr(app, "allowed_network_cidrs", None),
        idle_timeout_minutes=getattr(app, "idle_timeout_minutes", 30) or 30,
        total_linked_accounts=total_accounts,
        created_at=app.created_at
    )


@router.post("/{app_id}/ping", response_model=PingResult)
async def ping_application(
    app_id: int,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_ops_write)
):
    """Perform diagnostic health check and measure latency of connected application."""
    app = db.query(ConnectedApplication).filter(ConnectedApplication.id == app_id).first()
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")

    connector = get_connector_for_app(app)
    health = await connector.health_check()

    # Update database record
    app.health_status = "ONLINE" if health.is_online else "OFFLINE"
    app.latency_ms = health.latency_ms
    app.last_health_check_at = datetime.now(timezone.utc)
    if health.spoke_sso_active is not None:
        app.spoke_sso_status = "ACTIVE" if health.spoke_sso_active else "DISABLED"
    elif not health.is_online:
        # Preserve ACTIVE / existing SSO status on transient M2M ping failure unless explicitly reported disabled
        if getattr(app, "spoke_sso_status", None) not in ("ACTIVE", "DISABLED"):
            app.spoke_sso_status = "UNKNOWN"
    if getattr(health, "spoke_framework_version", None):
        clean_fw = str(health.spoke_framework_version).strip().lstrip("vV").strip()[:50]
        if clean_fw:
            app.spoke_framework_version = clean_fw
    db.commit()

    return PingResult(
        app_code=app.app_code,
        status="ONLINE" if health.is_online else "OFFLINE",
        latency_ms=health.latency_ms,
        message=health.message,
        spoke_sso_status=getattr(app, "spoke_sso_status", "UNKNOWN") or "UNKNOWN",
        spoke_framework_version=getattr(app, "spoke_framework_version", None),
    )

@router.get("/{app_id}/inventory")
async def get_application_inventory(
    app_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin)
):
    """Fetch live account inventory directly from target spoke application or local mapping for agent spokes."""
    app = db.query(ConnectedApplication).filter(ConnectedApplication.id == app_id).first()
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")

    if app.connector_type == "SSO_ONLY":
        from app.models.identity import MasterIdentity

        mappings = (
            db.query(AppAccountMapping, MasterIdentity)
            .outerjoin(MasterIdentity, AppAccountMapping.identity_id == MasterIdentity.id)
            .filter(AppAccountMapping.application_id == app.id)
            .order_by(AppAccountMapping.app_username.asc())
            .all()
        )

        account_list = []
        for m, ident in mappings:
            full_name = ident.full_name if ident and ident.full_name else m.app_username
            email = ident.email if ident and ident.email else None
            dept = ident.department if ident and ident.department else None
            account_list.append({
                "username": m.app_username,
                "full_name": full_name,
                "email": email,
                "group_name": m.app_group_name or dept or "User",
                "is_active": m.is_active_in_app,
                "last_sync_status": m.last_sync_status,
                "last_login_at": m.last_app_login_at.isoformat() if m.last_app_login_at else None,
                "source": "AGENT_MAPPING"
            })

        formatted_sync_time = (
            app.last_sync_at.strftime("%d/%m/%Y %H:%M")
            if app.last_sync_at
            else "ยังไม่เคยซิงก์"
        )
        return {
            "application_name": app.app_name,
            "total_accounts": len(account_list),
            "active_accounts": sum(1 for a in account_list if a["is_active"]),
            "accounts": account_list,
            "mode": "SSO_CLIENT_ONLY",
            "is_agent_mode": True,
            "last_sync_at": app.last_sync_at.isoformat() if app.last_sync_at else None,
            "notice": f"ระบบนี้เชื่อมต่อด้วย Outbound Agent (Mode C) — แสดงรายชื่อบัญชีปัจจุบันที่บันทึกไว้ในระบบ ({len(account_list)} บัญชี) ซิงก์ล่าสุดเมื่อ {formatted_sync_time}"
        }

    connector = get_connector_for_app(app)
    try:
        data = await connector.sync_inventory()
        raw_accounts = list(data.get("accounts", []))
        fw_ver = data.get("framework_version") or data.get("spec_version") or data.get("ciam_framework_version")
        try:
            pushed = await push_pending_provisions_to_spoke(
                app, raw_accounts, db, actor_username=current_admin.username
            )
            if pushed > 0:
                data["accounts"] = raw_accounts
                data["total_accounts"] = len(raw_accounts)
            if raw_accounts:
                _persist_inventory(
                    app,
                    raw_accounts,
                    db,
                    actor_username=current_admin.username,
                    framework_version=fw_ver,
                    client_ip=get_client_ip(request),
                )
            elif fw_ver and str(fw_ver).strip():
                clean_fw = str(fw_ver).strip().lstrip("vV").strip()[:50]
                if clean_fw:
                    app.spoke_framework_version = clean_fw
                    db.commit()
        except AdMassDisableBlockedError as guard_err:
            data["notice"] = f"⚠️ {guard_err.message}"
        except Exception as pe:
            logger.warning("Auto-persist inventory failed during inspection of %s: %s", app.app_code, pe)
            db.rollback()
        return data
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to fetch inventory from {app.app_code}: {str(exc)}")


@router.post("/{app_id}/sync")
async def sync_application_inventory(
    app_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_ops_write)
):
    """
    Synchronize account inventory from spoke system into Central IAM database
    using the unified sync pipeline (identical to scheduled 04:00 AM sync).
    """
    app = db.query(ConnectedApplication).filter(ConnectedApplication.id == app_id).first()
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")

    client_ip = get_client_ip(request)
    try:
        res = await sync_single_application(
            app,
            db,
            actor_username=current_admin.username,
            client_ip=client_ip,
        )
        return res
    except AdMassDisableBlockedError as guard_err:
        raise HTTPException(status_code=409, detail=guard_err.message)
    except Exception as exc:
        db.rollback()
        err_msg = str(exc)
        if "403" in err_msg and "Origin IP" in err_msg:
            raise HTTPException(
                status_code=502,
                detail=f"Sync failed: เซิร์ฟเวอร์ {app.app_code.upper()} ปฏิเสธการเชื่อมต่อ (IP Whitelist): {err_msg}"
            )
        if "SQL" in err_msg or "OperationalError" in err_msg:
            logger.exception("Sync database operation failed for %s (%s): %s", app.app_code, app.id, exc)
            raise HTTPException(
                status_code=500,
                detail=f"ข้อผิดพลาดขณะบันทึกข้อมูลซิงก์ ({app.app_code}): {err_msg}"
            )
        raise HTTPException(status_code=502, detail=f"Sync failed: {err_msg}")

@router.delete("/{app_id}")
def delete_application(
    app_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_admin_write)
):
    """Decommission and remove a connected application from Central IAM."""
    from app.models.audit import IamAuditLog

    app = db.query(ConnectedApplication).filter(ConnectedApplication.id == app_id).first()
    if not app:
        raise HTTPException(status_code=404, detail="Application not found")

    app_code = app.app_code
    app_name = app.app_name

    # Count linked accounts
    total_mappings = db.query(AppAccountMapping).filter(AppAccountMapping.application_id == app.id).count()

    # Remove linked accounts
    db.query(AppAccountMapping).filter(AppAccountMapping.application_id == app.id).delete(synchronize_session=False)

    # Delete application record
    db.delete(app)

    client_ip = get_client_ip(request)
    db.add(IamAuditLog(
        actor_username=current_admin.username,
        action_type="DELETE_APP",
        target_username=f"APP_{app_code.upper()}",
        affected_app_code=app_code,
        execution_mode="REST_API",
        ip_address=client_ip,
        reason=f"Decommissioned application '{app_name}' ({app_code.upper()}) - Removed {total_mappings} linked accounts",
        status="SUCCESS"
    ))

    db.commit()

    return {
        "success": True,
        "message": f"ลบระบบ '{app_name}' ({app_code.upper()}) เรียบร้อยแล้ว (ยกเลิกการผูกบัญชี {total_mappings} รายการ)",
        "deleted_app_code": app_code,
        "removed_mappings": total_mappings
    }


@router.get("/spec/download")
@router.get("/api/v1/applications/spec/download")
def download_spoke_spec(
    current_admin: AdminUser = Depends(get_current_admin),
):
    """Download Spoke Enterprise Integration Specification markdown document for developers."""
    app_dir = os.path.dirname(os.path.abspath(__file__))
    possible_paths = [
        "/app/SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md",
        os.path.abspath(os.path.join(app_dir, "..", "..", "..", "SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md")),
        os.path.abspath(os.path.join(app_dir, "..", "..", "..", "..", "SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md")),
        os.path.join(os.getcwd(), "SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md"),
        os.path.join(os.getcwd(), "backend", "SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md"),
        "/var/www/Ciam/SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md",
        "/var/www/Ciam/backend/SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md",
    ]
    for p in possible_paths:
        if os.path.exists(p) and os.path.isfile(p):
            import re
            version_str = "v2.20.0"
            try:
                with open(p, "r", encoding="utf-8") as f:
                    header_sample = f.read(600)
                    m = re.search(r"\*\*Current Version:\*\*\s*([^\s\(]+)", header_sample)
                    if m:
                        v = m.group(1).strip()
                        version_str = f"v{v}" if not v.startswith("v") else v
            except Exception:
                pass
            return FileResponse(
                path=p,
                media_type="text/markdown; charset=utf-8",
                filename=f"CIAM_SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION_{version_str}.md"
            )
    raise HTTPException(status_code=404, detail="Specification file not found.")

