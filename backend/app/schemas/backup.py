from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class BackupConfigOut(BaseModel):
    enabled: bool = False
    schedule_time: str = "02:30"
    retention_count: int = 14
    encrypt_backups: bool = True
    include_oidc_keys: bool = True
    notify_telegram: bool = True
    notify_web_push_on_failure: bool = True
    pull_api_enabled: bool = True
    has_pull_api_key: bool = False
    pull_api_key_masked: str = ""
    has_passphrase: bool = False
    passphrase_masked: str = ""
    backup_dir: str = ""
    last_run_at: Optional[str] = None
    last_status: Optional[str] = None
    last_summary: Optional[str] = None
    last_scheduled_date: Optional[str] = None
    next_run_at: Optional[str] = None


class BackupConfigUpdate(BaseModel):
    enabled: Optional[bool] = None
    schedule_time: Optional[str] = None
    retention_count: Optional[int] = Field(None, ge=3, le=90)
    encrypt_backups: Optional[bool] = None
    include_oidc_keys: Optional[bool] = None
    notify_telegram: Optional[bool] = None
    notify_web_push_on_failure: Optional[bool] = None
    pull_api_enabled: Optional[bool] = None
    passphrase: Optional[str] = None


class BackupRunOut(BaseModel):
    id: int
    backup_code: str
    filename: str
    storage_exists: bool
    status: str
    triggered_by: str
    trigger_type: str
    db_engine: str
    backup_method: str
    is_encrypted: bool
    includes_oidc_keys: bool
    size_bytes: int
    sha256: Optional[str] = None
    table_count: int
    total_rows: int
    duration_ms: int
    error_message: Optional[str] = None
    last_pulled_at: Optional[datetime] = None
    last_pulled_by_ip: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class BackupOverviewResponse(BaseModel):
    config: BackupConfigOut
    total_stored_backups: int
    total_stored_bytes: int
    latest_backup: Optional[BackupRunOut] = None
    runs: List[BackupRunOut] = []


class BackupKeyRotateResponse(BaseModel):
    api_key: str
    api_key_masked: str
    message: str


class BackupPassphraseRotateResponse(BaseModel):
    passphrase: str
    passphrase_masked: str
    message: str


class BackupPullLatestOut(BaseModel):
    backup_code: str
    filename: str
    sha256: Optional[str] = None
    size_bytes: int
    is_encrypted: bool
    includes_oidc_keys: bool
    backup_method: str
    created_at: datetime
