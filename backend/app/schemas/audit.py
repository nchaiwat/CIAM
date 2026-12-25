from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class AuditLogBase(BaseModel):
    id: int
    event_id: Optional[int] = None
    event_category: Optional[str] = None
    event_label_th: Optional[str] = None
    event_label_en: Optional[str] = None
    windows_ref: Optional[str] = None
    severity: str = "INFO"
    source_app_code: str = "CIAM"
    source_app_name: str = "Central IAM"
    external_event_id: Optional[str] = None
    user_agent: Optional[str] = None
    actor_username: str
    action_type: str
    target_username: str
    affected_app_code: Optional[str] = None
    previous_status: Optional[str] = None
    new_status: Optional[str] = None
    execution_mode: str
    reason: Optional[str] = None
    ip_address: Optional[str] = None
    status: str
    details: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class RelatedAuditLogOut(AuditLogBase):
    relation_reasons: List[str] = Field(default_factory=list)
    time_delta_seconds: int = 0


class AuditLogOut(AuditLogBase):
    related_events: List[RelatedAuditLogOut] = Field(default_factory=list)
    related_count: int = 0


class AuditLogRelatedResponse(BaseModel):
    anchor: AuditLogOut
    window_minutes: int
    correlation_criteria: List[str] = Field(default_factory=list)
    total_related: int = 0
    related_events: List[RelatedAuditLogOut] = Field(default_factory=list)


class AuditLogSummaryStats(BaseModel):
    total: int = 0
    critical_high_count: int = 0
    failed_count: int = 0
    spoke_events_count: int = 0


class AuditLogListResponse(BaseModel):
    items: List[AuditLogOut]
    total: int
    page: int
    page_size: int
    summary: Optional[AuditLogSummaryStats] = None


class AuditEventDefOut(BaseModel):
    event_id: int
    code: str
    category: str
    category_th: str
    label_th: str
    label_en: str
    default_severity: str
    windows_ref: Optional[str] = None


class AuditCategoryOut(BaseModel):
    code: str
    label_th: str


class AuditSourceOut(BaseModel):
    code: str
    name: str
    is_ciam: bool = False


class AuditLogMetaResponse(BaseModel):
    event_catalog: List[AuditEventDefOut]
    categories: List[AuditCategoryOut]
    severities: List[str]
    sources: List[AuditSourceOut]


class SpokeLogEventIn(BaseModel):
    event_id: Optional[int] = Field(None, ge=1, le=99999)
    action_type: str = Field(..., min_length=1, max_length=50)
    category: Optional[str] = Field(None, max_length=40)
    severity: Optional[str] = Field(None, max_length=20)
    actor_username: str = Field(..., min_length=1, max_length=100)
    target_username: Optional[str] = Field(None, max_length=100)
    status: str = Field("SUCCESS", max_length=20)
    reason: Optional[str] = Field(None, max_length=2000)
    ip_address: Optional[str] = Field(None, max_length=50)
    user_agent: Optional[str] = Field(None, max_length=255)
    previous_status: Optional[str] = Field(None, max_length=50)
    new_status: Optional[str] = Field(None, max_length=50)
    external_event_id: Optional[str] = Field(None, max_length=120)
    occurred_at: Optional[datetime] = None
    details: Optional[Any] = None


class SpokeLogIngestRequest(BaseModel):
    app_code: Optional[str] = Field(None, max_length=50)
    event: Optional[SpokeLogEventIn] = None
    events: Optional[List[SpokeLogEventIn]] = None


class SpokeLogIngestResponse(BaseModel):
    status: str
    source_app_code: str
    accepted: int
    deduplicated: int
    rejected: int
    event_ids: List[int] = []


class SiemTelemetryOut(BaseModel):
    total_forwarded: int = 0
    total_failed: int = 0
    last_forwarded_at: Optional[str] = None
    last_error: Optional[str] = None


