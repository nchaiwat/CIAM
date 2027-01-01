from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import require_system_admin
from app.core.bot_defense import SlidingWindowRateLimiter, notification_rate_limiter
from app.core.config import settings
from app.core.database import get_db
from app.models.audit import IamAuditLog
from app.models.backup import BackupRun
from app.models.user import AdminUser
from app.schemas.backup import (
    BackupConfigOut,
    BackupConfigUpdate,
    BackupKeyRotateResponse,
    BackupOverviewResponse,
    BackupPassphraseRotateResponse,
    BackupPullLatestOut,
    BackupRunOut,
)
from app.services.backup_service import (
    create_backup,
    delete_backup_run,
    get_backup_config,
    get_backup_overview,
    get_latest_available_backup,
    notify_backup_result,
    render_decrypt_script,
    render_linux_pull_script,
    render_windows_pull_script,
    resolve_backup_file_path,
    rotate_backup_passphrase,
    rotate_backup_pull_api_key,
    save_backup_config,
    verify_backup_pull_api_key,
)
from app.services.network_service import get_client_ip

router = APIRouter(prefix="/backups", tags=["Database Backups"])

backup_pull_rate_limiter = SlidingWindowRateLimiter(default_limit=30, default_window_seconds=60)


def _require_pull_api_key(
    request: Request,
    x_backup_api_key: str | None = Header(default=None, alias="X-Backup-API-Key"),
    db: Session = Depends(get_db),
) -> str:
    client_ip = get_client_ip(request)
    allowed, _, retry_after = backup_pull_rate_limiter.is_allowed(f"backup-pull:{client_ip}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"คำขอดึง Backup ถี่เกินไป กรุณารอ {retry_after} วินาที",
            headers={"Retry-After": str(retry_after)},
        )
    if not verify_backup_pull_api_key(db, x_backup_api_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Backup Pull API Key ไม่ถูกต้องหรือถูกปิดใช้งาน",
        )
    return client_ip


# ---------------------------------------------------------------------------
# Strict Admin-Only Management Endpoints
# ---------------------------------------------------------------------------

@router.get("/overview", response_model=BackupOverviewResponse)
def read_backup_overview(
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_system_admin),
):
    data = get_backup_overview(db, limit=limit)
    return BackupOverviewResponse(
        config=BackupConfigOut(**data["config"]),
        total_stored_backups=data["total_stored_backups"],
        total_stored_bytes=data["total_stored_bytes"],
        latest_backup=BackupRunOut.model_validate(data["latest_backup"]) if data["latest_backup"] else None,
        runs=[BackupRunOut.model_validate(r) for r in data["runs"]],
    )


@router.put("/config", response_model=BackupConfigOut)
def update_backup_config(
    payload: BackupConfigUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_system_admin),
):
    try:
        updated = save_backup_config(
            db=db,
            update_data=payload.model_dump(exclude_unset=True),
            actor_username=current_admin.username,
            client_ip=get_client_ip(request),
        )
        return BackupConfigOut(**updated)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/run-now", response_model=BackupRunOut)
async def trigger_manual_backup(
    request: Request,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_system_admin),
):
    allowed, _, retry_after = notification_rate_limiter.is_allowed(
        f"backup-run:{current_admin.username.lower()}"
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"สั่งสำรองข้อมูลถี่เกินไป กรุณารอ {retry_after} วินาที",
            headers={"Retry-After": str(retry_after)},
        )
    run = create_backup(
        db=db,
        triggered_by=current_admin.username,
        trigger_type="MANUAL",
        client_ip=get_client_ip(request),
    )
    cfg = get_backup_config(db)
    await notify_backup_result(db, run, cfg)
    return BackupRunOut.model_validate(run)


@router.get("/{backup_id}/download")
def download_backup_file_admin(
    backup_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_system_admin),
):
    run = db.query(BackupRun).filter(BackupRun.id == backup_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="ไม่พบประวัติการสำรองข้อมูลที่ระบุ")
    try:
        file_path = resolve_backup_file_path(run)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))

    client_ip = get_client_ip(request)
    db.add(IamAuditLog(
        actor_username=current_admin.username,
        action_type="BACKUP_DOWNLOADED",
        target_username=run.backup_code,
        affected_app_code="CIAM",
        execution_mode="EXPORT",
        ip_address=client_ip,
        status="SUCCESS",
        reason=f"ดาวน์โหลดไฟล์ Backup ด้วยตนเอง: {run.filename}",
    ))
    db.commit()

    return FileResponse(
        path=str(file_path),
        filename=run.filename,
        media_type="application/octet-stream",
        headers={
            "X-Backup-SHA256": run.sha256 or "",
            "X-Backup-Code": run.backup_code,
            "Cache-Control": "no-store",
        },
    )


@router.delete("/{backup_id}", response_model=BackupRunOut)
def remove_backup_file(
    backup_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_system_admin),
):
    try:
        run = delete_backup_run(
            db=db,
            backup_id=backup_id,
            actor_username=current_admin.username,
            client_ip=get_client_ip(request),
        )
        return BackupRunOut.model_validate(run)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/config/rotate-key", response_model=BackupKeyRotateResponse)
