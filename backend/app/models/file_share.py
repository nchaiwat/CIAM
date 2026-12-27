from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from app.core.database import Base


class FileShareSyncRun(Base):
    """Audit record for each read-only snapshot received from the on-premise wa-files PowerShell agent."""
    __tablename__ = "file_share_sync_runs"

    id = Column(Integer, primary_key=True, index=True)
    run_code = Column(String(64), unique=True, index=True, nullable=False)
    server_name = Column(String(100), default="wa-files", index=True, nullable=False)
    root_path = Column(String(500), default=r"\\wa-files", nullable=False)
    agent_host = Column(String(150), nullable=True)
    status = Column(String(30), default="SUCCESS", nullable=False)  # SUCCESS, BLOCKED, FAILED
    is_baseline = Column(Boolean, default=False, nullable=False)

    total_folders = Column(Integer, default=0, nullable=False)
    total_entries = Column(Integer, default=0, nullable=False)
    total_unique_users = Column(Integer, default=0, nullable=False)
    granted_count = Column(Integer, default=0, nullable=False)
    revoked_count = Column(Integer, default=0, nullable=False)
    changed_count = Column(Integer, default=0, nullable=False)
    stale_risk_count = Column(Integer, default=0, nullable=False)
    orphan_sid_count = Column(Integer, default=0, nullable=False)
    duration_ms = Column(Integer, default=0, nullable=False)
    error_message = Column(Text, nullable=True)

    started_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)


class FileShareFolder(Base):
    """Tracked folder (Level 1 or Level 2) under \\\\wa-files."""
    __tablename__ = "file_share_folders"

    id = Column(Integer, primary_key=True, index=True)
    server_name = Column(String(100), default="wa-files", index=True, nullable=False)
    share_name = Column(String(150), nullable=True)
    root_folder_name = Column(String(255), index=True, nullable=False)
    folder_name = Column(String(255), nullable=False)
    folder_path = Column(String(500), unique=True, index=True, nullable=False)
    parent_path = Column(String(500), nullable=True)
    depth = Column(Integer, default=1, index=True, nullable=False)  # 1 or 2
    is_active = Column(Boolean, default=True, index=True, nullable=False)

    last_seen_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    permissions = relationship(
        "FileSharePermission",
        back_populates="folder",
        cascade="all, delete-orphan",
    )


class FileSharePermission(Base):
    """Normalized effective access entry per (folder, principal) supporting Direct ACE and AD Group expansion."""
    __tablename__ = "file_share_permissions"
    __table_args__ = (
        UniqueConstraint("folder_id", "principal_key", name="uq_file_share_perm_folder_principal"),
    )

    id = Column(Integer, primary_key=True, index=True)
    folder_id = Column(
        Integer,
        ForeignKey("file_share_folders.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    principal_key = Column(String(255), index=True, nullable=False)
    principal_type = Column(String(30), default="USER", nullable=False)  # USER | ORPHAN_SID | SPECIAL_GROUP
    username = Column(String(120), nullable=True, index=True)
    principal_name = Column(String(255), nullable=False)
    principal_sid = Column(String(120), nullable=True)
    identity_id = Column(
        Integer,
        ForeignKey("master_identities.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )

    access_level = Column(String(30), index=True, nullable=False)  # FULL_ACCESS | MODIFY | READ_ONLY | LIST_ONLY | DENY
    raw_rights = Column(String(255), nullable=True)
    access_source = Column(String(20), default="DIRECT", nullable=False)  # DIRECT | GROUP | BOTH
    via_groups = Column(Text, nullable=True)  # JSON list of AD group names
    is_inherited = Column(Boolean, default=False, nullable=False)
    share_permission = Column(String(30), nullable=True)
    risk_flags = Column(Text, nullable=True)  # JSON list of risk codes

    first_seen_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    last_seen_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    folder = relationship("FileShareFolder", back_populates="permissions")
    identity = relationship("MasterIdentity")


class FileShareChangeLog(Base):
    """Immutable diff log capturing GRANTED, REVOKED, LEVEL_CHANGED, FOLDER_ADDED, and FOLDER_REMOVED."""
    __tablename__ = "file_share_change_logs"

    id = Column(Integer, primary_key=True, index=True)
    sync_run_id = Column(
        Integer,
        ForeignKey("file_share_sync_runs.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    change_type = Column(String(30), index=True, nullable=False)  # GRANTED | REVOKED | LEVEL_CHANGED | FOLDER_ADDED | FOLDER_REMOVED
    server_name = Column(String(100), default="wa-files", index=True, nullable=False)
    root_folder_name = Column(String(255), index=True, nullable=False)
    folder_path = Column(String(500), index=True, nullable=False)
    depth = Column(Integer, default=1, nullable=False)

    username = Column(String(120), nullable=True, index=True)
    principal_name = Column(String(255), nullable=False)
    identity_id = Column(
        Integer,
        ForeignKey("master_identities.id", ondelete="SET NULL"),
        nullable=True,
    )

    previous_access_level = Column(String(30), nullable=True)
    new_access_level = Column(String(30), nullable=True)
    previous_source = Column(String(30), nullable=True)
    new_source = Column(String(30), nullable=True)
    via_groups = Column(Text, nullable=True)  # JSON list
    summary_th = Column(String(500), nullable=False)
    detected_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True, nullable=False)
