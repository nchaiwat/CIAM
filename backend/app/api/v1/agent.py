from datetime import datetime, timezone
import secrets
import logging
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Header, status, Request
from pydantic import BaseModel
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.application import ConnectedApplication, SpokePendingCommand
from app.models.mapping import AppAccountMapping
from app.models.identity import MasterIdentity
from app.models.audit import IamAuditLog
from app.schemas.application import CURRENT_SPOKE_FRAMEWORK_VERSION
from app.schemas.audit import SpokeLogEventIn
from app.api.v1.audit_logs import MAX_SPOKE_LOG_BATCH, ingest_spoke_logs_for_app
from app.services.network_service import get_client_ip

logger = logging.getLogger("ciam.agent")
router = APIRouter(prefix="/agent", tags=["On-Premise Spoke Agent"])

class CommandResultItem(BaseModel):
    command_id: str
    action: str
    username: str
    status: str  # 'COMPLETED', 'FAILED'
    message: Optional[str] = None

class HeartbeatAccountItem(BaseModel):
    username: str
    full_name: Optional[str] = None
    email: Optional[str] = None
    department: Optional[str] = None
    role: Optional[str] = None
    use_ad_auth: Optional[bool] = True
    is_active: Optional[bool] = True

class AgentHeartbeatRequest(BaseModel):
    app_code: str
    status: Optional[str] = "HEALTHY"
    app_version: Optional[str] = None
    framework_version: Optional[str] = None
    spec_version: Optional[str] = None
    sync_type: Optional[str] = "HEARTBEAT"  # 'HEARTBEAT', 'FULL_SYNC'
    command_results: Optional[List[CommandResultItem]] = None
    accounts: Optional[List[HeartbeatAccountItem]] = None
    logs: Optional[List[SpokeLogEventIn]] = None

class AssignedAccountItem(BaseModel):
    username: str
    full_name: Optional[str] = None
    email: Optional[str] = None
    department: Optional[str] = None
    role: Optional[str] = "Viewer"
    use_ad_auth: bool = True
    is_active: bool = True

class PendingCommandItem(BaseModel):
    command_id: str
    action: str  # 'DISABLE_USER', 'ENABLE_USER', 'PROVISION_USER', 'REQUEST_FULL_SYNC'
    username: str
    reason: Optional[str] = None
    issued_at: str

class AgentHeartbeatResponse(BaseModel):
    status: str
    app_code: str
    server_time: str
    next_heartbeat_seconds: int = 120
    latest_framework_version: str = CURRENT_SPOKE_FRAMEWORK_VERSION
    detected_framework_version: Optional[str] = None
    pending_commands: List[PendingCommandItem] = []
    assigned_accounts: Optional[List[AssignedAccountItem]] = None
    ingested_logs_count: int = 0
    message: Optional[str] = None

