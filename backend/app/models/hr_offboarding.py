from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Boolean, DateTime, Date, Text, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship
from app.core.database import Base


class HrResignationBatch(Base):
    __tablename__ = "hr_resignation_batches"

    id = Column(Integer, primary_key=True, index=True)
    batch_code = Column(String(50), unique=True, index=True, nullable=False)
    source_type = Column(String(50), default="HUMANSOFT_EXCEL", nullable=False)
    filename = Column(String(255), nullable=False)
    uploaded_by = Column(String(100), nullable=False)
    total_rows = Column(Integer, default=0, nullable=False)
    matched_exact_count = Column(Integer, default=0, nullable=False)
    needs_review_count = Column(Integer, default=0, nullable=False)
    unmatched_count = Column(Integer, default=0, nullable=False)
    auto_blocked_count = Column(Integer, default=0, nullable=False)
    scheduled_count = Column(Integer, default=0, nullable=False)
    circuit_breaker_triggered = Column(Boolean, default=False, nullable=False)
    column_mapping_json = Column(Text, nullable=True)
    available_headers_json = Column(Text, nullable=True)
    status = Column(String(30), default="PREVIEW", nullable=False)  # 'PREVIEW', 'COMMITTED', 'BLOCKED_BY_GUARD'
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    committed_at = Column(DateTime(timezone=True), nullable=True)

    records = relationship("HrResignationRecord", back_populates="batch", cascade="all, delete-orphan")


class HrResignationRecord(Base):
    __tablename__ = "hr_resignation_records"

    id = Column(Integer, primary_key=True, index=True)
    batch_id = Column(Integer, ForeignKey("hr_resignation_batches.id", ondelete="CASCADE"), nullable=False, index=True)
    row_number = Column(Integer, nullable=False)
    employee_id_raw = Column(String(80), nullable=True)
    first_name_th = Column(String(150), nullable=True)
    last_name_th = Column(String(150), nullable=True)
    full_name_th = Column(String(250), nullable=True)
    department_raw = Column(String(150), nullable=True)
    resignation_date = Column(Date, nullable=True)
    resignation_date_raw = Column(String(100), nullable=True)
    match_confidence = Column(Integer, default=0, nullable=False)  # 100, 70, 0
    match_method = Column(String(40), default="UNMATCHED", nullable=False)  # 'EMPLOYEE_ID', 'THAI_FULL_NAME', 'SUGGESTED', 'MANUAL_LINK', 'UNMATCHED'
    matched_identity_id = Column(Integer, ForeignKey("master_identities.id", ondelete="SET NULL"), nullable=True, index=True)
    matched_username = Column(String(100), nullable=True)
    suggested_candidates_json = Column(Text, nullable=True)
    enforcement_status = Column(String(40), default="PENDING_PREVIEW", nullable=False)
    sso_blocked = Column(Boolean, default=False, nullable=False)
    spokes_disabled_count = Column(Integer, default=0, nullable=False)
    spokes_queued_count = Column(Integer, default=0, nullable=False)
    spokes_failed_count = Column(Integer, default=0, nullable=False)
    enforcement_details_json = Column(Text, nullable=True)
    enforced_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    batch = relationship("HrResignationBatch", back_populates="records")


class HrEmployeeSnapshot(Base):
    __tablename__ = "hr_employee_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "provider",
            "company_id",
            "hr_external_id",
            "employee_code",
            name="uq_hr_snapshot_company_ext_code",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    provider = Column(String(40), default="HUMANSOFT", nullable=False, index=True)
    company_id = Column(String(100), nullable=False, index=True)
    hr_external_id = Column(String(100), nullable=False, index=True)
    employee_code = Column(String(80), nullable=False, index=True)
    first_name_th = Column(String(150), nullable=True)
    last_name_th = Column(String(150), nullable=True)
    full_name_th = Column(String(250), nullable=True)
    sys_del_flag = Column(String(5), default="N", nullable=False, index=True)  # 'N' (active), 'Y' (resigned)
    begin_dt = Column(Date, nullable=True)
    effective_dt = Column(Date, nullable=True)
    signout_dt = Column(Date, nullable=True, index=True)
    info_fetched_at = Column(DateTime(timezone=True), nullable=True)
    matched_identity_id = Column(Integer, ForeignKey("master_identities.id", ondelete="SET NULL"), nullable=True, index=True)
    link_status = Column(String(30), default="UNLINKED", nullable=False, index=True)  # UNLINKED, NEEDS_REVIEW, CONFIRMED, IGNORED
    link_confirmed_by = Column(String(100), nullable=True)
    link_confirmed_at = Column(DateTime(timezone=True), nullable=True)
    anomaly_status = Column(String(30), default="NONE", nullable=False, index=True)  # NONE, PENDING_DISABLE, NEW_HIRE, REHIRE_CONFLICT, EXCEPTION_EXEMPT, DISMISSED, RESOLVED
    anomaly_reason = Column(String(255), nullable=True)
    last_alerted_at = Column(DateTime(timezone=True), nullable=True)
    first_seen_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    last_synced_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
    raw_payload_json = Column(Text, nullable=True)


class HrApiSyncRun(Base):
    __tablename__ = "hr_api_sync_runs"

    id = Column(Integer, primary_key=True, index=True)
    run_code = Column(String(60), unique=True, index=True, nullable=False)
    provider = Column(String(40), default="HUMANSOFT", nullable=False, index=True)
    environment = Column(String(20), default="PROD", nullable=False)
    triggered_by = Column(String(100), nullable=False)
    status = Column(String(30), default="SUCCESS", nullable=False, index=True)  # SUCCESS, ABORTED_INCOMPLETE, RATE_LIMITED, FAILED
    active_fetched = Column(Integer, default=0, nullable=False)
    resigned_fetched = Column(Integer, default=0, nullable=False)
    info_calls_count = Column(Integer, default=0, nullable=False)
    pending_disable_count = Column(Integer, default=0, nullable=False)
    new_hire_count = Column(Integer, default=0, nullable=False)
    rehire_conflict_count = Column(Integer, default=0, nullable=False)
    exception_exempt_count = Column(Integer, default=0, nullable=False)
    needs_review_count = Column(Integer, default=0, nullable=False)
    is_baseline = Column(Boolean, default=False, nullable=False)
    error_message = Column(Text, nullable=True)
    rate_limit_json = Column(Text, nullable=True)
    summary_json = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    finished_at = Column(DateTime(timezone=True), nullable=True)
