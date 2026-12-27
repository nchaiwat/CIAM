import logging
import re
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin, require_system_admin
from app.core.bot_defense import auth_rate_limiter
from app.core.database import get_db
from app.core.security import get_public_base_url
from app.models.audit import IamAuditLog
from app.models.user import AdminUser
from app.schemas.file_share import (
    FileShareAgentSyncRequest,
    FileShareAgentSyncResponse,
    FileShareChangeListOut,
    FileShareConfigOut,
    FileShareConfigUpdate,
    FileShareFolderNodeOut,
    FileShareKeyRotateResponse,
    FileSharePermissionListOut,
    FileSharePermissionOut,
    FileShareSummaryOut,
    FileShareSyncRunOut,
)
from app.services.file_share_service import (
    FileShareEmptySyncBlockedError,
    build_file_share_export_csv,
    build_file_share_export_xlsx,
    get_file_share_config,
    get_file_share_folder_tree,
    get_file_share_summary,
    get_user_file_share_access,
    ingest_file_share_snapshot,
    list_file_share_runs,
    query_file_share_changes,
    query_file_share_permissions,
    render_powershell_agent_script,
    rotate_file_share_api_key,
    save_file_share_config,
    verify_file_share_api_key,
)
from app.services.network_service import get_client_ip

logger = logging.getLogger("ciam.api.file_shares")
router = APIRouter(prefix="/file-shares", tags=["File Share Access Governance"])


def _safe_filename_part(val: Optional[str]) -> str:
    if not val:
        return "all"
    cleaned = re.sub(r"[^A-Za-z0-9ก-๙._-]+", "_", val.strip())
    return cleaned.strip("_")[:60] or "filtered"


# ---------------------------------------------------------------------------
# On-Premise PowerShell Agent Endpoint (M2M API Key Auth)
# ---------------------------------------------------------------------------