def rotate_pull_key(
    request: Request,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_system_admin),
):
    res = rotate_backup_pull_api_key(
        db=db,
        actor_username=current_admin.username,
        client_ip=get_client_ip(request),
    )
    return BackupKeyRotateResponse(
        api_key=res["api_key"],
        api_key_masked=res["api_key_masked"],
        message="สร้าง Pull API Key ใหม่เรียบร้อยแล้ว (แสดงครั้งเดียว โปรดคัดลอกไปตั้งค่าใน Script ฝั่ง On-Premise)",
    )


@router.post("/config/rotate-passphrase", response_model=BackupPassphraseRotateResponse)
def rotate_passphrase(
    request: Request,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_system_admin),
):
    res = rotate_backup_passphrase(
        db=db,
        actor_username=current_admin.username,
        client_ip=get_client_ip(request),
    )
    return BackupPassphraseRotateResponse(
        passphrase=res["passphrase"],
        passphrase_masked=res["passphrase_masked"],
        message="สร้างรหัสผ่านเข้ารหัส Backup ใหม่แล้ว (แสดงครั้งเดียว โปรดเก็บสำรองไว้ Off-site สำหรับกู้คืนข้อมูล!)",
    )


@router.get("/scripts/{script_type}")
def download_backup_script(
    script_type: str,
    request: Request,
    current_admin: AdminUser = Depends(require_system_admin),
):
    st = (script_type or "").strip().lower()
    base_url = settings.FRONTEND_URL or "https://ciam.windowasia.com"
    if "localhost" in base_url or "127.0.0.1" in base_url:
        base_url = "https://ciam.windowasia.com"

    if st == "windows":
        content = render_windows_pull_script(base_url)
        filename = "Invoke-CiamBackupPull.ps1"
        media = "text/plain; charset=utf-8"
    elif st == "linux":
        content = render_linux_pull_script(base_url)
        filename = "pull-ciam-backup.sh"
        media = "text/x-shellscript; charset=utf-8"
    elif st == "decrypt":
        content = render_decrypt_script()
        filename = "decrypt_ciam_backup.py"
        media = "text/x-python; charset=utf-8"
    else:
        raise HTTPException(status_code=404, detail="ไม่พบสคริปต์ที่ระบุ (รองรับ: windows, linux, decrypt)")

    return Response(
        content=content.encode("utf-8"),
        media_type=media,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


# ---------------------------------------------------------------------------
# M2M Off-Site On-Premise Pull Endpoints (X-Backup-API-Key)
# ---------------------------------------------------------------------------

@router.get("/pull/latest", response_model=BackupPullLatestOut)
def pull_latest_backup_meta(
    client_ip: str = Depends(_require_pull_api_key),
    db: Session = Depends(get_db),
):
    run = get_latest_available_backup(db)
    if not run:
        raise HTTPException(status_code=404, detail="ยังไม่มีไฟล์ Backup ที่พร้อมดาวน์โหลด")
    return BackupPullLatestOut(
        backup_code=run.backup_code,
        filename=run.filename,
        sha256=run.sha256,
        size_bytes=run.size_bytes,
        is_encrypted=run.is_encrypted,
        includes_oidc_keys=run.includes_oidc_keys,
        backup_method=run.backup_method,
        created_at=run.created_at,
    )


def _serve_pull_download(db: Session, run: BackupRun, client_ip: str) -> FileResponse:
    try:
        file_path = resolve_backup_file_path(run)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))

    run.last_pulled_at = datetime.now(timezone.utc)
    run.last_pulled_by_ip = client_ip
    db.add(IamAuditLog(
        actor_username="BACKUP_PULL_AGENT",
        action_type="BACKUP_PULL_DOWNLOADED",
        target_username=run.backup_code,
        affected_app_code="CIAM",
        execution_mode="OFFSITE_PULL",
        ip_address=client_ip,
        status="SUCCESS",
        reason=f"On-Premise Agent ดึงไฟล์ Backup สำเร็จ: {run.filename}",
    ))
    db.commit()

    return FileResponse(
        path=str(file_path),
        filename=run.filename,
        media_type="application/octet-stream",
        headers={
            "X-Backup-SHA256": run.sha256 or "",
            "X-Backup-Code": run.backup_code,
            "Cache-Control": "no-store",
        },
    )


@router.get("/pull/latest/download")
def pull_latest_backup_file(
    client_ip: str = Depends(_require_pull_api_key),
    db: Session = Depends(get_db),
):
    run = get_latest_available_backup(db)
    if not run:
        raise HTTPException(status_code=404, detail="ยังไม่มีไฟล์ Backup ที่พร้อมดาวน์โหลด")
    return _serve_pull_download(db, run, client_ip)


@router.get("/pull/{backup_code}/download")
def pull_specific_backup_file(
    backup_code: str,
    client_ip: str = Depends(_require_pull_api_key),
    db: Session = Depends(get_db),
):
    run = (
        db.query(BackupRun)
        .filter(BackupRun.backup_code == backup_code, BackupRun.storage_exists == True, BackupRun.status == "SUCCESS")
        .first()
    )
    if not run:
        raise HTTPException(status_code=404, detail="ไม่พบไฟล์ Backup ตามรหัสที่ระบุ")
    return _serve_pull_download(db, run, client_ip)
