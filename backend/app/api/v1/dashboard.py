from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import HTMLResponse
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from sqlalchemy import desc
from app.core.database import get_db
from app.api.deps import ADMIN_ONLY_ROLES, get_current_admin, require_admin_write, require_system_admin
from app.core.bot_defense import notification_rate_limiter
from app.services.network_service import get_client_ip
from app.models.user import AdminUser
from app.models.identity import MasterIdentity
from app.models.mapping import AppAccountMapping
from app.models.application import ConnectedApplication
from app.models.audit import IamAuditLog
from app.services.reconciliation import find_account_discrepancies
from app.services.account_change_report_service import (
    build_account_change_report,
    build_account_changes_export_csv,
    build_account_changes_export_xlsx,
)
from app.services.daily_digest_service import (
    DIRECT_INFRA_CODES,
    DIRECT_INFRA_CONNECTORS,
    _is_framework_version_latest,
    _normalize_framework_version,
)
from app.schemas.application import CURRENT_SPOKE_FRAMEWORK_VERSION
from app.schemas.dashboard import (
    DashboardSummaryResponse,
    KpiMetrics,
    ActivityItem,
    SpokeFrameworkItem,
    FrameworkComplianceSummary,
    AccountChangeReportResponse,
)

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


def _version_sort_key(ver: str | None) -> tuple[int, ...]:
    """Parse dotted numeric version parts safely for descending comparison."""
    if not ver:
        return (0,)
    parts: list[int] = []
    for token in str(ver).split("."):
        digits = "".join(ch for ch in token if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts) or (0,)


@router.get("/summary", response_model=DashboardSummaryResponse)
def get_dashboard_summary(
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin)
):
    """Retrieve high-level KPI metrics, ghost account warnings, framework compliance, and recent activity logs."""
    total_identities = db.query(MasterIdentity).count()
    active_ad = db.query(MasterIdentity).filter(MasterIdentity.is_active_in_ad == True).count()
    deprovisioned = db.query(MasterIdentity).filter(MasterIdentity.is_active_in_ad == False).count()

    active_apps = (
        db.query(ConnectedApplication)
        .filter(ConnectedApplication.is_active == True)
        .order_by(ConnectedApplication.id.asc())
        .all()
    )
    total_apps = len(active_apps)
    online_apps = sum(1 for a in active_apps if a.health_status == "ONLINE")
    # If not yet checked, assume active ones are online
    if online_apps == 0 and total_apps > 0:
        online_apps = total_apps

    latest_fw = _normalize_framework_version(CURRENT_SPOKE_FRAMEWORK_VERSION)
    sso_spokes: list[SpokeFrameworkItem] = []
    compliant_count = 0
    outdated_count = 0
    unknown_count = 0

    for a in active_apps:
        is_direct_infra = (
            ((a.app_code or "").strip().lower() in DIRECT_INFRA_CODES)
            or ((a.connector_type or "").strip().upper() in DIRECT_INFRA_CONNECTORS)
        )
        if is_direct_infra:
            continue

        raw_fw = _normalize_framework_version(getattr(a, "spoke_framework_version", None))
        if not raw_fw:
            framework_status = "UNKNOWN"
            reported_version = None
            is_latest = False
            unknown_count += 1
        elif _is_framework_version_latest(raw_fw, latest_fw):
            framework_status = "LATEST"
            reported_version = raw_fw
            is_latest = True
            compliant_count += 1
        else:
            framework_status = "OUTDATED"
            reported_version = raw_fw
            is_latest = False
            outdated_count += 1

        sso_spokes.append(
            SpokeFrameworkItem(
                id=a.id,
                app_code=a.app_code,
                app_name=a.app_name,
                connector_type=a.connector_type,
                health_status=a.health_status or "UNKNOWN",
                sso_enabled=bool(a.sso_enabled),
                spoke_sso_status=a.spoke_sso_status or "UNKNOWN",
                reported_version=reported_version,
                framework_status=framework_status,
                is_latest=is_latest,
            )
        )

    status_rank = {"LATEST": 0, "OUTDATED": 1, "UNKNOWN": 2}
    sso_spokes.sort(
        key=lambda s: (
            status_rank.get(s.framework_status, 9),
            tuple(-x for x in _version_sort_key(s.reported_version)),
            (s.app_name or "").lower(),
        )
    )
    total_sso_spokes = len(sso_spokes)
    compliance_rate = round((compliant_count / total_sso_spokes) * 100) if total_sso_spokes > 0 else 0

    discrepancies = find_account_discrepancies(db)

    recent_logs = (
        db.query(IamAuditLog)
        .order_by(desc(IamAuditLog.created_at))
        .limit(10)
        .all()
    )

    activities = [
        ActivityItem(
            id=log.id,
            actor_username=log.actor_username,
            action_type=log.action_type,
            target_username=log.target_username,
            affected_app_code=log.affected_app_code,
            execution_mode=log.execution_mode,
            status=log.status,
            created_at=log.created_at
        )
        for log in recent_logs
    ]

    return DashboardSummaryResponse(
        kpi=KpiMetrics(
            total_identities=total_identities,
            active_accounts=active_ad,
            deprovisioned_accounts=deprovisioned,
            connected_systems_online=online_apps,
            connected_systems_total=total_apps,
            ghost_accounts_count=len(discrepancies)
        ),
        discrepancies=discrepancies,
        recent_activities=activities,
        framework_compliance=FrameworkComplianceSummary(
            latest_version=latest_fw or CURRENT_SPOKE_FRAMEWORK_VERSION,
            total_sso_spokes=total_sso_spokes,
            compliant_count=compliant_count,
            outdated_count=outdated_count,
            unknown_count=unknown_count,
            compliance_rate=compliance_rate,
            spokes=sso_spokes,
        ),
    )


