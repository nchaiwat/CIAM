from datetime import date, datetime
from typing import List, Optional
from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# On-Premise PowerShell Agent Ingestion Schemas
# ---------------------------------------------------------------------------

class AgentPermissionEntryIn(BaseModel):
    username: Optional[str] = None
    principal_name: str
    principal_sid: Optional[str] = None
    principal_type: Optional[str] = "USER"  # USER | ORPHAN_SID | SPECIAL_GROUP
    access_level: Optional[str] = None      # FULL_ACCESS | MODIFY | READ_ONLY | LIST_ONLY | DENY
    raw_rights: Optional[str] = None
    access_control_type: Optional[str] = "Allow"  # Allow | Deny
    access_source: Optional[str] = "DIRECT"       # DIRECT | GROUP
    via_group: Optional[str] = None
    is_inherited: bool = False
    share_permission: Optional[str] = None


class AgentFolderIn(BaseModel):
    share_name: Optional[str] = None
    root_folder_name: str
    folder_name: str
    folder_path: str
    parent_path: Optional[str] = None
    depth: int = Field(1, ge=1, le=2)
    entries: List[AgentPermissionEntryIn] = Field(default_factory=list)


class FileShareAgentSyncRequest(BaseModel):
    server_name: str = "wa-files"
    root_path: str = r"\\wa-files"
    agent_host: Optional[str] = None
    scan_duration_ms: Optional[int] = 0
    allow_empty_wipe: bool = False
    folders: List[AgentFolderIn] = Field(default_factory=list)


class FileShareAgentSyncResponse(BaseModel):
    status: str
    run_code: str
    is_baseline: bool
    total_folders: int
    total_entries: int
    total_unique_users: int
    granted_count: int
    revoked_count: int
    changed_count: int
    stale_risk_count: int
    orphan_sid_count: int
    message: str


# ---------------------------------------------------------------------------
# Admin-Only Configuration Schemas
# ---------------------------------------------------------------------------

class FileShareConfigOut(BaseModel):
    enabled: bool = True
    server_name: str = "wa-files"
    root_path: str = r"\\wa-files"
    max_depth: int = 2
    schedule_hint: str = "03:30"
    excluded_folders: List[str] = Field(default_factory=list)
    excluded_principals: List[str] = Field(default_factory=list)
    include_in_daily_digest: bool = True
    has_api_key: bool = False
    api_key_masked: str = ""
    last_sync_at: Optional[datetime] = None
    last_sync_status: Optional[str] = None
    last_sync_summary: Optional[str] = None


class FileShareConfigUpdate(BaseModel):
    enabled: Optional[bool] = None
    server_name: Optional[str] = None
    root_path: Optional[str] = None
    schedule_hint: Optional[str] = None
    excluded_folders: Optional[List[str]] = None
    excluded_principals: Optional[List[str]] = None
    include_in_daily_digest: Optional[bool] = None


class FileShareKeyRotateResponse(BaseModel):
    api_key: str
    api_key_masked: str
    message: str


# ---------------------------------------------------------------------------
# Console Query & Reporting Schemas
# ---------------------------------------------------------------------------

class FileShareSummaryOut(BaseModel):
    server_name: str
    root_path: str
    has_synced: bool
    last_sync_at: Optional[datetime] = None
    last_sync_status: Optional[str] = None
    last_sync_run_code: Optional[str] = None
    level1_folders_count: int = 0
    level2_folders_count: int = 0
    total_folders: int = 0
    total_permissions: int = 0
    total_unique_users: int = 0
    granted_24h: int = 0
    revoked_24h: int = 0
    level_changed_24h: int = 0
    folder_changes_24h: int = 0
    stale_risk_count: int = 0
    resigned_or_disabled_count: int = 0
    orphan_sid_count: int = 0
    everyone_write_count: int = 0
    direct_ace_count: int = 0


class FileShareFolderNodeOut(BaseModel):
    id: int
    server_name: str
    share_name: Optional[str] = None
    root_folder_name: str
    folder_name: str
    folder_path: str
    parent_path: Optional[str] = None
    depth: int
    is_active: bool
    user_count: int = 0
    direct_count: int = 0
    group_count: int = 0
    risk_count: int = 0
    orphan_count: int = 0
    has_custom_acl: bool = False
    last_seen_at: Optional[datetime] = None
    children: List["FileShareFolderNodeOut"] = Field(default_factory=list)


FileShareFolderNodeOut.model_rebuild()


class FileSharePermissionOut(BaseModel):
    id: int
    folder_id: int
    server_name: str
    root_folder_name: str
    folder_name: str
    folder_path: str
    depth: int
    principal_type: str
    username: Optional[str] = None
    principal_name: str
    principal_sid: Optional[str] = None
    identity_id: Optional[int] = None
    full_name: Optional[str] = None
    full_name_th: Optional[str] = None
    employee_id: Optional[str] = None
    department: Optional[str] = None
    is_active_in_ad: Optional[bool] = None
    hr_status: Optional[str] = None
    resignation_date: Optional[date] = None
    access_level: str
    raw_rights: Optional[str] = None
    access_source: str
    via_groups: List[str] = Field(default_factory=list)
    is_inherited: bool = False
    share_permission: Optional[str] = None
    risk_flags: List[str] = Field(default_factory=list)
    first_seen_at: Optional[datetime] = None
    last_seen_at: Optional[datetime] = None


class FileSharePermissionListOut(BaseModel):
    items: List[FileSharePermissionOut]
    total: int
    page: int
    page_size: int


class FileShareChangeOut(BaseModel):
    id: int
    sync_run_id: Optional[int] = None
    change_type: str
    server_name: str
    root_folder_name: str
    folder_path: str
    depth: int
    username: Optional[str] = None
    principal_name: str
    identity_id: Optional[int] = None
    previous_access_level: Optional[str] = None
    new_access_level: Optional[str] = None
    previous_source: Optional[str] = None
    new_source: Optional[str] = None
    via_groups: List[str] = Field(default_factory=list)
    summary_th: str
    detected_at: datetime


class FileShareChangeListOut(BaseModel):
    items: List[FileShareChangeOut]
    total: int
    page: int
    page_size: int


class FileShareSyncRunOut(BaseModel):
    id: int
    run_code: str
    server_name: str
    root_path: str
    agent_host: Optional[str] = None
    status: str
    is_baseline: bool
    total_folders: int
    total_entries: int
    total_unique_users: int
    granted_count: int
    revoked_count: int
    changed_count: int
    stale_risk_count: int
    orphan_sid_count: int
    duration_ms: int
    error_message: Optional[str] = None
    started_at: datetime
    completed_at: Optional[datetime] = None
