from datetime import date, datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class HrConfigOut(BaseModel):
    auto_block_on_100_match: bool = True
    scheduled_cutoff_time: str = "18:00"
    circuit_breaker_min_count: int = 10
    circuit_breaker_max_ratio: float = 0.10
    notify_telegram: bool = True
    notify_web_push: bool = True
    saved_column_preset: Dict[str, Any] = Field(default_factory=dict)
    hrm_provider: str = "HUMANSOFT"


class HrConfigUpdateRequest(BaseModel):
    auto_block_on_100_match: Optional[bool] = None
    scheduled_cutoff_time: Optional[str] = None
    circuit_breaker_min_count: Optional[int] = None
    circuit_breaker_max_ratio: Optional[float] = None
    notify_telegram: Optional[bool] = None
    notify_web_push: Optional[bool] = None
    saved_column_preset: Optional[Dict[str, Any]] = None
    hrm_provider: Optional[str] = None


class HrSuggestedCandidate(BaseModel):
    identity_id: int
    username: str
    full_name: str
    full_name_th: Optional[str] = None
    employee_id: Optional[str] = None
    department: Optional[str] = None
    is_active_in_ad: bool = True
    score: int = 0
    reason: Optional[str] = None


class HrRecordOut(BaseModel):
    id: int
    batch_id: int
    row_number: int
    employee_id_raw: Optional[str] = None
    first_name_th: Optional[str] = None
    last_name_th: Optional[str] = None
    full_name_th: Optional[str] = None
    department_raw: Optional[str] = None
    resignation_date: Optional[date] = None
    resignation_date_raw: Optional[str] = None
    match_confidence: int
    match_method: str
    matched_identity_id: Optional[int] = None
    matched_username: Optional[str] = None
    matched_full_name: Optional[str] = None
    matched_department: Optional[str] = None
    matched_is_active_in_ad: Optional[bool] = None
    matched_hr_status: Optional[str] = None
    suggested_candidates: List[HrSuggestedCandidate] = Field(default_factory=list)
    enforcement_status: str
    sso_blocked: bool = False
    spokes_disabled_count: int = 0
    spokes_queued_count: int = 0
    spokes_failed_count: int = 0
    enforcement_details: Optional[Dict[str, Any]] = None
    enforced_at: Optional[datetime] = None
    created_at: Optional[datetime] = None


class HrBatchSummaryOut(BaseModel):
    id: int
    batch_code: str
    source_type: str
    filename: str
    uploaded_by: str
    total_rows: int
    matched_exact_count: int
    needs_review_count: int
    unmatched_count: int
    auto_blocked_count: int
    scheduled_count: int
    circuit_breaker_triggered: bool
    status: str
    column_mapping: Dict[str, Any] = Field(default_factory=dict)
    available_headers: List[str] = Field(default_factory=list)
    created_at: Optional[datetime] = None
    committed_at: Optional[datetime] = None


class HrBatchDetailOut(BaseModel):
    batch: HrBatchSummaryOut
    records: List[HrRecordOut] = Field(default_factory=list)
    circuit_breaker_warning: Optional[str] = None


class HrBatchCommitRequest(BaseModel):
    auto_enforce_exact: bool = True
    force_override_circuit_breaker: bool = False
    save_column_preset: bool = True
    immediate_on_same_day: bool = True


class HrBatchCommitResult(BaseModel):
    batch: HrBatchSummaryOut
    enforced_count: int = 0
    scheduled_count: int = 0
    already_inactive_count: int = 0
    needs_review_count: int = 0
    unmatched_count: int = 0
    failed_count: int = 0
    circuit_breaker_blocked: bool = False
    circuit_breaker_message: Optional[str] = None
    notifications_sent: Dict[str, Any] = Field(default_factory=dict)
    records: List[HrRecordOut] = Field(default_factory=list)


class HrManualLinkRequest(BaseModel):
    identity_id: int
    enforce_now: bool = True


class HrWatchListItem(BaseModel):
    identity_id: int
    username: str
    full_name: str
    full_name_th: Optional[str] = None
    employee_id: Optional[str] = None
    department: Optional[str] = None
    hr_status: str
    resignation_date: Optional[date] = None
    hr_blocked_at: Optional[datetime] = None
    hr_source: Optional[str] = None
    is_active_in_ad: bool
    active_spokes_count: int = 0
    active_spokes: List[str] = Field(default_factory=list)
    is_hr_ghost: bool = False


class HrMasterSeedResult(BaseModel):
    total_rows: int
    matched_count: int
    updated_count: int
    unmatched_count: int
    detected_mapping: Dict[str, Any] = Field(default_factory=dict)
    available_headers: List[str] = Field(default_factory=list)
    sample_updated: List[Dict[str, Any]] = Field(default_factory=list)
