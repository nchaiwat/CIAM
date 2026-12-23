import csv
import hmac
import io
import json
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional, Tuple
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session
from sqlalchemy import desc, func, or_
from app.core.audit_events import (
    SEVERITY_LEVELS,
    get_event_definition,
    list_event_catalog,
    list_event_categories,
    resolve_event_metadata,
    scrub_sensitive_data,
)
from app.core.bot_defense import extract_client_ip, notification_rate_limiter, spoke_log_ingest_rate_limiter
from app.core.database import get_db
from app.api.deps import get_current_admin, require_system_admin
from app.models.application import ConnectedApplication
from app.models.user import AdminUser
from app.models.audit import IamAuditLog
from app.schemas.audit import (
    AuditLogListResponse,
    AuditLogMetaResponse,
    AuditLogOut,
    AuditLogSummaryStats,
    SiemConfigOut,
    SiemConfigUpdate,
    SiemTestRequest,
    SiemTestResponse,
    SpokeLogEventIn,
    SpokeLogIngestRequest,
    SpokeLogIngestResponse,
    ThreatDetectionConfigOut,
    ThreatDetectionConfigUpdate,
    ThreatTestAlertResponse,
)
from app.services.threat_detection_service import (
    collect_24h_threat_summary,
    load_threat_config,
    save_threat_config,
    send_test_threat_alert,
)
from app.services.siem_forwarder import (
    deliver_event_sync,
    format_event_cef,
    format_event_ecs_json,
    get_siem_config_for_ui,
    load_siem_config,
    save_siem_config,
    validate_siem_config_values,
)

BANGKOK_TZ = timezone(timedelta(hours=7))
MAX_SPOKE_LOG_BATCH = 100

router = APIRouter(prefix="/audit-logs", tags=["Audit Trail & Compliance"])
ingest_router = APIRouter(prefix="/logs", tags=["Centralized Spoke Log Ingestion"])


def _enrich_audit_log(log: IamAuditLog) -> AuditLogOut:
    src_code = (log.source_app_code or "CIAM").strip().upper()
    ev_def = get_event_definition(log.event_id, log.action_type, src_code)
    return AuditLogOut(
        id=log.id,
        event_id=log.event_id or ev_def["event_id"],
        event_category=log.event_category or ev_def["category"],
        event_label_th=ev_def["label_th"],
        event_label_en=ev_def["label_en"],
        windows_ref=ev_def.get("windows_ref"),
        severity=(log.severity or ev_def["default_severity"]).upper(),
        source_app_code=src_code,
        source_app_name=log.source_app_name or ("Central IAM" if src_code == "CIAM" else src_code),
        external_event_id=log.external_event_id,
        user_agent=log.user_agent,
        actor_username=log.actor_username,
        action_type=log.action_type,
        target_username=log.target_username,
        affected_app_code=log.affected_app_code,
        previous_status=log.previous_status,
        new_status=log.new_status,
        execution_mode=log.execution_mode,
        reason=log.reason,
        ip_address=log.ip_address,
        status=log.status,
        details=log.details,
        created_at=log.created_at,
    )


def _parse_date_bound(raw: Optional[str], *, end_of_day: bool = False) -> Optional[datetime]:
    if not raw or not raw.strip():
        return None
    s = raw.strip()
    try:
        if len(s) == 10:  # YYYY-MM-DD in Asia/Bangkok
            dt = datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=BANGKOK_TZ)
            if end_of_day:
                dt = dt.replace(hour=23, minute=59, second=59, microsecond=999999)
            return dt.astimezone(timezone.utc)
        parsed = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=BANGKOK_TZ)
        return parsed.astimezone(timezone.utc)
    except ValueError:
        return None