@router.get("/account-changes", response_model=AccountChangeReportResponse)
def get_account_change_report(
    range: str = Query(
        "since_yesterday",
        pattern="^(since_yesterday|last_24h|today|yesterday_only|last_7d)$",
    ),
    category: str = Query("ALL"),
    app_code: str | None = Query(None),
    source: str = Query("ALL"),
    q: str | None = Query(None),
    include_file_share: bool = Query(True),
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    """Retrieve unified Account & File Share change report (excludes Spoke server On/Off status)."""
    report = build_account_change_report(
        db=db,
        range_key=range,
        category=category,
        app_code=app_code,
        source=source,
        q=q,
        include_file_share=include_file_share,
    )
    return AccountChangeReportResponse(**report)


@router.get("/account-changes/export")
def export_account_change_report(
    request: Request,
    format: str = Query("xlsx", pattern="^(xlsx|csv)$"),
    range: str = Query(
        "since_yesterday",
        pattern="^(since_yesterday|last_24h|today|yesterday_only|last_7d)$",
    ),
    category: str = Query("ALL"),
    app_code: str | None = Query(None),
    source: str = Query("ALL"),
    q: str | None = Query(None),
    include_file_share: bool = Query(True),
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    """Export unified Account & File Share change report as Excel (.xlsx) or UTF-8 BOM CSV."""
    report = build_account_change_report(
        db=db,
        range_key=range,
        category=category,
        app_code=app_code,
        source=source,
        q=q,
        include_file_share=include_file_share,
    )
    date_tag = datetime.now(timezone.utc).strftime("%Y%m%d")
    client_ip = get_client_ip(request)
    db.add(IamAuditLog(
        actor_username=current_admin.username,
        action_type="ACCOUNT_CHANGE_REPORT_EXPORT",
        target_username=range,
        affected_app_code="CIAM",
        execution_mode="EXPORT",
        ip_address=client_ip,
        status="SUCCESS",
        reason=(
            f"ส่งออกรายงานความเคลื่อนไหวบัญชี & File Share ({format.upper()}) "
            f"ช่วง={range} หมวด={category} ระบบ={app_code or 'ALL'} "
            f"({report['filtered_total']} รายการ)"
        ),
    ))
    db.commit()

    if format.lower() == "csv":
        data = build_account_changes_export_csv(report)
        filename = f"ciam_account_changes_{range}_{date_tag}.csv"
        return Response(
            content=data,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "Cache-Control": "no-store",
            },
        )

    data = build_account_changes_export_xlsx(report)
    filename = f"ciam_account_changes_{range}_{date_tag}.xlsx"
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


# ---------------------------------------------------------
# Telegram System & AD Sync Agent Health Monitor Endpoints
# ---------------------------------------------------------
from pydantic import BaseModel
from typing import Optional
from app.services.telegram_service import (
    get_health_monitor_config,
    save_health_monitor_config,
    check_full_system_health,
    send_health_report,
    get_ad_monitor_status,
    save_ad_monitor_config,
    check_and_notify_ad_status,
    trigger_test_ad_alert,
    get_sap_monitor_status,
    save_sap_monitor_config,
    check_and_notify_sap_status,
    trigger_test_sap_alert,
    discover_telegram_chats,
)

class HealthMonitorUpdateRequest(BaseModel):
    enabled: Optional[bool] = None
    start_time: Optional[str] = None
    interval_hours: Optional[int] = None
    bot_token: Optional[str] = None
    chat_id: Optional[str] = None
    notify_admins_enabled: Optional[bool] = None
    ad_check_interval_seconds: Optional[int] = None
    sap_check_interval_seconds: Optional[int] = None
    sap_monitor_enabled: Optional[bool] = None

class AdIntervalUpdateRequest(BaseModel):
    check_interval_seconds: int = 60

class SapIntervalUpdateRequest(BaseModel):
    check_interval_seconds: int = 300
    enabled: Optional[bool] = None

class HealthMonitorTestRequest(BaseModel):
    bot_token: Optional[str] = None
    chat_id: Optional[str] = None

class AdAlertTestRequest(BaseModel):
    alert_type: str = "OFFLINE_IMMEDIATE"  # OFFLINE_IMMEDIATE, OFFLINE_REMINDER, ONLINE_RECOVERED
    bot_token: Optional[str] = None
    chat_id: Optional[str] = None

class SapAlertTestRequest(BaseModel):
    alert_type: str = "OFFLINE_IMMEDIATE"  # OFFLINE_IMMEDIATE, OFFLINE_REMINDER, ONLINE_RECOVERED
    bot_token: Optional[str] = None
    chat_id: Optional[str] = None


@router.get("/health-monitor")
async def get_health_monitor_status(
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin)
):
    """Retrieve live system health for console users; sensitive Telegram/alert config is Admin-only."""
    is_system_admin = (current_admin.role or "").upper() in ADMIN_ONLY_ROLES
    config = get_health_monitor_config(db) if is_system_admin else None
    health = await check_full_system_health(db)
    ad_monitor = get_ad_monitor_status(db)
    sap_monitor = get_sap_monitor_status(db)
    return {
        "config": config,
        "live_health": health,
        "ad_monitor": ad_monitor,
        "sap_monitor": sap_monitor
    }


