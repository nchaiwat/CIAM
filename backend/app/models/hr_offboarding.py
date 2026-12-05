from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Boolean, DateTime, Date, Text, ForeignKey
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
