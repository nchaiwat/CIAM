from datetime import date, datetime
from typing import List, Optional
from pydantic import BaseModel

class AppAccountSummary(BaseModel):
    mapping_id: Optional[int] = None
    application_id: int
    app_code: str
    app_name: str
    connector_type: str
    app_username: str
    app_group_name: Optional[str] = None
    is_active_in_app: bool
    last_sync_status: str
    last_app_login_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    days_since_last_login: Optional[int] = None
    sso_enabled: bool = False
    is_approved_exception: bool = False
    exception_type: Optional[str] = None
    exception_reason: Optional[str] = None
    exception_approved_by: Optional[str] = None
    exception_approved_at: Optional[datetime] = None
    status_origin: Optional[str] = "CIAM_ADMIN" # 'CIAM_ADMIN', 'SPOKE_APP', 'AD_INHERITED'
    status_updated_at: Optional[datetime] = None
    status_reason: Optional[str] = None
    is_status_locked: bool = False
    spoke_status_updated_at: Optional[datetime] = None

class UserListItem(BaseModel):
    id: int
    employee_id: Optional[str] = None
    username: str
    full_name: str
    full_name_th: Optional[str] = None
    email: Optional[str] = None
    department: Optional[str] = None
    telephone: Optional[str] = None
    telegram_id: Optional[str] = None
    is_active_in_ad: bool
    last_login_ad_at: Optional[datetime] = None
    hr_status: Optional[str] = "ACTIVE"
    resignation_date: Optional[date] = None
    hr_blocked_at: Optional[datetime] = None
    hr_source: Optional[str] = None
    created_at: Optional[datetime] = None
    last_access_at: Optional[datetime] = None
    days_since_last_access: Optional[int] = None
    connected_apps: List[AppAccountSummary] = []
    has_discrepancy: bool = False
    is_ad_account: bool = True
    is_approved_exception: bool = False
    exception_type: Optional[str] = None
    exception_reason: Optional[str] = None
    exception_approved_by: Optional[str] = None

    model_config = {"from_attributes": True}

class AccountLinkRequest(BaseModel):
    target_identity_id: int
    reason: str

class AccountExceptionRequest(BaseModel):
    exception_type: str = "NAME_MISMATCH" # 'NAME_MISMATCH', 'SERVICE_ACCOUNT', 'EXTERNAL_VENDOR', 'LEGACY_EXCEPTION', 'OTHER'
    reason: str
    expires_at: Optional[datetime] = None

class AccountStatusUpdateRequest(BaseModel):
    is_active: bool
    reason: Optional[str] = "Individual system access update by administrator"
    is_status_locked: Optional[bool] = None

class AccountLockUpdateRequest(BaseModel):
    is_status_locked: bool
    reason: Optional[str] = "CIAM Admin authority lock toggled"

class AccountActionResponse(BaseModel):
    status: str
    message: str
    details: Optional[dict] = None

class AssignSpokeAppRequest(BaseModel):
    application_id: int
    app_username: Optional[str] = None
    app_group_name: Optional[str] = "Standard User"
    reason: Optional[str] = "มอบสิทธิ์ระบบลูกโดยผู้ดูแลระบบ"


class UserDetailResponse(BaseModel):
    user: UserListItem
    accounts: List[AppAccountSummary]

class SpokeProvisionTarget(BaseModel):
    application_id: int
    group_name: Optional[str] = None
    custom_username: Optional[str] = None

class UserCreateRequest(BaseModel):
    employee_id: Optional[str] = None
    username: str
    full_name: str
    email: Optional[str] = None
    department: Optional[str] = None
    telephone: Optional[str] = None
    telegram_id: Optional[str] = None
    create_in_ad: bool = False
    password: Optional[str] = None
    must_change_password: bool = True
    target_spokes: List[SpokeProvisionTarget] = []

class SpokeProvisionResult(BaseModel):
    application_id: int
    app_code: str
    app_name: str
    connector_type: str
    execution_mode: str
    success: bool
    status_code: Optional[int] = None
    message: str
    execution_time_ms: int

class UserCreateResponse(BaseModel):
    identity_id: int
    employee_id: Optional[str] = None
    username: str
    full_name: str
    department: Optional[str] = None
    ad_status: str
    overall_status: str
    temporary_password: Optional[str] = None
    must_change_password: Optional[bool] = None
    spoke_results: List[SpokeProvisionResult] = []

class UserActivateRequest(BaseModel):
    reason: str = "Employee reinstated / reactivated by HR"

class AppActivationResult(BaseModel):
    app_code: str
    app_name: str
    connector_type: str
    execution_mode: str
    status: str
    message: str
    http_code: Optional[int] = None
    execution_time_ms: int

class UserActivateResponse(BaseModel):
    identity_id: int
    username: str
    full_name: str
    ad_status: str
    overall_status: str
    checklist: List[AppActivationResult] = []

class LocalPortalAccountRequest(BaseModel):
    password: Optional[str] = None
    notes: Optional[str] = None
    must_change_password: bool = True

class LocalPortalAccountResponse(BaseModel):
    status: str
    message: str
    username: str
    full_name: str
    temporary_password: str
    role: str
    is_approved_exception: bool
    must_change_password: bool = True