@router.put("/health-monitor")
def update_health_monitor(
    payload: HealthMonitorUpdateRequest,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_admin_write)
):
    """Update Telegram Health Monitor schedule, credentials, AD check interval, and SAP check interval."""
    updated = save_health_monitor_config(db, payload.model_dump(exclude_unset=True))
    if payload.ad_check_interval_seconds is not None:
        save_ad_monitor_config(db, {"check_interval_seconds": payload.ad_check_interval_seconds})
    sap_updates = {}
    if payload.sap_check_interval_seconds is not None:
        sap_updates["check_interval_seconds"] = payload.sap_check_interval_seconds
    if payload.sap_monitor_enabled is not None:
        sap_updates["enabled"] = payload.sap_monitor_enabled
    if sap_updates:
        save_sap_monitor_config(db, sap_updates)

    ad_mon = get_ad_monitor_status(db)
    sap_mon = get_sap_monitor_status(db)
    return {
        "status": "success",
        "message": "บันทึกการตั้งค่าการแจ้งเตือน Telegram สำเร็จ",
        "config": updated,
        "ad_monitor": ad_mon,
        "sap_monitor": sap_mon
    }


@router.put("/health-monitor/ad-interval")
def update_ad_check_interval(
    payload: AdIntervalUpdateRequest,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_admin_write)
):
    """Update AD status monitoring probe interval (seconds)."""
    updated = save_ad_monitor_config(db, {"check_interval_seconds": payload.check_interval_seconds})
    return {
        "status": "success",
        "message": f"บันทึกความถี่ในการตรวจสอบ AD สำเร็จ ({payload.check_interval_seconds} วินาที)",
        "ad_monitor": updated
    }