class SiemConfigOut(BaseModel):
    enabled: bool = False
    protocol: str = "SYSLOG_UDP"
    payload_format: str = "CEF"
    host: str = ""
    port: int = 514
    webhook_url: str = ""
    auth_header_name: str = "Authorization"
    has_auth_token: bool = False
    auth_token_masked: str = ""
    verify_tls: bool = True
    min_severity: str = "INFO"
    forward_spoke_logs: bool = True
    include_event_ids: List[int] = []
    timeout_seconds: float = 3.0
    facility: int = 10
    telemetry: SiemTelemetryOut = Field(default_factory=SiemTelemetryOut)


class SiemConfigUpdate(BaseModel):
    enabled: Optional[bool] = None
    protocol: Optional[str] = None
    payload_format: Optional[str] = None
    host: Optional[str] = None
    port: Optional[int] = Field(None, ge=1, le=65535)
    webhook_url: Optional[str] = None
    auth_header_name: Optional[str] = None
    auth_token: Optional[str] = None
    verify_tls: Optional[bool] = None
    min_severity: Optional[str] = None
    forward_spoke_logs: Optional[bool] = None
    include_event_ids: Optional[List[int]] = None
    timeout_seconds: Optional[float] = Field(None, ge=1.0, le=15.0)
    facility: Optional[int] = Field(None, ge=0, le=23)


class SiemTestRequest(BaseModel):
    protocol: Optional[str] = None
    payload_format: Optional[str] = None
    host: Optional[str] = None
    port: Optional[int] = Field(None, ge=1, le=65535)
    webhook_url: Optional[str] = None
    auth_header_name: Optional[str] = None
    auth_token: Optional[str] = None
    verify_tls: Optional[bool] = None
    timeout_seconds: Optional[float] = Field(None, ge=1.0, le=15.0)
    facility: Optional[int] = Field(None, ge=0, le=23)


class SiemTestResponse(BaseModel):
    success: bool
    message: str
    latency_ms: int
    protocol: str
    payload_format: str
    sample_payload: str


class ThreatDetectionConfigOut(BaseModel):
    enabled: bool = True
    notify_telegram: bool = True
    notify_web_push: bool = True
    include_in_daily_digest: bool = True
    cooldown_minutes: int = 15
    brute_force_threshold: int = 5
    brute_force_window_minutes: int = 5
    password_spray_user_threshold: int = 3
    password_spray_window_minutes: int = 10
    enable_brute_force_then_success: bool = True
    enable_critical_event_alerts: bool = True
    enable_sensitive_admin_alerts: bool = True
    enable_resigned_probing_alert: bool = True
    enable_off_hours_admin_login: bool = True
    business_hours_start: int = 6
    business_hours_end: int = 22


class ThreatDetectionConfigUpdate(BaseModel):
    enabled: Optional[bool] = None
    notify_telegram: Optional[bool] = None
    notify_web_push: Optional[bool] = None
    include_in_daily_digest: Optional[bool] = None
    cooldown_minutes: Optional[int] = Field(None, ge=1, le=120)
    brute_force_threshold: Optional[int] = Field(None, ge=3, le=50)
    brute_force_window_minutes: Optional[int] = Field(None, ge=1, le=60)
    password_spray_user_threshold: Optional[int] = Field(None, ge=2, le=30)
    password_spray_window_minutes: Optional[int] = Field(None, ge=1, le=60)
    enable_brute_force_then_success: Optional[bool] = None
    enable_critical_event_alerts: Optional[bool] = None
    enable_sensitive_admin_alerts: Optional[bool] = None
    enable_resigned_probing_alert: Optional[bool] = None
    enable_off_hours_admin_login: Optional[bool] = None
    business_hours_start: Optional[int] = Field(None, ge=0, le=23)
    business_hours_end: Optional[int] = Field(None, ge=0, le=23)


class ThreatTestAlertResponse(BaseModel):
    success: bool
    partial_failed: bool = False
    summary: str
    recipients_count: int = 0
    success_deliveries: int = 0
    deliveries: List[Dict[str, Any]] = []
    errors: List[str] = []
