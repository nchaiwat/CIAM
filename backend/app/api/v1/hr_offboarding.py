import json
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin, require_ops_write, require_system_admin
from app.core.config import settings
from app.core.database import get_db
from app.models.hr_offboarding import HrResignationBatch, HrResignationRecord
from app.models.identity import MasterIdentity
from app.models.user import AdminUser
from app.schemas.hr_offboarding import (
    HrBatchCommitRequest,
    HrBatchCommitResult,
    HrBatchDetailOut,
    HrBatchSummaryOut,
    HrConfigOut,
    HrConfigUpdateRequest,
    HrManualLinkRequest,
    HrMasterSeedResult,
    HrRecordOut,
    HrWatchListItem,
    HumanSoftConfigOut,
    HumanSoftConfigUpdateRequest,
    HumanSoftConfirmLinkRequest,
    HumanSoftDismissRequest,
    HumanSoftOverviewOut,
    HumanSoftSnapshotOut,
    HumanSoftSyncRunOut,
    HumanSoftTestRequest,
    HumanSoftTestResult,
)
from app.services.hr_offboarding_service import (
    _batch_to_out,
    _check_circuit_breaker,
    _record_to_out,
    clear_hr_resignation_block,
    commit_hr_resignation_batch,
    create_hr_resignation_preview,
    dismiss_hr_record,
    enforce_hr_resignation_for_identity,
    get_hr_offboarding_config,
    get_hr_watch_list,
    import_hr_master_seed,
    link_hr_record_to_identity,
    save_hr_offboarding_config,
    send_hr_offboarding_notifications,
)
from app.services.network_service import get_client_ip

router = APIRouter(prefix="/hr-offboarding", tags=["HR Resignation Watchtower"])

HR_WRITE_ROLES = {"SUPER_ADMIN", "ADMIN", "IT_HELPDESK"}


def _require_hr_write_access(admin: AdminUser) -> None:
    if (admin.role or "").upper() not in HR_WRITE_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="สิทธิ์ของท่านอนุญาตเฉพาะการดูข้อมูลเท่านั้น (ต้องเป็น ADMIN / SUPER_ADMIN / IT_HELPDESK)",
        )


@router.get("/config", response_model=HrConfigOut)
def get_hr_config(
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    return get_hr_offboarding_config(db)


@router.put("/config", response_model=HrConfigOut)
def update_hr_config(
    payload: HrConfigUpdateRequest,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    _require_hr_write_access(current_admin)
    return save_hr_offboarding_config(db, payload.model_dump(exclude_none=True))


@router.post("/upload-preview", response_model=HrBatchDetailOut)
async def upload_hr_resignation_preview(
    file: UploadFile = File(...),
    column_overrides: Optional[str] = Form(None),
    source_type: str = Form("HUMANSOFT_EXCEL"),
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    _require_hr_write_access(current_admin)
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="ไฟล์ที่อัปโหลดว่างเปล่า")
    if len(content) > settings.MAX_UPLOAD_BODY_BYTES:
        raise HTTPException(status_code=413, detail="ขนาดไฟล์เกินขีดจำกัดที่ระบบอนุญาต (สูงสุด 10 MB)")

    overrides_dict: Optional[Dict[str, Any]] = None
    if column_overrides and column_overrides.strip():
        try:
            overrides_dict = json.loads(column_overrides)
        except Exception:
            raise HTTPException(status_code=400, detail="รูปแบบ column_overrides JSON ไม่ถูกต้อง")

    try:
        return create_hr_resignation_preview(
            db=db,
            file_bytes=content,
            filename=file.filename or "hr_resignations.xlsx",
            uploaded_by=current_admin.username,
            column_overrides=overrides_dict,
            source_type=source_type,
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"ไม่สามารถประมวลผลไฟล์ได้: {str(exc)}")


@router.post("/batches/{batch_id}/commit", response_model=HrBatchCommitResult)
async def commit_hr_batch(
    batch_id: int,
    payload: HrBatchCommitRequest,
    req: Request,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    _require_hr_write_access(current_admin)
    client_ip = get_client_ip(req)
    try:
        return await commit_hr_resignation_batch(
            db=db,
            batch_id=batch_id,
            actor_username=current_admin.username,
            client_ip=client_ip,
            auto_enforce_exact=payload.auto_enforce_exact,
            force_override_circuit_breaker=payload.force_override_circuit_breaker,
            save_column_preset=payload.save_column_preset,
            immediate_on_same_day=payload.immediate_on_same_day,
        )
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"เกิดข้อผิดพลาดระหว่างดำเนินการ: {str(exc)}")


@router.post("/records/{record_id}/link", response_model=HrRecordOut)
async def manual_link_hr_record(
    record_id: int,
    payload: HrManualLinkRequest,
    req: Request,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    _require_hr_write_access(current_admin)
    client_ip = get_client_ip(req)
    try:
        return await link_hr_record_to_identity(
            db=db,
            record_id=record_id,
            identity_id=payload.identity_id,
            actor_username=current_admin.username,
            client_ip=client_ip,
            enforce_now=payload.enforce_now,
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))


@router.post("/records/{record_id}/dismiss", response_model=HrRecordOut)
def dismiss_hr_batch_record(
    record_id: int,
    req: Request,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    _require_hr_write_access(current_admin)
    client_ip = get_client_ip(req)
    try:
        return dismiss_hr_record(
            db=db,
            record_id=record_id,
            actor_username=current_admin.username,
            client_ip=client_ip,
        )
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))


@router.post("/master-seed", response_model=HrMasterSeedResult)
async def upload_hr_master_seed(
    req: Request,
    file: UploadFile = File(...),
    column_overrides: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    _require_hr_write_access(current_admin)
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="ไฟล์ที่อัปโหลดว่างเปล่า")
    if len(content) > settings.MAX_UPLOAD_BODY_BYTES:
        raise HTTPException(status_code=413, detail="ขนาดไฟล์เกินขีดจำกัดที่ระบบอนุญาต (สูงสุด 10 MB)")
    overrides_dict: Optional[Dict[str, Any]] = None
    if column_overrides and column_overrides.strip():
        try:
            overrides_dict = json.loads(column_overrides)
        except Exception:
            raise HTTPException(status_code=400, detail="รูปแบบ column_overrides JSON ไม่ถูกต้อง")

    try:
        return import_hr_master_seed(
            db=db,
            file_bytes=content,
            filename=file.filename or "humansoft_roster.xlsx",
            actor_username=current_admin.username,
            client_ip=get_client_ip(req),
            column_overrides=overrides_dict,
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))