def _apply_audit_filters(
    query,
    *,
    search: Optional[str] = None,
    action_type: Optional[str] = None,
    status_filter: Optional[str] = None,
    source_app: Optional[str] = None,
    event_id: Optional[int] = None,
    category: Optional[str] = None,
    severity: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
):
    if search and search.strip():
        raw_search = search.strip()
        term = f"%{raw_search}%"
        conditions = [
            IamAuditLog.actor_username.ilike(term),
            IamAuditLog.target_username.ilike(term),
            IamAuditLog.reason.ilike(term),
            IamAuditLog.affected_app_code.ilike(term),
            IamAuditLog.action_type.ilike(term),
            IamAuditLog.ip_address.ilike(term),
            IamAuditLog.source_app_code.ilike(term),
            IamAuditLog.source_app_name.ilike(term),
            IamAuditLog.details.ilike(term),
        ]
        if raw_search.isdigit():
            conditions.append(IamAuditLog.event_id == int(raw_search))
        query = query.filter(or_(*conditions))

    if action_type and action_type.strip():
        query = query.filter(IamAuditLog.action_type == action_type.strip())

    if status_filter and status_filter.strip():
        query = query.filter(func.upper(IamAuditLog.status) == status_filter.strip().upper())

    if source_app and source_app.strip():
        src = source_app.strip().upper()
        if src == "CIAM":
            query = query.filter(or_(IamAuditLog.source_app_code.is_(None), func.upper(IamAuditLog.source_app_code) == "CIAM"))
        else:
            query = query.filter(func.upper(IamAuditLog.source_app_code) == src)

    if event_id is not None:
        query = query.filter(IamAuditLog.event_id == int(event_id))

    if category and category.strip():
        query = query.filter(func.upper(IamAuditLog.event_category) == category.strip().upper())

    if severity and severity.strip():
        query = query.filter(func.upper(IamAuditLog.severity) == severity.strip().upper())

    dt_from = _parse_date_bound(date_from, end_of_day=False)
    if dt_from is not None:
        query = query.filter(IamAuditLog.created_at >= dt_from)

    dt_to = _parse_date_bound(date_to, end_of_day=True)
    if dt_to is not None:
        query = query.filter(IamAuditLog.created_at <= dt_to)

    return query


