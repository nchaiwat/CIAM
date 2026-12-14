import json
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin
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