@router.post("/agent/sync", response_model=FileShareAgentSyncResponse)
def agent_sync_file_shares(
    payload: FileShareAgentSyncRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Receive daily read-only 2-level ACL snapshot from the on-premise wa-files PowerShell agent.
    Protected by constant-time API key check (X-FileShare-API-Key or X-Management-API-Key).
    """
    client_ip = get_client_ip(request)
    is_allowed, _, retry_after = auth_rate_limiter.is_allowed(
        f"fs_agent:{client_ip}", limit=30, window_seconds=60
    )
    if not is_allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"File Share Agent ส่งคำขอถี่เกินกำหนด กรุณารอ {retry_after} วินาที",
            headers={"Retry-After": str(retry_after)},
        )

    api_key = (
        request.headers.get("x-fileshare-api-key")
        or request.headers.get("x-management-api-key")
        or ""
    ).strip()
    if not verify_file_share_api_key(db, api_key):
        db.add(IamAuditLog(
            actor_username=f"ip:{client_ip}",
            action_type="ADMIN_LOGIN_FAILED",
            target_username=payload.server_name or "wa-files",
            affected_app_code="FILE_SHARE",
            execution_mode="M2M_API_KEY",
            ip_address=client_ip,
            status="FAILED",
            reason="Invalid or disabled File Share Agent API key",
        ))
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API Key ของ File Share Agent ไม่ถูกต้องหรือระบบปิดรับชั่วคราว",
        )

    try:
        result = ingest_file_share_snapshot(db=db, payload=payload, client_ip=client_ip)
        return FileShareAgentSyncResponse(**result)
    except FileShareEmptySyncBlockedError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


# ---------------------------------------------------------------------------
# Console Read & Export Endpoints (Admin / Helpdesk / Auditor; blocks PORTAL_USER)
# ---------------------------------------------------------------------------

@router.get("/summary", response_model=FileShareSummaryOut)
def read_file_share_summary(
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    return FileShareSummaryOut(**get_file_share_summary(db))


@router.get("/folders", response_model=List[FileShareFolderNodeOut])
def read_file_share_folders(
    search: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    return get_file_share_folder_tree(db, search=search)


@router.get("/permissions", response_model=FileSharePermissionListOut)
def read_file_share_permissions(
    root_folder_name: Optional[str] = Query(None),
    folder_path: Optional[str] = Query(None),
    include_subfolders: bool = Query(True),
    username: Optional[str] = Query(None),
    access_level: Optional[str] = Query(None),
    access_source: Optional[str] = Query(None),
    risk_flag: Optional[str] = Query(None),
    risk_only: bool = Query(False),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    return query_file_share_permissions(
        db=db,
        page=page,
        page_size=page_size,
        root_folder_name=root_folder_name,
        folder_path=folder_path,
        include_subfolders=include_subfolders,
        username=username,
        access_level=access_level,
        access_source=access_source,
        risk_flag=risk_flag,
        risk_only=risk_only,
        search=search,
    )


@router.get("/users/{username}", response_model=List[FileSharePermissionOut])
def read_single_user_file_share_access(
    username: str,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    return get_user_file_share_access(db=db, username=username)


@router.get("/changes", response_model=FileShareChangeListOut)
def read_file_share_changes(
    days: int = Query(7, ge=0, le=365),
    change_type: Optional[str] = Query(None),
    root_folder_name: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    return query_file_share_changes(
        db=db,
        days=days,
        change_type=change_type,
        root_folder_name=root_folder_name,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.get("/runs", response_model=List[FileShareSyncRunOut])
def read_file_share_sync_runs(
    limit: int = Query(30, ge=1, le=100),
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    return list_file_share_runs(db=db, limit=limit)


@router.get("/export")
def export_file_share_report(
    request: Request,
    format: str = Query("xlsx", pattern="^(xlsx|csv)$"),
    root_folder_name: Optional[str] = Query(None),
    folder_path: Optional[str] = Query(None),
    include_subfolders: bool = Query(True),
    username: Optional[str] = Query(None),
    access_level: Optional[str] = Query(None),
    access_source: Optional[str] = Query(None),
    risk_flag: Optional[str] = Query(None),
    risk_only: bool = Query(False),
    search: Optional[str] = Query(None),
    days: int = Query(30, ge=0, le=365),
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    """Download per-user File Share permissions as Excel (.xlsx) or UTF-8 BOM CSV."""
    filters = dict(
        root_folder_name=root_folder_name,
        folder_path=folder_path,
        include_subfolders=include_subfolders,
        username=username,
        access_level=access_level,
        access_source=access_source,
        risk_flag=risk_flag,
        risk_only=risk_only,
        search=search,
    )
    date_tag = datetime.now(timezone.utc).strftime("%Y%m%d")
    scope_tag = _safe_filename_part(username or root_folder_name or "all_folders")
    client_ip = get_client_ip(request)

    db.add(IamAuditLog(
        actor_username=current_admin.username,
        action_type="FILE_SHARE_REPORT_EXPORT",
        target_username=username or root_folder_name or "wa-files",
        affected_app_code="FILE_SHARE",
        execution_mode="EXPORT",
        ip_address=client_ip,
        status="SUCCESS",
        reason=f"ส่งออกรายงานสิทธิ์ File Share ({format.upper()}) ขอบเขต: {scope_tag}",
    ))
    db.commit()

    if format.lower() == "csv":
        data = build_file_share_export_csv(db, **filters)
        filename = f"wa_files_permissions_{scope_tag}_{date_tag}.csv"
        return Response(
            content=data,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "Cache-Control": "no-store",
            },
        )

    data = build_file_share_export_xlsx(db, days=days, **filters)
    filename = f"wa_files_permissions_{scope_tag}_{date_tag}.xlsx"
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


# ---------------------------------------------------------------------------
# Strict Admin-Only Configuration & Agent Script Endpoints
# ---------------------------------------------------------------------------

@router.get("/config", response_model=FileShareConfigOut)
def read_file_share_config(
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_system_admin),
):
    return FileShareConfigOut(**get_file_share_config(db))


@router.put("/config", response_model=FileShareConfigOut)
def update_file_share_config(
    payload: FileShareConfigUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_system_admin),
):
    client_ip = get_client_ip(request)
    updated = save_file_share_config(
        db=db,
        update_data=payload.model_dump(exclude_unset=True),
        actor_username=current_admin.username,
        client_ip=client_ip,
    )
    return FileShareConfigOut(**updated)


@router.post("/config/rotate-key", response_model=FileShareKeyRotateResponse)
def rotate_agent_api_key(
    request: Request,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_system_admin),
):
    client_ip = get_client_ip(request)
    res = rotate_file_share_api_key(db=db, actor_username=current_admin.username, client_ip=client_ip)
    return FileShareKeyRotateResponse(
        api_key=res["api_key"],
        api_key_masked=res["api_key_masked"],
        message="สร้าง API Key ใหม่เรียบร้อยแล้ว (แสดงครั้งเดียว โปรดคัดลอกไปใส่ใน Task Scheduler บนเครื่อง wa-files)",
    )


@router.get("/agent/script")
def download_agent_powershell_script(
    request: Request,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_system_admin),
):
    cfg = get_file_share_config(db)
    base_url = get_public_base_url(request)
    script_text = render_powershell_agent_script(ciam_base_url=base_url, cfg=cfg)
    return Response(
        content=script_text.encode("utf-8"),
        media_type="text/plain; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="Invoke-CiamFileShareSync.ps1"',
            "Cache-Control": "no-store",
        },
    )