@router.get("/meta", response_model=AuditLogMetaResponse)
def get_audit_log_metadata(
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    """Return Event ID catalog, categories, severity levels, and available source systems for filters."""
    sources_map: Dict[str, Dict[str, Any]] = {
        "CIAM": {"code": "CIAM", "name": "Central IAM (IdP)", "is_ciam": True}
    }

    apps = db.query(ConnectedApplication).order_by(ConnectedApplication.app_code.asc()).all()
    for a in apps:
        code = (a.app_code or "").strip().upper()
        if code and code not in sources_map:
            sources_map[code] = {"code": code, "name": a.app_name or code, "is_ciam": False}

    distinct_sources = (
        db.query(IamAuditLog.source_app_code, IamAuditLog.source_app_name)
        .filter(IamAuditLog.source_app_code.isnot(None))
        .distinct()
        .all()
    )
    for src_code, src_name in distinct_sources:
        code = (src_code or "").strip().upper()
        if code and code not in sources_map:
            sources_map[code] = {"code": code, "name": src_name or code, "is_ciam": code == "CIAM"}

    sources = [sources_map["CIAM"]] + sorted(
        [v for k, v in sources_map.items() if k != "CIAM"],
        key=lambda x: x["code"],
    )

    return AuditLogMetaResponse(
        event_catalog=list_event_catalog(),
        categories=list_event_categories(),
        severities=list(SEVERITY_LEVELS),
        sources=sources,
    )


@router.get("", response_model=AuditLogListResponse)
def list_audit_logs(
    search: Optional[str] = Query(None, description="Search actor, target, IP, reason, source, or Event ID"),
    action_type: Optional[str] = Query(None, description="Filter action: OFFBOARD_USER, ENABLE_USER, etc."),
    status: Optional[str] = Query(None, description="Filter status: SUCCESS, FAILED"),
    source_app: Optional[str] = Query(None, description="Filter source system: CIAM, IRM, QMS, etc."),
    event_id: Optional[int] = Query(None, description="Filter numeric Event ID (e.g. 4624, 4625, 4725)"),
    category: Optional[str] = Query(None, description="Filter category: AUTH, IDENTITY, POLICY, etc."),
    severity: Optional[str] = Query(None, description="Filter severity: INFO, LOW, MEDIUM, HIGH, CRITICAL"),
    date_from: Optional[str] = Query(None, description="Start date YYYY-MM-DD (Asia/Bangkok) or ISO8601"),
    date_to: Optional[str] = Query(None, description="End date YYYY-MM-DD (Asia/Bangkok) or ISO8601"),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin)
):
    """Retrieve paginated audit logs with Windows-aligned Event ID, source, category, and severity filters."""
    query = _apply_audit_filters(
        db.query(IamAuditLog),
        search=search,
        action_type=action_type,
        status_filter=status,
        source_app=source_app,
        event_id=event_id,
        category=category,
        severity=severity,
        date_from=date_from,
        date_to=date_to,
    )

    total = query.count()
    critical_high_count = query.filter(func.upper(IamAuditLog.severity).in_(["HIGH", "CRITICAL"])).count()
    failed_count = query.filter(func.upper(IamAuditLog.status).in_(["FAILED", "ERROR", "PARTIAL_FAILED"])).count()
    spoke_events_count = query.filter(
        IamAuditLog.source_app_code.isnot(None),
        func.upper(IamAuditLog.source_app_code) != "CIAM",
    ).count()

    items = (
        query.order_by(desc(IamAuditLog.created_at), desc(IamAuditLog.id))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    return AuditLogListResponse(
        items=[_enrich_audit_log(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
        summary=AuditLogSummaryStats(
            total=total,
            critical_high_count=critical_high_count,
            failed_count=failed_count,
            spoke_events_count=spoke_events_count,
        ),
    )


def _log_to_snapshot_dict(log: IamAuditLog) -> Dict[str, Any]:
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


def _build_export_response(logs: List[IamAuditLog], fmt: str) -> Response:
    fmt_low = (fmt or "csv").strip().lower()
    today_tag = datetime.now(BANGKOK_TZ).strftime("%Y%m%d")

    if fmt_low == "cef":
        lines = [format_event_cef(_log_to_snapshot_dict(log)) for log in logs]
        return Response(
            content="\n".join(lines),
            media_type="text/plain; charset=utf-8",
            headers={
                "Content-Disposition": f"attachment; filename=ciam_audit_logs_{today_tag}.cef",
                "Cache-Control": "no-store",
            },
        )

    if fmt_low == "json":
        payload = [format_event_ecs_json(_log_to_snapshot_dict(log)) for log in logs]
        return Response(
            content=json.dumps(payload, ensure_ascii=False, indent=2),
            media_type="application/json; charset=utf-8",
            headers={
                "Content-Disposition": f"attachment; filename=ciam_audit_logs_{today_tag}.json",
                "Cache-Control": "no-store",
            },
        )

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Log ID", "Event ID", "Category", "Severity", "Source System",
        "Timestamp (dd/mm/yyyy Asia/Bangkok)", "Actor", "Action", "Event Name",
        "Target User", "Affected App", "Previous Status", "New Status",
        "Execution Mode", "Reason", "Status", "IP Address", "External Event ID",
    ])
    for log in logs:
        src_code = (log.source_app_code or "CIAM").strip().upper()
        ev_def = get_event_definition(log.event_id, log.action_type, src_code)
        ts_str = ""
        if log.created_at:
            dt = log.created_at
            bkk_dt = dt.astimezone(BANGKOK_TZ) if dt.tzinfo else dt.replace(tzinfo=timezone.utc).astimezone(BANGKOK_TZ)
            ts_str = bkk_dt.strftime("%d/%m/%Y %H:%M:%S")
        writer.writerow([
            log.id,
            log.event_id or ev_def["event_id"],
            log.event_category or ev_def["category"],
            (log.severity or ev_def["default_severity"]).upper(),
            src_code,
            ts_str,
            log.actor_username,
            log.action_type,
            ev_def["label_en"],
            log.target_username,
            log.affected_app_code or "ALL",
            log.previous_status or "",
            log.new_status or "",
            log.execution_mode,
            log.reason or "",
            log.status,
            log.ip_address or "",
            log.external_event_id or "",
        ])

    return Response(
        content=output.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f"attachment; filename=ciam_audit_logs_{today_tag}.csv",
            "Cache-Control": "no-store",
        },
    )


@router.get("/export")
def export_audit_logs(
    format: str = Query("csv", description="Export format: csv, json (ECS), or cef"),
    search: Optional[str] = Query(None),
    action_type: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    source_app: Optional[str] = Query(None),
    event_id: Optional[int] = Query(None),
    category: Optional[str] = Query(None),
    severity: Optional[str] = Query(None),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    """Export filtered audit logs in CSV, ECS JSON, or CEF (SIEM) format."""
    query = _apply_audit_filters(
        db.query(IamAuditLog),
        search=search,
        action_type=action_type,
        status_filter=status,
        source_app=source_app,
        event_id=event_id,
        category=category,
        severity=severity,
        date_from=date_from,
        date_to=date_to,
    )
    logs = query.order_by(desc(IamAuditLog.created_at), desc(IamAuditLog.id)).limit(5000).all()
    return _build_export_response(logs, format)


@router.get("/export-csv")
def export_audit_logs_csv(
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin)
):
    """Export complete audit history to CSV file for ISO 27001 / PDPA compliance audit in Asia/Bangkok."""
    logs = db.query(IamAuditLog).order_by(desc(IamAuditLog.created_at), desc(IamAuditLog.id)).limit(5000).all()
    return _build_export_response(logs, "csv")


