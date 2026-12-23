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


# ---------------------------------------------------------------------------
# HumanSoft Open API Shadow Read-Only HR Sync Schemas (Sprint 91)
# ---------------------------------------------------------------------------

class HumanSoftConfigOut(BaseModel):
    enabled: bool = False
    schedule_enabled: bool = False
    schedule_times: List[str] = Field(default_factory=lambda: ["08:00", "16:00"])
    environment: str = "PROD"
    base_url: str = "https://openapi.humansoft.co.th"
    sync_mode: str = "SHADOW_NOTIFY_ONLY"
    has_api_key: bool = False
    api_key_masked: str = ""
    company_id: str = ""
    company_id_base64: str = ""
    identify_user_id: str = ""
    language_code: str = "TH"
    page_size: int = 100
    notify_telegram: bool = True
    notify_web_push: bool = True
    include_in_daily_digest: bool = True
    alert_cooldown_hours: int = 24
    new_hire_lookback_days: int = 30
    baseline_completed: bool = False
    last_run_at: Optional[str] = None
    last_run_status: Optional[str] = None
    last_run_summary: Optional[str] = None


class HumanSoftConfigUpdateRequest(BaseModel):
    enabled: Optional[bool] = None
    schedule_enabled: Optional[bool] = None
    schedule_times: Optional[List[str]] = None
    environment: Optional[str] = None
    api_key: Optional[str] = None
    clear_api_key: Optional[bool] = False
    company_id: Optional[str] = None
    identify_user_id: Optional[str] = None
    language_code: Optional[str] = None
    page_size: Optional[int] = None
    notify_telegram: Optional[bool] = None
    notify_web_push: Optional[bool] = None
    include_in_daily_digest: Optional[bool] = None
    alert_cooldown_hours: Optional[int] = None
    new_hire_lookback_days: Optional[int] = None


class HumanSoftTestRequest(BaseModel):
    environment: Optional[str] = None
    api_key: Optional[str] = None
    company_id: Optional[str] = None
    identify_user_id: Optional[str] = None
    keyword: Optional[str] = None


class HumanSoftDiscoveredCompany(BaseModel):
    company_id: str
    company_id_base64: str


class HumanSoftTestResult(BaseModel):
    success: bool
    environment: str = "PROD"
    base_url: str = ""
    latency_ms: int = 0
    total_records: int = 0
    sample_count: int = 0
    discovered_companies: List[HumanSoftDiscoveredCompany] = Field(default_factory=list)
    samples: List[Dict[str, Any]] = Field(default_factory=list)
    rate_limits: Dict[str, str] = Field(default_factory=dict)
    message: str = ""


class HumanSoftSyncRunOut(BaseModel):
    id: int
    run_code: str
    provider: str
    environment: str
    triggered_by: str
    status: str
    active_fetched: int = 0
    resigned_fetched: int = 0
    info_calls_count: int = 0
    pending_disable_count: int = 0
    new_hire_count: int = 0
    rehire_conflict_count: int = 0
    exception_exempt_count: int = 0
    needs_review_count: int = 0
    is_baseline: bool = False
    error_message: Optional[str] = None
    rate_limits: Optional[Dict[str, str]] = None
    summary: Optional[str] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None


class HumanSoftSnapshotOut(BaseModel):
    id: int
    provider: str
    company_id: str
    hr_external_id: str
    employee_code: str
    first_name_th: Optional[str] = None
    last_name_th: Optional[str] = None
    full_name_th: Optional[str] = None
    sys_del_flag: str
    begin_dt: Optional[date] = None
    effective_dt: Optional[date] = None
    signout_dt: Optional[date] = None
    info_fetched_at: Optional[datetime] = None
    matched_identity_id: Optional[int] = None
    matched_username: Optional[str] = None
    matched_full_name: Optional[str] = None
    matched_department: Optional[str] = None
    matched_is_active_in_ad: Optional[bool] = None
    matched_hr_status: Optional[str] = None
    active_spokes: List[str] = Field(default_factory=list)
    link_status: str
    link_confirmed_by: Optional[str] = None
    link_confirmed_at: Optional[datetime] = None
    anomaly_status: str
    anomaly_reason: Optional[str] = None
    last_synced_at: Optional[datetime] = None


class HumanSoftOverviewCounts(BaseModel):
    total_snapshots: int = 0
    pending_disable: int = 0
    new_hire: int = 0
    rehire_conflict: int = 0
    exception_exempt: int = 0
    needs_review: int = 0


class HumanSoftOverviewOut(BaseModel):
    enabled: bool = False
    schedule_enabled: bool = False
    schedule_times: List[str] = Field(default_factory=lambda: ["08:00", "16:00"])
    environment: str = "PROD"
    sync_mode: str = "SHADOW_NOTIFY_ONLY"
    has_api_key: bool = False
    company_id: str = ""
    last_run_at: Optional[str] = None
    last_run_status: Optional[str] = None
    last_run_summary: Optional[str] = None
    counts: HumanSoftOverviewCounts = Field(default_factory=HumanSoftOverviewCounts)
    recent_runs: List[HumanSoftSyncRunOut] = Field(default_factory=list)


class HumanSoftConfirmLinkRequest(BaseModel):
    identity_id: int


class HumanSoftDismissRequest(BaseModel):
    reason: Optional[str] = ""
