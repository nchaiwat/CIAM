from datetime import datetime, timezone
from sqlalchemy import BigInteger, Boolean, Column, DateTime, Integer, String, Text
from app.core.database import Base


class BackupRun(Base):
    """Tracks automated and manual encrypted database backups and off-site On-Premise pulls."""
    __tablename__ = "backup_runs"

    id = Column(Integer, primary_key=True, index=True)
    backup_code = Column(String(64), unique=True, index=True, nullable=False)
    filename = Column(String(255), unique=True, index=True, nullable=False)
    file_path = Column(String(500), nullable=False)
    storage_exists = Column(Boolean, default=True, nullable=False)
    status = Column(String(30), default="SUCCESS", index=True, nullable=False)  # SUCCESS | FAILED | PRUNED | DELETED

    triggered_by = Column(String(100), nullable=False)
    trigger_type = Column(String(30), default="MANUAL", nullable=False)  # MANUAL | AUTO_SCHEDULED
    db_engine = Column(String(30), nullable=False)  # postgresql | sqlite
    backup_method = Column(String(40), nullable=False)  # pg_dump | logical_snapshot | sqlite_backup

    is_encrypted = Column(Boolean, default=True, nullable=False)
    includes_oidc_keys = Column(Boolean, default=True, nullable=False)
    size_bytes = Column(BigInteger, default=0, nullable=False)
    sha256 = Column(String(64), nullable=True)
    table_count = Column(Integer, default=0, nullable=False)
    total_rows = Column(Integer, default=0, nullable=False)
    duration_ms = Column(Integer, default=0, nullable=False)
    error_message = Column(Text, nullable=True)

    last_pulled_at = Column(DateTime(timezone=True), nullable=True)
    last_pulled_by_ip = Column(String(50), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True, nullable=False)