# ---------------------------------------------------------------------------
# External SIEM Forwarding Configuration (Strictly SUPER_ADMIN / ADMIN only)
# ---------------------------------------------------------------------------
@router.get("/siem-config", response_model=SiemConfigOut)
def get_siem_forwarding_config(
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_system_admin),
):
    """Retrieve External SIEM / Syslog forwarding configuration (Admin-only; secrets masked)."""
    return get_siem_config_for_ui(db)


@router.put("/siem-config", response_model=SiemConfigOut)
def update_siem_forwarding_config(
    payload: SiemConfigUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_system_admin),
):
    """Update External SIEM / Syslog forwarding configuration (Admin-only)."""
    updates = payload.model_dump(exclude_unset=True)
    try:
        updated = save_siem_config(db, updates)
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))

    db.add(
        IamAuditLog(
            actor_username=f"admin:{current_admin.username}",
            action_type="SIEM_CONFIG_UPDATED",
            target_username="SIEM_FORWARDER",
            affected_app_code="CIAM",
            execution_mode="GOVERNANCE",
            ip_address=extract_client_ip(request),
            status="SUCCESS",
            reason=f"Updated SIEM forwarding ({updated['protocol']} / {updated['payload_format']}, enabled={updated['enabled']})",
            details=json.dumps({
                "enabled": updated["enabled"],
                "protocol": updated["protocol"],
                "payload_format": updated["payload_format"],
                "host": updated["host"],
                "port": updated["port"],
                "webhook_url": updated["webhook_url"],
                "min_severity": updated["min_severity"],
                "forward_spoke_logs": updated["forward_spoke_logs"],
            }),
        )
    )
    db.commit()
    return updated


@router.post("/siem-config/test", response_model=SiemTestResponse)
def test_siem_forwarding_config(
    request: Request,
    payload: Optional[SiemTestRequest] = None,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_system_admin),
):
    """Send a single synthetic Event ID 5504 test log to verify External SIEM connectivity."""
    cfg = load_siem_config(db, use_cache=False)
    if payload:
        overrides = payload.model_dump(exclude_unset=True)
        for k, v in overrides.items():
            if k == "auth_token" and not (v or "").strip():
                continue
            if v is not None:
                cfg[k] = v

    # Force validation against SSRF & host/port constraints
    probe_cfg = dict(cfg)
    probe_cfg["enabled"] = True
    try:
        validated = validate_siem_config_values(probe_cfg)
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))

    sample_event = {
        "id": 0,
        "event_id": 5504,
        "event_category": "SYSTEM_ALERT",
        "severity": "INFO",
        "source_app_code": "CIAM",
        "source_app_name": "Central IAM",
        "actor_username": f"admin:{current_admin.username}",
        "action_type": "SIEM_TEST_DELIVERY",
        "target_username": "SIEM_FORWARDER",
        "affected_app_code": "CIAM",
        "execution_mode": "SIEM_TEST",
        "reason": "Window Asia Central IAM External SIEM connectivity test (v2.20.0)",
        "ip_address": extract_client_ip(request),
        "status": "SUCCESS",
        "created_at": datetime.now(timezone.utc),
    }

    ok, msg, latency_ms, formatted = deliver_event_sync(sample_event, validated)

    db.add(
        IamAuditLog(
            actor_username=f"admin:{current_admin.username}",
            action_type="SIEM_TEST_DELIVERY",
            target_username="SIEM_FORWARDER",
            affected_app_code="CIAM",
            execution_mode="SIEM_TEST",
            ip_address=extract_client_ip(request),
            status="SUCCESS" if ok else "FAILED",
            reason=f"SIEM test ({validated['protocol']}/{validated['payload_format']}): {msg}",
            details=json.dumps({
                "protocol": validated["protocol"],
                "payload_format": validated["payload_format"],
                "latency_ms": latency_ms,
                "success": ok,
            }),
        )
    )
    db.commit()

    return SiemTestResponse(
        success=ok,
        message=msg,
        latency_ms=latency_ms,
        protocol=validated["protocol"],
        payload_format=validated["payload_format"],
        sample_payload=formatted,
    )