@router.post("/heartbeat", response_model=AgentHeartbeatResponse)
def handle_agent_heartbeat(
    payload: AgentHeartbeatRequest,
    request: Request,
    x_spoke_client_id: Optional[str] = Header(None, alias="X-Spoke-Client-ID"),
    x_spoke_api_key: Optional[str] = Header(None, alias="X-Spoke-API-Key"),
    db: Session = Depends(get_db)
):
    """
    Mode C: Outbound Agent Heartbeat & Command Queue Endpoint.
    
    Target on-premise applications periodically send an outbound HTTPS POST here to:
    1. Check in (heartbeat) to maintain 'ONLINE' status without requiring inbound ports.
    2. Synchronize their account directory (when sync_type == 'FULL_SYNC').
    3. Return execution results of previously received commands.
    4. Fetch any pending management commands (e.g., DISABLE_USER from 1-Click Offboarding).
    """
    candidate_code = payload.app_code.strip().lower()
    client_ip = get_client_ip(request)
    
    # 1. Authenticate spoke application
    app = None
    if x_spoke_client_id:
        app = db.query(ConnectedApplication).filter(
            (ConnectedApplication.client_id == x_spoke_client_id) |
            (ConnectedApplication.app_code == candidate_code)
        ).first()
    else:
        app = db.query(ConnectedApplication).filter(ConnectedApplication.app_code == candidate_code).first()

    if not app:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Spoke application with code '{payload.app_code}' is not registered in Central IAM."
        )

    # Verify M2M credentials if provided on registered app
    expected_api_key = app.api_key or app.client_secret
    if expected_api_key and x_spoke_api_key:
        if x_spoke_api_key.strip() != expected_api_key.strip():
            logger.warning("Spoke agent %s auth failed: invalid API key", candidate_code)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid X-Spoke-API-Key for this application."
            )

    now = datetime.now(timezone.utc)

    # 2. Update Heartbeat & Health Status
    app.health_status = "ONLINE"
    app.latency_ms = 1
    app.last_health_check_at = now
    app.spoke_sso_status = "ACTIVE"
    raw_fw = payload.framework_version or payload.spec_version
    if raw_fw and str(raw_fw).strip():
        clean_fw = str(raw_fw).strip().lstrip("vV").strip()[:50]
        if clean_fw:
            app.spoke_framework_version = clean_fw

    # 3. Process execution results of previous commands
    if payload.command_results:
        for res in payload.command_results:
            cmd = db.query(SpokePendingCommand).filter(
                SpokePendingCommand.command_id == res.command_id
            ).first()
            if cmd:
                cmd.status = res.status.upper()
                cmd.executed_at = now
                cmd.result_message = res.message
                db.add(IamAuditLog(
                    actor_username=f"AGENT:{app.app_code.upper()}",
                    action_type=f"AGENT_CMD_{cmd.action}",
                    target_username=cmd.username,
                    affected_app_code=app.app_code,
                    execution_mode="OUTBOUND_AGENT",
                    ip_address=client_ip,
                    reason=f"Executed command {cmd.command_id}: {res.message or res.status}",
                    status="SUCCESS" if res.status.upper() == "COMPLETED" else "FAILED"
                ))
        db.flush()

    # 4. Process Directory Push (Full Sync)
    if payload.accounts is not None and len(payload.accounts) > 0:
        live_usernames = {
            acc.username.strip().lower()
            for acc in payload.accounts
            if acc.username and acc.username.strip()
        }
        synced_count = 0
        for acc in payload.accounts:
            username_clean = acc.username.strip()
            # Match master identity or create local spoke identity
            ident = db.query(MasterIdentity).filter(MasterIdentity.username.ilike(username_clean)).first()
            if not ident:
                ident = MasterIdentity(
                    username=username_clean,
                    full_name=acc.full_name or username_clean,
                    email=acc.email or None,
                    department=acc.department or None,
                    is_active_in_ad=False,  # Spoke apps cannot declare AD status; AD Gateway is source of truth
                    created_at=now
                )
                db.add(ident)
                db.flush()

            # Find existing mapping strictly by app_username first; fallback to identity_id
            # only for non-live/placeholder mappings not present in this batch.
            mapping = db.query(AppAccountMapping).filter(
                AppAccountMapping.application_id == app.id,
                func.lower(AppAccountMapping.app_username) == username_clean.lower()
            ).first()
            if not mapping:
                ident_mappings = db.query(AppAccountMapping).filter(
                    AppAccountMapping.application_id == app.id,
                    AppAccountMapping.identity_id == ident.id
                ).all()
                reusable = [
                    m for m in ident_mappings
                    if (m.app_username or "").strip().lower() not in live_usernames
                ]
                mapping = reusable[0] if reusable else None

            if not mapping:
                act_str = "เปิดใช้งาน" if (acc.is_active if acc.is_active is not None else True) else "ระงับสิทธิ์"
                mapping = AppAccountMapping(
                    identity_id=ident.id,
                    application_id=app.id,
                    app_username=username_clean,
                    app_group_name=acc.role or "User",
                    is_active_in_app=acc.is_active if acc.is_active is not None else True,
                    status_origin="SPOKE_APP",
                    status_updated_at=now,
                    status_reason=f"ตรวจพบบัญชีครั้งแรกจาก {app.app_name} ({act_str})",
                    last_sync_status="IN_SYNC"
                )
                db.add(mapping)
                db.flush()
            else:
                # Detect Spoke-Initiated Status Changes (Two-Way Bi-directional Sync)
                if acc.is_active is not None and acc.is_active != mapping.is_active_in_app:
                    old_status = mapping.is_active_in_app
                    mapping.is_active_in_app = acc.is_active
                    mapping.status_origin = "SPOKE_APP"
                    mapping.status_updated_at = now
                    act_str = "เปิดใช้งาน" if acc.is_active else "ระงับสิทธิ์"
                    mapping.status_reason = f"{act_str}โดย {app.app_name} (Heartbeat Sync)"
                    
                    db.add(IamAuditLog(
                        actor_username=f"AGENT:{app.app_code.upper()}",
                        action_type="SPOKE_STATUS_CHANGED",
                        target_username=username_clean,
                        affected_app_code=app.app_code,
                        previous_status="ACTIVE" if old_status else "DISABLED",
                        new_status="ACTIVE" if acc.is_active else "DISABLED",
                        execution_mode="OUTBOUND_AGENT",
                        ip_address=client_ip,
                        reason=f"ระบบลูก {app.app_name} ปรับสถานะเป็น {'เปิดใช้งาน' if acc.is_active else 'ระงับสิทธิ์'} ผ่าน Heartbeat",
                        status="SUCCESS"
                    ))

                mapping.identity_id = ident.id
                mapping.app_username = username_clean
                mapping.app_group_name = acc.role or mapping.app_group_name
                mapping.last_sync_status = "IN_SYNC"

            # Prune redundant non-live duplicate mappings for this identity and application
            redundant_mappings = db.query(AppAccountMapping).filter(
                AppAccountMapping.application_id == app.id,
                AppAccountMapping.identity_id == ident.id,
                AppAccountMapping.id != mapping.id
            ).all()
            for r in redundant_mappings:
                if (r.app_username or "").strip().lower() not in live_usernames:
                    db.delete(r)

            synced_count += 1

        # -------------------------------------------------------------------------
        # [เพิ่มใหม่] Prune Stale Mappings for Mode C Full Sync (เหมือนใน scheduler.py)
        # -------------------------------------------------------------------------
        if live_usernames:
            stale_mappings = (
                db.query(AppAccountMapping)
                .filter(
                    AppAccountMapping.application_id == app.id,
                    ~func.trim(func.lower(AppAccountMapping.app_username)).in_(live_usernames)
                )
                .all()
            )
            for stale in stale_mappings:
                # 🛡️ Protection against disappearing accounts (ตามสเปกหมวด D.6.3):
                # หากเป็นบัญชีที่สั่งสร้างจาก CIAM หรือยังมีสถานะ Active อยู่ ให้คงไว้เป็น PENDING_PROVISION
                if getattr(stale, "status_origin", None) == "CIAM_ADMIN" or stale.is_active_in_app:
                    logger.info("Agent Full Sync: User '%s' missing from %s; keeping as PENDING_PROVISION", stale.app_username, app.app_code)
                    stale.last_sync_status = "PENDING_PROVISION"
                    stale.status_reason = f"ยังไม่พบบัญชีใน {app.app_name} (รอการสร้างหรือเข้าใช้งานครั้งแรก)"
                else:
                    # ✅ หากเป็นบัญชีที่ถูกปิดใช้งาน (Inactive) แล้ว และถูกลบออกจากระบบลูกแล้วจริง ให้ลบ Mapping ออกจาก CIAM ทันที
                    logger.info("Agent Full Sync: Pruning deleted inactive account '%s' from %s", stale.app_username, app.app_code)
                    db.delete(stale)
            db.flush()
            # กวาด MasterIdentity ที่ไม่มีระบบใดใช้งานแล้ว (Orphan Identity Cleanup)
            from app.services.scheduler import cleanup_orphan_identities
            cleanup_orphan_identities(db)
        # -------------------------------------------------------------------------

        app.total_linked_accounts = db.query(AppAccountMapping).filter(
            AppAccountMapping.application_id == app.id
        ).count()
        app.last_sync_at = now
        logger.info("Spoke agent %s pushed directory sync: %d accounts", app.app_code, synced_count)

    # 5. Two-Way Directory Reconciliation (Mode C Two-Way Sync)
    assigned_accounts_list: Optional[List[AssignedAccountItem]] = None
    outgoing_cmds: List[PendingCommandItem] = []
    dispatched_cmd_keys = set()

    if payload.accounts is not None:
        assigned_accounts_list = []
        # Query all active mapped accounts on CIAM for this app (including AD users, approved Local Accounts, and CIAM_ADMIN assignments)
        ciam_mappings = (
            db.query(AppAccountMapping, MasterIdentity)
            .join(MasterIdentity, AppAccountMapping.identity_id == MasterIdentity.id)
            .filter(
                AppAccountMapping.application_id == app.id,
                AppAccountMapping.is_active_in_app == True,
                or_(
                    MasterIdentity.is_active_in_ad == True,
                    MasterIdentity.is_approved_exception == True,
                    AppAccountMapping.status_origin == "CIAM_ADMIN",
                ),
            )
            .all()
        )

        spoke_map = {acc.username.strip().lower(): acc for acc in payload.accounts}

        for mapping, ident in ciam_mappings:
            target_uname = (mapping.app_username or ident.username).strip()
            assigned_accounts_list.append(AssignedAccountItem(
                username=target_uname,
                full_name=ident.full_name or target_uname,
                email=ident.email,
                department=ident.department,
                role=mapping.app_group_name or "Viewer",
                use_ad_auth=bool(ident.is_active_in_ad),
                is_active=True
            ))

            if target_uname.lower() in spoke_map:
                if mapping.last_sync_status == "PENDING_PROVISION":
                    mapping.last_sync_status = (
                        "APPROVED_EXCEPTION"
                        if (mapping.is_approved_exception or ident.is_approved_exception)
                        else "IN_SYNC"
                    )
            else:
                # If CIAM has assigned an account that Spoke does not have, issue PROVISION_USER
                existing_pending = (
                    db.query(SpokePendingCommand)
                    .filter(
                        SpokePendingCommand.app_code == app.app_code,
                        SpokePendingCommand.action == "PROVISION_USER",
                        func.lower(SpokePendingCommand.username) == target_uname.lower(),
                        SpokePendingCommand.status == "PENDING",
                    )
                    .first()
                )
                if existing_pending:
                    cmd_id = existing_pending.command_id
                    existing_pending.status = "SENT"
                    issued_at_str = (
                        existing_pending.created_at.isoformat()
                        if existing_pending.created_at
                        else now.isoformat()
                    )
                else:
                    cmd_id = f"cmd_prov_{secrets.token_hex(4)}"
                    issued_at_str = now.isoformat()
                    db.add(SpokePendingCommand(
                        command_id=cmd_id,
                        app_code=app.app_code,
                        action="PROVISION_USER",
                        username=target_uname,
                        reason=f"Auto-Reconciliation: Account assigned on Central IAM for {app.app_name}",
                        status="SENT",
                        created_at=now
                    ))

                outgoing_cmds.append(PendingCommandItem(
                    command_id=cmd_id,
                    action="PROVISION_USER",
                    username=target_uname,
                    reason=f"Auto-Reconciliation: Account assigned on Central IAM for {app.app_name}",
                    issued_at=issued_at_str
                ))
                dispatched_cmd_keys.add(("PROVISION_USER", target_uname.lower()))

    # 6. Retrieve Pending Commands from DB queue
    pending_db_cmds = db.query(SpokePendingCommand).filter(
        SpokePendingCommand.app_code == app.app_code,
        SpokePendingCommand.status == "PENDING"
    ).order_by(SpokePendingCommand.created_at.asc()).limit(10).all()

    for cmd in pending_db_cmds:
        if (cmd.action, cmd.username.lower()) not in dispatched_cmd_keys:
            outgoing_cmds.append(PendingCommandItem(
                command_id=cmd.command_id,
                action=cmd.action,
                username=cmd.username,
                reason=cmd.reason,
                issued_at=cmd.created_at.isoformat()
            ))
            cmd.status = "SENT"

    ingested_logs_count = 0
    if payload.logs:
        batch = payload.logs[:MAX_SPOKE_LOG_BATCH]
        accepted_cnt, _, _, _ = ingest_spoke_logs_for_app(
            db=db,
            app=app,
            events=batch,
            default_ip=client_ip,
            execution_mode="OUTBOUND_AGENT",
        )
        ingested_logs_count = accepted_cnt

    db.commit()

    return AgentHeartbeatResponse(
        status="ACKNOWLEDGED",
        app_code=app.app_code,
        server_time=now.isoformat(),
        next_heartbeat_seconds=120,
        latest_framework_version=CURRENT_SPOKE_FRAMEWORK_VERSION,
        detected_framework_version=getattr(app, "spoke_framework_version", None),
        pending_commands=outgoing_cmds,
        assigned_accounts=assigned_accounts_list,
        ingested_logs_count=ingested_logs_count,
        message=f"Heartbeat received for {app.app_name}. {len(outgoing_cmds)} pending command(s) dispatched."
    )