@router.get("/batches", response_model=List[HrBatchSummaryOut])
def list_hr_batches(
    limit: int = 20,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    batches = (
        db.query(HrResignationBatch)
        .order_by(desc(HrResignationBatch.created_at))
        .limit(max(1, min(100, limit)))
        .all()
    )
    return [_batch_to_out(b) for b in batches]


@router.get("/batches/{batch_id}", response_model=HrBatchDetailOut)
def get_hr_batch_detail(
    batch_id: int,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    batch = db.query(HrResignationBatch).filter(HrResignationBatch.id == batch_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="ไม่พบ Batch ที่ระบุ")

    records = (
        db.query(HrResignationRecord)
        .filter(HrResignationRecord.batch_id == batch.id)
        .order_by(HrResignationRecord.row_number.asc())
        .all()
    )
    ident_ids = [r.matched_identity_id for r in records if r.matched_identity_id]
    ident_map: Dict[int, MasterIdentity] = {}
    if ident_ids:
        for ident in db.query(MasterIdentity).filter(MasterIdentity.id.in_(ident_ids)).all():
            ident_map[ident.id] = ident

    cfg = get_hr_offboarding_config(db)
    ready_cnt = sum(1 for r in records if r.enforcement_status == "READY_AUTO_BLOCK")
    cb_triggered, cb_msg = _check_circuit_breaker(db, ready_cnt, cfg)

    return {
        "batch": _batch_to_out(batch),
        "records": [_record_to_out(r, ident_map.get(r.matched_identity_id)) for r in records],
        "circuit_breaker_warning": cb_msg if (cb_triggered or batch.circuit_breaker_triggered) else None,
    }


@router.get("/watch-list", response_model=List[HrWatchListItem])
def list_hr_watch_list(
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    return get_hr_watch_list(db)


@router.post("/identities/{identity_id}/enforce")
async def enforce_hr_identity_now(
    identity_id: int,
    req: Request,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    _require_hr_write_access(current_admin)
    ident = db.query(MasterIdentity).filter(MasterIdentity.id == identity_id).first()
    if not ident:
        raise HTTPException(status_code=404, detail="ไม่พบตัวตนพนักงาน")

    res = await enforce_hr_resignation_for_identity(
        db=db,
        identity=ident,
        resignation_date=ident.resignation_date,
        actor_username=current_admin.username,
        client_ip=get_client_ip(req),
        source_type=ident.hr_source or "HR_MANUAL",
        force_immediate=True,
    )
    db.commit()
    if res.get("status") == "AUTO_BLOCKED":
        await send_hr_offboarding_notifications(
            db=db,
            batch_code="HR-MANUAL-ENFORCE",
            enforced_items=[{
                "username": ident.username,
                "full_name_th": ident.full_name_th or ident.full_name,
                "spokes_disabled": res.get("spokes_disabled", 0),
                "spokes_queued": res.get("spokes_queued", 0),
                "ad_still_active": bool(res.get("ad_still_active")),
            }],
            scheduled_items=[],
        )
    return res


@router.post("/identities/{identity_id}/clear-block")
def clear_hr_identity_block(
    identity_id: int,
    req: Request,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    _require_hr_write_access(current_admin)
    try:
        return clear_hr_resignation_block(
            db=db,
            identity_id=identity_id,
            actor_username=current_admin.username,
            client_ip=get_client_ip(req),
        )
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))


# ---------------------------------------------------------------------------
# HumanSoft Open API Shadow Read-Only HR Sync Endpoints (Sprint 91)
# ---------------------------------------------------------------------------

@router.get("/humansoft/config", response_model=HumanSoftConfigOut)
def get_humansoft_api_config(
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_system_admin),
):
    from app.services.humansoft_sync_service import get_humansoft_config
    return get_humansoft_config(db, include_decrypted_key=False)


@router.put("/humansoft/config", response_model=HumanSoftConfigOut)
def update_humansoft_api_config(
    payload: HumanSoftConfigUpdateRequest,
    req: Request,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_system_admin),
):
    from app.services.humansoft_sync_service import save_humansoft_config
    try:
        return save_humansoft_config(
            db=db,
            payload=payload.model_dump(exclude_unset=True),
            actor_username=current_admin.username,
            client_ip=get_client_ip(req),
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))


