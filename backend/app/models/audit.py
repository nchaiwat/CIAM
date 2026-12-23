from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Text, DateTime, event
from sqlalchemy.orm import Session
from app.core.database import Base
from app.core.audit_events import resolve_event_metadata


class IamAuditLog(Base):
    __tablename__ = "iam_audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    event_id = Column(Integer, nullable=True, index=True)                          # Windows-aligned numeric Event ID (e.g. 4624, 4625, 4725)
    event_category = Column(String(40), nullable=True, index=True)               # 'AUTH', 'IDENTITY', 'POLICY', 'WEBAUTHN', 'SYNC', 'HR_GOVERNANCE', 'SYSTEM_ALERT', 'SPOKE_APP'
    severity = Column(String(20), nullable=True, default="INFO", index=True)     # 'INFO', 'LOW', 'MEDIUM', 'HIGH', 'CRITICAL'
    source_app_code = Column(String(50), nullable=True, default="CIAM", index=True)  # 'CIAM' or Spoke app_code uppercase (e.g. 'IRM', 'QMS')
    source_app_name = Column(String(120), nullable=True, default="Central IAM")
    external_event_id = Column(String(120), nullable=True, index=True)           # Idempotency key supplied by Spoke systems
    user_agent = Column(String(255), nullable=True)

    actor_username = Column(String(100), nullable=False)                         # Admin/User username who triggered action
    action_type = Column(String(50), nullable=False)                             # 'OFFBOARD_USER', 'ENABLE_USER', 'RPA_TASK_TRIGGERED', 'SYNC'
    target_username = Column(String(100), nullable=False)                        # Target employee sAMAccountName
    affected_app_code = Column(String(50), nullable=True)                        # 'ALL', 'irm', 'qms', 'ad', 'legacy_erp'
    previous_status = Column(String(50), nullable=True)                          # e.g. 'ACTIVE'
    new_status = Column(String(50), nullable=True)                               # e.g. 'DISABLED'
    execution_mode = Column(String(50), default="SYNC_REST", nullable=False)     # 'SYNC_REST', 'ASYNC_RPA', 'AD_LDAP', 'SPOKE_INGEST'
    reason = Column(Text, nullable=True)                                         # e.g. 'Resigned', 'Terminated'
    ip_address = Column(String(50), nullable=True)                              # IP address of actor
    status = Column(String(20), nullable=False)                                  # 'SUCCESS', 'QUEUED', 'PARTIAL_FAILED', 'FAILED'
    details = Column(Text, nullable=True)                                        # Additional JSON / error details
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)


@event.listens_for(IamAuditLog, "before_insert")
def _populate_audit_event_metadata(mapper, connection, target: IamAuditLog):
    """Auto-enrich every inserted audit log with standard Event ID, category, severity, and source."""
    if not target.source_app_code:
        target.source_app_code = "CIAM"
    else:
        target.source_app_code = str(target.source_app_code).strip().upper()[:50]

    if not target.source_app_name:
        target.source_app_name = "Central IAM" if target.source_app_code == "CIAM" else target.source_app_code
    else:
        target.source_app_name = str(target.source_app_name).strip()[:120]

    meta = resolve_event_metadata(
        action_type=target.action_type or "UNKNOWN",
        explicit_event_id=target.event_id,
        status=target.status,
        source_app_code=target.source_app_code,
        explicit_category=target.event_category,
        explicit_severity=target.severity,
    )
    target.event_id = meta["event_id"]
    target.event_category = meta["event_category"]
    target.severity = meta["severity"]


def _snapshot_audit_log(log: IamAuditLog) -> dict:
    return {
        "id": log.id,
        "event_id": log.event_id,
        "event_category": log.event_category,
        "severity": log.severity,
        "source_app_code": log.source_app_code or "CIAM",
        "source_app_name": log.source_app_name or "Central IAM",
        "external_event_id": log.external_event_id,
        "user_agent": log.user_agent,
        "actor_username": log.actor_username,
        "action_type": log.action_type,
        "target_username": log.target_username,
        "affected_app_code": log.affected_app_code,
        "previous_status": log.previous_status,
        "new_status": log.new_status,
        "execution_mode": log.execution_mode,
        "reason": log.reason,
        "ip_address": log.ip_address,
        "status": log.status,
        "details": log.details,
        "created_at": log.created_at,
    }


@event.listens_for(Session, "after_flush")
def _capture_new_audit_logs_for_siem(session: Session, flush_context):
    """Stage plain-dict snapshots of newly flushed IamAuditLog rows for post-commit SIEM forwarding."""
    pending = session.info.setdefault("_pending_siem_events", [])
    for obj in session.new:
        if isinstance(obj, IamAuditLog):
            if (obj.action_type or "").upper() == "SIEM_FORWARD_FAILED":
                continue
            pending.append(_snapshot_audit_log(obj))


@event.listens_for(Session, "after_commit")
def _dispatch_staged_siem_events(session: Session):
    """Enqueue staged audit log snapshots to SIEM forwarder and Threat Detection engine after commit."""
    pending = session.info.pop("_pending_siem_events", None)
    if not pending:
        return
    try:
        from app.services.siem_forwarder import enqueue_siem_events
        enqueue_siem_events(pending)
    except Exception:
        pass
    try:
        from app.services.threat_detection_service import enqueue_threat_detection
        enqueue_threat_detection(pending)
    except Exception:
        pass


@event.listens_for(Session, "after_rollback")
def _clear_staged_siem_events(session: Session):
    session.info.pop("_pending_siem_events", None)