# ---------------------------------------------------------------------------
# Suspicious Log / Threat Pattern Detection Config & Summary (Sprint 90)
# ---------------------------------------------------------------------------
@router.get("/threat-config", response_model=ThreatDetectionConfigOut)
def get_threat_detection_config(
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_system_admin),
):
    """Retrieve automated Threat Pattern Detection configuration (Admin-only)."""
    return load_threat_config(db, use_cache=False)


@router.put("/threat-config", response_model=ThreatDetectionConfigOut)
def update_threat_detection_config(
    payload: ThreatDetectionConfigUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_system_admin),
):
    """Update automated Threat Pattern Detection thresholds and alert routing (Admin-only)."""
    updated = save_threat_config(db, payload.model_dump(exclude_unset=True))
    db.add(
        IamAuditLog(
            actor_username=f"admin:{current_admin.username}",
            action_type="THREAT_CONFIG_UPDATED",
            target_username="THREAT_ENGINE",
            affected_app_code="CIAM",
            execution_mode="GOVERNANCE",
            ip_address=extract_client_ip(request),
            status="SUCCESS",
            reason=f"Updated Threat Detection config (enabled={updated['enabled']}, telegram={updated['notify_telegram']}, digest={updated['include_in_daily_digest']})",
            details=json.dumps(updated, ensure_ascii=False),
        )
    )
    db.commit()
    return updated


@router.get("/threat-summary")
def get_threat_detection_summary(
    hours: int = Query(24, ge=1, le=168),
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    """Return aggregated suspicious security patterns and top attacker IPs across CIAM + Spokes."""
    return collect_24h_threat_summary(db, hours=hours)


@router.post("/threat-config/test-alert", response_model=ThreatTestAlertResponse)
async def test_threat_detection_alert(
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_system_admin),
):
    """Dispatch a synthetic HIGH Threat Alert to Telegram Group + Admin Web Push."""
    allowed, _, retry_after = notification_rate_limiter.is_allowed(
        f"threat-test:{current_admin.username.lower()}"
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"ทดสอบส่ง Threat Alert ถี่เกินไป กรุณารอ {retry_after} วินาที",
            headers={"Retry-After": str(retry_after)},
        )
    return await send_test_threat_alert(db, triggered_by=current_admin.username)


# ---------------------------------------------------------------------------
# Centralized Spoke Log Ingestion (shared by POST /api/v1/logs/ingest & Mode C Agent)
# ---------------------------------------------------------------------------
def ingest_spoke_logs_for_app(
    db: Session,
    app: ConnectedApplication,
    events: List[SpokeLogEventIn],
    *,
    default_ip: Optional[str] = None,
    execution_mode: str = "SPOKE_INGEST",
) -> Tuple[int, int, int, List[int]]:
    """Persist a validated batch of audit events from a Spoke app with idempotency & secret redaction."""
    source_code = (app.app_code or "").strip().upper()
    source_name = (app.app_name or source_code).strip()[:120]

    accepted = 0
    deduplicated = 0
    rejected = 0
    inserted_event_ids: List[int] = []

    for ev in events:
        try:
            ext_id = ev.external_event_id.strip()[:120] if ev.external_event_id else None
            if ext_id:
                exists = (
                    db.query(IamAuditLog.id)
                    .filter(
                        IamAuditLog.source_app_code == source_code,
                        IamAuditLog.external_event_id == ext_id,
                    )
                    .first()
                )
                if exists:
                    deduplicated += 1
                    continue

            meta = resolve_event_metadata(
                action_type=ev.action_type,
                explicit_event_id=ev.event_id,
                status=ev.status,
                source_app_code=source_code,
                explicit_category=ev.category,
                explicit_severity=ev.severity,
            )

            details_str: Optional[str] = None
            if ev.details is not None:
                scrubbed = scrub_sensitive_data(ev.details)
                if isinstance(scrubbed, (dict, list)):
                    details_str = json.dumps(scrubbed, ensure_ascii=False)
                else:
                    details_str = str(scrubbed)

            occurred_at = ev.occurred_at or datetime.now(timezone.utc)
            if occurred_at.tzinfo is None:
                occurred_at = occurred_at.replace(tzinfo=timezone.utc)

            log_row = IamAuditLog(
                event_id=meta["event_id"],
                event_category=meta["event_category"],
                severity=meta["severity"],
                source_app_code=source_code,
                source_app_name=source_name,
                external_event_id=ext_id,
                user_agent=(ev.user_agent or "")[:255] or None,
                actor_username=ev.actor_username.strip()[:100],
                action_type=ev.action_type.strip().upper()[:50],
                target_username=(ev.target_username or ev.actor_username).strip()[:100],
                affected_app_code=app.app_code,
                previous_status=(ev.previous_status or "")[:50] or None,
                new_status=(ev.new_status or "")[:50] or None,
                execution_mode=execution_mode,
                reason=(ev.reason or "")[:2000] or None,
                ip_address=(ev.ip_address or default_ip or "")[:50] or None,
                status=(ev.status or "SUCCESS").strip().upper()[:20],
                details=details_str,
                created_at=occurred_at,
            )
            db.add(log_row)
            accepted += 1
            inserted_event_ids.append(meta["event_id"])
        except Exception:
            rejected += 1

    if accepted > 0:
        db.flush()

    return accepted, deduplicated, rejected, inserted_event_ids