@router.post("/humansoft/test-connection", response_model=HumanSoftTestResult)
async def test_humansoft_api_connection(
    payload: Optional[HumanSoftTestRequest] = None,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_system_admin),
):
    from app.connectors.humansoft import HumanSoftApiError
    from app.services.humansoft_sync_service import test_humansoft_connection
    try:
        return await test_humansoft_connection(
            db=db,
            override_payload=payload.model_dump(exclude_none=True) if payload else None,
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except HumanSoftApiError as exc:
        return HumanSoftTestResult(
            success=False,
            environment=(payload.environment if payload and payload.environment else "PROD").upper(),
            message=exc.message,
            rate_limits=exc.rate_limits or {},
        )
    except Exception as exc:
        return HumanSoftTestResult(
            success=False,
            environment=(payload.environment if payload and payload.environment else "PROD").upper(),
            message=f"ไม่สามารถเชื่อมต่อ HumanSoft API ได้: {str(exc)[:200]}",
        )


@router.post("/humansoft/sync-now", response_model=HumanSoftSyncRunOut)
async def trigger_humansoft_sync_now(
    req: Request,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_ops_write),
):
    from app.services.humansoft_sync_service import run_humansoft_sync
    return await run_humansoft_sync(
        db=db,
        triggered_by=current_admin.username,
        client_ip=get_client_ip(req),
    )


@router.get("/humansoft/overview", response_model=HumanSoftOverviewOut)
def get_humansoft_api_overview(
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    from app.services.humansoft_sync_service import get_humansoft_overview
    return get_humansoft_overview(db)


@router.get("/humansoft/snapshots", response_model=List[HumanSoftSnapshotOut])
def list_humansoft_api_snapshots(
    anomaly_status: Optional[str] = None,
    sys_del_flag: Optional[str] = None,
    link_status: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    from app.services.humansoft_sync_service import list_humansoft_snapshots
    return list_humansoft_snapshots(
        db=db,
        anomaly_status=anomaly_status,
        sys_del_flag=sys_del_flag,
        link_status=link_status,
        search=search,
        limit=limit,
    )


@router.post("/humansoft/snapshots/{snapshot_id}/confirm-link", response_model=HumanSoftSnapshotOut)
def confirm_humansoft_link(
    snapshot_id: int,
    payload: HumanSoftConfirmLinkRequest,
    req: Request,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_ops_write),
):
    from app.services.humansoft_sync_service import confirm_humansoft_snapshot_link
    try:
        return confirm_humansoft_snapshot_link(
            db=db,
            snapshot_id=snapshot_id,
            identity_id=payload.identity_id,
            actor_username=current_admin.username,
            client_ip=get_client_ip(req),
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))


@router.post("/humansoft/snapshots/{snapshot_id}/enforce-disable")
async def enforce_humansoft_disable(
    snapshot_id: int,
    req: Request,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_ops_write),
):
    from app.services.humansoft_sync_service import enforce_humansoft_pending_disable
    try:
        return await enforce_humansoft_pending_disable(
            db=db,
            snapshot_id=snapshot_id,
            actor_username=current_admin.username,
            client_ip=get_client_ip(req),
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))


@router.post("/humansoft/snapshots/{snapshot_id}/dismiss", response_model=HumanSoftSnapshotOut)
def dismiss_humansoft_item(
    snapshot_id: int,
    payload: Optional[HumanSoftDismissRequest] = None,
    req: Request = None,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_ops_write),
):
    from app.services.humansoft_sync_service import dismiss_humansoft_snapshot
    try:
        return dismiss_humansoft_snapshot(
            db=db,
            snapshot_id=snapshot_id,
            actor_username=current_admin.username,
            client_ip=get_client_ip(req) if req else "127.0.0.1 (SYSTEM)",
            reason=(payload.reason or "") if payload else "",
        )
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))


@router.post("/humansoft/snapshots/{snapshot_id}/refresh-info", response_model=HumanSoftSnapshotOut)
async def refresh_humansoft_item_info(
    snapshot_id: int,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_ops_write),
):
    from app.connectors.humansoft import HumanSoftApiError
    from app.services.humansoft_sync_service import refresh_humansoft_snapshot_info
    try:
        return await refresh_humansoft_snapshot_info(
            db=db,
            snapshot_id=snapshot_id,
            actor_username=current_admin.username,
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except HumanSoftApiError as exc:
        raise HTTPException(status_code=502, detail=exc.message)