@router.put("/health-monitor/sap-interval")
def update_sap_check_interval(
    payload: SapIntervalUpdateRequest,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_admin_write)
):
    """Update probe interval frequency and enabled state for SAP Business One."""
    update_data = {"check_interval_seconds": payload.check_interval_seconds}
    if payload.enabled is not None:
        update_data["enabled"] = payload.enabled
    updated = save_sap_monitor_config(db, update_data)
    interval_mins = payload.check_interval_seconds // 60 if payload.check_interval_seconds >= 60 else payload.check_interval_seconds
    unit = "นาที" if payload.check_interval_seconds >= 60 else "วินาที"
    return {
        "status": "success",
        "message": f"บันทึกความถี่ในการตรวจสอบ SAP B1 สำเร็จ (ทุกๆ {interval_mins} {unit})",
        "sap_monitor": updated
    }


@router.post("/health-monitor/test-alert")
async def trigger_test_health_alert(
    payload: Optional[HealthMonitorTestRequest] = None,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_admin_write)
):
    """Trigger an immediate real-time health check and send report to Telegram."""
    is_allowed, _, retry_after = notification_rate_limiter.is_allowed(
        f"tg-alert:{current_admin.username.lower()}"
    )
    if not is_allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"ทดสอบแจ้งเตือน Telegram ถี่เกินไป กรุณารอ {retry_after} วินาที",
            headers={"Retry-After": str(retry_after)},
        )
    bot_tok = payload.bot_token if payload and payload.bot_token else None
    c_id = payload.chat_id if payload and payload.chat_id else None
    result = await send_health_report(
        db=db,
        triggered_by=f"MANUAL_TEST_{current_admin.username}",
        custom_bot_token=bot_tok,
        custom_chat_id=c_id
    )
    return result


@router.post("/health-monitor/discover-chats")
async def discover_telegram_group_chats(
    payload: Optional[HealthMonitorTestRequest] = None,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_system_admin),
):
    """Discover Group / Supergroup / Channel / Topic Chat IDs accessible to the configured Telegram Bot."""
    bot_tok = payload.bot_token if payload and payload.bot_token else None
    return await discover_telegram_chats(db=db, custom_bot_token=bot_tok)


@router.post("/health-monitor/test-ad-alert")
async def trigger_test_ad_status_alert(
    payload: Optional[AdAlertTestRequest] = None,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_admin_write)
):
    """Trigger a simulated AD status alert to Telegram (OFFLINE_IMMEDIATE, OFFLINE_REMINDER, or ONLINE_RECOVERED)."""
    is_allowed, _, retry_after = notification_rate_limiter.is_allowed(
        f"tg-alert:{current_admin.username.lower()}"
    )
    if not is_allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"ทดสอบแจ้งเตือน Telegram ถี่เกินไป กรุณารอ {retry_after} วินาที",
            headers={"Retry-After": str(retry_after)},
        )
    alert_t = payload.alert_type if payload and payload.alert_type else "OFFLINE_IMMEDIATE"
    b_token = payload.bot_token if payload and payload.bot_token else None
    c_id = payload.chat_id if payload and payload.chat_id else None
    return await trigger_test_ad_alert(
        db=db,
        alert_type=alert_t,
        custom_bot_token=b_token,
        custom_chat_id=c_id
    )


@router.post("/health-monitor/check-ad-now")
async def force_check_ad_status(
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_admin_write)
):
    """Run an immediate AD status probe and notify if status is OFF or RECOVERED."""
    return await check_and_notify_ad_status(db, force_check=True)


