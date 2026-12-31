from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel

class KpiMetrics(BaseModel):
    total_identities: int
    active_accounts: int
    deprovisioned_accounts: int
    connected_systems_online: int
    connected_systems_total: int
    ghost_accounts_count: int

class DiscrepancyItem(BaseModel):
    identity_id: int
    username: str
    full_name: str
    department: Optional[str] = None
    app_code: str
    app_name: str
    ad_status: str # 'DISABLED', 'NOT_IN_AD', or 'ACTIVE (HR RESIGNED)'
    app_status: str # 'ACTIVE'
    reason: str
    ghost_type: Optional[str] = "AD_GHOST" # 'AD_GHOST' | 'HR_GHOST'

class ActivityItem(BaseModel):
    id: int
    actor_username: str
    action_type: str
    target_username: str
    affected_app_code: Optional[str] = None
    execution_mode: str
    status: str
    created_at: datetime

class SpokeFrameworkItem(BaseModel):
    id: int
    app_code: str
    app_name: str
    connector_type: str
    health_status: str
    sso_enabled: bool = True
    spoke_sso_status: Optional[str] = "UNKNOWN"
    reported_version: Optional[str] = None
    framework_status: str  # "LATEST" | "OUTDATED" | "UNKNOWN"
    is_latest: bool = False


class FrameworkComplianceSummary(BaseModel):
    latest_version: str
    total_sso_spokes: int
    compliant_count: int
    outdated_count: int
    unknown_count: int
    compliance_rate: int
    spokes: List[SpokeFrameworkItem] = []


class DashboardSummaryResponse(BaseModel):
    kpi: KpiMetrics
    discrepancies: List[DiscrepancyItem]
    recent_activities: List[ActivityItem]
    framework_compliance: Optional[FrameworkComplianceSummary] = None


class AccountChangeWindow(BaseModel):
    range_key: str
    label_th: str
    from_bkk: str
    to_bkk: str
    start_iso: str
    end_iso: str
    today_date_str: str
    yesterday_date_str: str


class AccountChangeSummaryStats(BaseModel):
    total_changes: int
    affected_accounts_count: int
    created_count: int
    disabled_count: int
    enabled_count: int
    governance_count: int
    file_share_count: int
    file_share_granted_count: int
    file_share_revoked_count: int
    file_share_changed_count: int
    failed_count: int


class AccountChangeActionRequired(BaseModel):
    ghost_accounts_count: int
    ad_ghost_count: int
    hr_ghost_count: int
    failed_changes_count: int
    humansoft_enabled: bool = False
    humansoft_pending_disable_count: int = 0
    humansoft_new_hire_count: int = 0
    file_share_stale_risk_count: int = 0


class AccountChangeSystemBreakdown(BaseModel):
    system_code: str
    system_name: str
    total: int
    added: int
    removed: int
    changed: int


class AccountChangeEventItem(BaseModel):
    event_key: str
    source_table: str
    id: int
    event_id: Optional[int] = None
    category: str
    category_label: str
    change_type: str
    target_username: str
    identity_id: Optional[int] = None
    full_name: Optional[str] = None
    full_name_th: Optional[str] = None
    department: Optional[str] = None
    employee_id: Optional[str] = None
    is_active_in_ad: Optional[bool] = None
    hr_status: Optional[str] = None
    resignation_date: Optional[str] = None
    system_code: str
    system_name: str
    folder_path: Optional[str] = None
    root_folder_name: Optional[str] = None
    previous_value: Optional[str] = None
    new_value: Optional[str] = None
    via_groups: List[str] = []
    actor: str
    actor_source: str
    actor_source_label: str
    ip_address: Optional[str] = None
    status: str
    reason: str
    timestamp: str
    timestamp_bkk: str
    time_only_bkk: str
    day_group: str


class AccountChangeGroupItem(BaseModel):
    username: str
    identity_id: Optional[int] = None
    full_name: Optional[str] = None
    full_name_th: Optional[str] = None
    department: Optional[str] = None
    employee_id: Optional[str] = None
    is_active_in_ad: Optional[bool] = None
    hr_status: Optional[str] = None
    resignation_date: Optional[str] = None
    categories: List[str] = []
    affected_systems: List[str] = []
    affected_folders: List[str] = []
    total_events: int
    created_count: int
    disabled_count: int
    enabled_count: int
    governance_count: int
    file_share_count: int
    failed_count: int
    latest_at: str
    latest_at_bkk: str
    latest_day_group: str
    headline_th: str
    events: List[AccountChangeEventItem] = []


class AccountChangeReportResponse(BaseModel):
    window: AccountChangeWindow
    summary: AccountChangeSummaryStats
    action_required: AccountChangeActionRequired
    by_system: List[AccountChangeSystemBreakdown] = []
    grouped_by_account: List[AccountChangeGroupItem] = []
    timeline: List[AccountChangeEventItem] = []
    filtered_total: int
    text_summary: str