@ingest_router.post("/ingest", response_model=SpokeLogIngestResponse)
def ingest_spoke_logs(
    payload: SpokeLogIngestRequest,
    request: Request,
    x_spoke_app_code: Optional[str] = Header(None, alias="X-Spoke-App-Code"),
    x_spoke_client_id: Optional[str] = Header(None, alias="X-Spoke-Client-ID"),
    x_management_api_key: Optional[str] = Header(None, alias="X-Management-API-Key"),
    x_spoke_api_key: Optional[str] = Header(None, alias="X-Spoke-API-Key"),
    db: Session = Depends(get_db),
):
    """
    Centralized Spoke Log Ingestion Endpoint (v2.20.0).
    Allows registered Spoke applications (Mode A/B/C) to ship security & audit events
    with Windows-aligned Event IDs into Central IAM.
    """
    app_code_raw = (x_spoke_app_code or payload.app_code or "").strip().lower()
    if not app_code_raw and not x_spoke_client_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="ต้องระบุ X-Spoke-App-Code หรือ app_code ของระบบลูก",
        )

    app = None
    if app_code_raw:
        app = db.query(ConnectedApplication).filter(
            func.lower(ConnectedApplication.app_code) == app_code_raw
        ).first()
    if not app and x_spoke_client_id:
        app = db.query(ConnectedApplication).filter(
            ConnectedApplication.client_id == x_spoke_client_id.strip()
        ).first()

    if not app:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Spoke application '{app_code_raw or x_spoke_client_id}' is not registered in Central IAM.",
        )

    if not app.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Spoke application '{app.app_code}' is disabled in Central IAM.",
        )

    provided_key = (x_management_api_key or x_spoke_api_key or "").strip()
    valid_keys = [k.strip() for k in (app.api_key, app.client_secret) if k and k.strip()]
    if not provided_key or not valid_keys or not any(hmac.compare_digest(provided_key, vk) for vk in valid_keys):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-Management-API-Key / X-Spoke-API-Key.",
        )

    allowed, _, retry_after = spoke_log_ingest_rate_limiter.is_allowed(f"spoke-log:{app.app_code.lower()}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Log ingestion rate limit exceeded for '{app.app_code}'. Retry after {retry_after}s.",
            headers={"Retry-After": str(retry_after)},
        )

    batch: List[SpokeLogEventIn] = []
    if payload.event is not None:
        batch.append(payload.event)
    if payload.events:
        batch.extend(payload.events)

    if not batch:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="ไม่พบรายการ Log (กรุณาส่งฟิลด์ event หรือ events)",
        )
    if len(batch) > MAX_SPOKE_LOG_BATCH:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"จำนวน Log ต่อคำขอต้องไม่เกิน {MAX_SPOKE_LOG_BATCH} รายการ",
        )

    client_ip = extract_client_ip(request)
    accepted, deduplicated, rejected, event_ids = ingest_spoke_logs_for_app(
        db=db,
        app=app,
        events=batch,
        default_ip=client_ip,
        execution_mode="SPOKE_INGEST",
    )
    db.commit()

    return SpokeLogIngestResponse(
        status="SUCCESS",
        source_app_code=app.app_code.upper(),
        accepted=accepted,
        deduplicated=deduplicated,
        rejected=rejected,
        event_ids=event_ids,
    )