@router.post("/health-monitor/test-sap-alert")
async def trigger_test_sap_status_alert(
    payload: Optional[SapAlertTestRequest] = None,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_admin_write)
):
    """Trigger a simulated SAP B1 status alert to Telegram (OFFLINE_IMMEDIATE, OFFLINE_REMINDER, or ONLINE_RECOVERED)."""
    is_allowed, _, retry_after = notification_rate_limiter.is_allowed(
        f"tg-alert:{current_admin.username.lower()}"
    )
    if not is_allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"ทดสอบแจ้งเตือน Telegram ถี่เกินไป กรุณารอ {retry_after} วินาที",
            headers={"Retry-After": str(retry_after)},
        )
    alert_t = payload.alert_type if payload and payload.alert_type else "OFFLINE_IMMEDIATE"
    b_token = payload.bot_token if payload and payload.bot_token else None
    c_id = payload.chat_id if payload and payload.chat_id else None
    return await trigger_test_sap_alert(
        db=db,
        alert_type=alert_t,
        custom_bot_token=b_token,
        custom_chat_id=c_id
    )


@router.post("/health-monitor/check-sap-now")
async def force_check_sap_status(
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_admin_write)
):
    """Run an immediate SAP B1 status probe and notify if status is OFF or RECOVERED."""
    return await check_and_notify_sap_status(db, force_check=True)


# ---------------------------------------------------------
# Daily Security & Identity Digest Email Endpoints
# ---------------------------------------------------------
from typing import List
from app.services.daily_digest_service import (
    get_daily_digest_config,
    save_daily_digest_config,
    collect_daily_digest_metrics,
    render_daily_digest_html,
    send_daily_digest_email,
)

class DailyDigestUpdateRequest(BaseModel):
    enabled: Optional[bool] = None
    send_time: Optional[str] = None
    smtp_host: Optional[str] = None
    smtp_port: Optional[int] = None
    smtp_user: Optional[str] = None
    smtp_password: Optional[str] = None
    use_tls: Optional[bool] = None
    from_email: Optional[str] = None
    recipients: Optional[List[str]] = None
    notify_admins_enabled: Optional[bool] = None

class DailyDigestTestRequest(BaseModel):
    custom_recipients: Optional[List[str]] = None


@router.get("/daily-digest")
async def get_daily_digest_status(
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_system_admin)
):
    """Retrieve Daily Digest email configuration and preview metrics."""
    config = get_daily_digest_config(db, mask_password=True)
    metrics = await collect_daily_digest_metrics(db)
    return {
        "config": config,
        "preview_metrics": metrics
    }


@router.put("/daily-digest")
def update_daily_digest_settings(
    payload: DailyDigestUpdateRequest,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_admin_write)
):
    """Update Daily Digest email schedule, SMTP settings, and recipient list."""
    updated = save_daily_digest_config(db, payload.model_dump(exclude_unset=True))
    return {
        "status": "success",
        "message": "บันทึกการตั้งค่ารายงานทางอีเมลประจำวันสำเร็จ",
        "config": updated
    }


@router.post("/daily-digest/test-send")
async def trigger_test_daily_digest(
    payload: Optional[DailyDigestTestRequest] = None,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_admin_write)
):
    """Trigger an immediate Daily Digest email test to configured or custom recipients."""
    is_allowed, _, retry_after = notification_rate_limiter.is_allowed(
        f"digest-send:{current_admin.username.lower()}"
    )
    if not is_allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"ส่งรายงานอีเมลทดสอบถี่เกินไป กรุณารอ {retry_after} วินาที",
            headers={"Retry-After": str(retry_after)},
        )
    custom_rcpt = payload.custom_recipients if payload and payload.custom_recipients else None
    result = await send_daily_digest_email(
        db=db,
        triggered_by=f"MANUAL_TEST_{current_admin.username}",
        custom_recipients=custom_rcpt,
        include_admins=False
    )
    return result


@router.get("/daily-digest/preview-html")
async def preview_daily_digest_html(
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_system_admin)
):
    """Return raw HTML representation of the Daily Digest for preview in admin browser."""
    metrics = await collect_daily_digest_metrics(db)
    html = render_daily_digest_html(metrics)
    return HTMLResponse(content=html, status_code=200)


