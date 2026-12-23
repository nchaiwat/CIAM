from typing import Optional
from urllib.parse import urlparse
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, or_
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin, get_current_user, require_admin_write, require_system_admin
from app.core.bot_defense import notification_rate_limiter
from app.core.database import get_db
from app.core.url_security import validate_web_push_endpoint
from app.models.audit import IamAuditLog
from app.models.user import AdminUser
from app.models.web_push import InAppNotification, WebPushSubscription
from app.services.daily_digest_service import ADMIN_NOTIFICATION_ROLES
from app.services.network_service import get_client_ip
from app.services.web_push_service import (
    dispatch_broadcast_web_push,
    dispatch_user_web_push,
    get_or_init_web_push_config,
    get_public_web_push_config,
    save_web_push_config,
)

router = APIRouter(prefix="/notifications", tags=["Web Push & Notifications"])


class PushSubscriptionKeys(BaseModel):
    p256dh: str
    auth: str


class PushSubscriptionCreateRequest(BaseModel):
    endpoint: str = Field(..., min_length=12, max_length=1000)
    keys: PushSubscriptionKeys
    device_label: Optional[str] = Field(None, max_length=150)
    user_agent: Optional[str] = Field(None, max_length=300)


class WebPushConfigUpdateRequest(BaseModel):
    enabled: Optional[bool] = None
    vapid_subject: Optional[str] = None
    notify_on_ad_alert: Optional[bool] = None
    notify_on_sap_alert: Optional[bool] = None
    notify_on_health_report: Optional[bool] = None
    notify_on_daily_digest: Optional[bool] = None


class WebPushBroadcastRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    body: str = Field(..., min_length=1, max_length=1000)
    url: str = Field("/", max_length=300)
    target: str = Field("admins", description="'admins' or 'all'")
    severity: str = Field("info", description="'info', 'warning', 'critical', 'success'")


def _inbox_visibility_filter(current_user: AdminUser):
    is_admin = (current_user.role or "").upper() in ADMIN_NOTIFICATION_ROLES
    if is_admin:
        return or_(
            InAppNotification.user_id == current_user.id,
            InAppNotification.target_role.in_(["ADMIN", "ALL"]),
        )
    return or_(
        InAppNotification.user_id == current_user.id,
        InAppNotification.target_role == "ALL",
    )


@router.get("/vapid-public-key")
def get_vapid_public_key(
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
):
    """Return the VAPID public key for browser PushManager.subscribe()."""
    cfg = get_or_init_web_push_config(db)
    return {
        "enabled": bool(cfg.get("enabled", True)),
        "public_key": cfg.get("vapid_public_key", ""),
    }


@router.post("/subscriptions")
def register_push_subscription(
    payload: PushSubscriptionCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
):
    """Register or refresh a browser Web Push subscription for the current user."""
    try:
        endpoint = validate_web_push_endpoint(payload.endpoint)
    except ValueError as ve:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(ve),
        )
    p256dh = (payload.keys.p256dh or "").strip()
    auth = (payload.keys.auth or "").strip()
    if not p256dh or not auth:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing Web Push encryption keys (p256dh / auth)",
        )

    existing = (
        db.query(WebPushSubscription)
        .filter(WebPushSubscription.endpoint == endpoint)
        .first()
    )
    ua = (payload.user_agent or request.headers.get("user-agent") or "")[:300]
    label = (payload.device_label or "Browser Device")[:150]

    if existing:
        if existing.user_id != current_user.id and (existing.p256dh != p256dh or existing.auth != auth):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Push subscription endpoint is already bound to another account",
            )
        existing.user_id = current_user.id
        existing.username = current_user.username
        existing.p256dh = p256dh
        existing.auth = auth
        existing.device_label = label
        existing.user_agent = ua
        existing.is_active = True
        existing.failure_count = 0
        db.commit()
        db.refresh(existing)
        sub = existing
    else:
        sub = WebPushSubscription(
            user_id=current_user.id,
            username=current_user.username,
            endpoint=endpoint,
            p256dh=p256dh,
            auth=auth,
            device_label=label,
            user_agent=ua,
            is_active=True,
        )
        db.add(sub)
        db.commit()
        db.refresh(sub)

    return {
        "status": "success",
        "id": sub.id,
        "device_label": sub.device_label,
        "endpoint": sub.endpoint,
        "is_active": sub.is_active,
    }


@router.get("/subscriptions/me")
def list_my_push_subscriptions(
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
):
    """List active Web Push devices registered by the current user."""
    subs = (
        db.query(WebPushSubscription)
        .filter(
            WebPushSubscription.user_id == current_user.id,
            WebPushSubscription.is_active == True,
        )
        .order_by(desc(WebPushSubscription.updated_at))
        .all()
    )
    return [
        {
            "id": s.id,
            "endpoint": s.endpoint,
            "provider_host": urlparse(s.endpoint or "").hostname or "",
            "device_label": s.device_label,
            "is_active": s.is_active,
            "failure_count": int(s.failure_count or 0),
            "last_used_at": s.last_used_at.isoformat() if s.last_used_at else None,
            "created_at": s.created_at.isoformat() if s.created_at else None,
        }
        for s in subs
    ]


@router.delete("/subscriptions")
def delete_push_subscription_by_endpoint(
    endpoint: str = Query(..., min_length=8),
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
):
    """Deactivate a push subscription belonging to the current user by endpoint URL."""
    sub = (
        db.query(WebPushSubscription)
        .filter(
            WebPushSubscription.user_id == current_user.id,
            WebPushSubscription.endpoint == endpoint.strip(),
        )
        .first()
    )
    if not sub:
        return {"status": "success", "deactivated": False}
    sub.is_active = False
    db.commit()
    return {"status": "success", "deactivated": True, "id": sub.id}


@router.delete("/subscriptions/{sub_id}")
def delete_push_subscription_by_id(
    sub_id: int,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
):
    """Deactivate a specific push subscription owned by the current user."""
    sub = (
        db.query(WebPushSubscription)
        .filter(
            WebPushSubscription.id == sub_id,
            WebPushSubscription.user_id == current_user.id,
        )
        .first()
    )
    if not sub:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found")
    sub.is_active = False
    db.commit()
    return {"status": "success", "deactivated": True, "id": sub.id}


@router.post("/test-self")
async def send_test_self_push(
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
):
    """Send a test Web Push notification to all active devices of the current user."""
    is_allowed, _, retry_after = notification_rate_limiter.is_allowed(
        f"push-self:{current_user.username.lower()}"
    )
    if not is_allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"ทดสอบแจ้งเตือนถี่เกินไป กรุณารอ {retry_after} วินาที",
            headers={"Retry-After": str(retry_after)},
        )
    target_url = "/portal" if current_user.role == "PORTAL_USER" else "/"
    res = await dispatch_user_web_push(
        db=db,
        user=current_user,
        title="🔔 ทดสอบแจ้งเตือน Central IAM (PWA Web Push)",
        body=f"ส่งสำเร็จถึงอุปกรณ์ของคุณ ({current_user.full_name or current_user.username}) • คลิกเพื่อเปิดหน้าหลัก",
        url=target_url,
        category="TEST",
        severity="success",
        urgency="high",
        persist_inbox=True,
    )
    sent = int(res.get("sent_count", 0))
    total = int(res.get("total_devices", 0))
    if total == 0:
        msg = "บันทึกเข้ากล่องข้อความแล้ว แต่ยังไม่มีอุปกรณ์ที่เปิดรับ Web Push บนเบราว์เซอร์"
    elif sent > 0:
        msg = f"ส่ง Web Push ทดสอบสำเร็จ {sent}/{total} อุปกรณ์"
    else:
        msg = "ไม่สามารถส่งไปยังอุปกรณ์ที่ลงทะเบียนไว้ได้ (อาจหมดอายุ)"
    return {
        "success": sent > 0,
        "sent_count": sent,
        "total_devices": total,
        "message": msg,
        "errors": res.get("errors", []),
    }


@router.get("/inbox")
def get_notification_inbox(
    limit: int = Query(30, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
):
    """Return recent In-App Notification Inbox items visible to the current user."""
    role_filter = _inbox_visibility_filter(current_user)

    items = (
        db.query(InAppNotification)
        .filter(role_filter)
        .order_by(desc(InAppNotification.created_at), desc(InAppNotification.id))
        .limit(limit)
        .all()
    )
    unread_count = (
        db.query(InAppNotification)
        .filter(role_filter, InAppNotification.is_read == False)
        .count()
    )
    return {
        "items": [
            {
                "id": n.id,
                "category": n.category,
                "severity": n.severity,
                "title": n.title,
                "body": n.body,
                "url": n.url,
                "is_read": n.is_read,
                "push_sent_count": n.push_sent_count,
                "created_at": n.created_at.isoformat() if n.created_at else None,
            }
            for n in items
        ],
        "unread_count": unread_count,
    }


@router.post("/inbox/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
):
    """Mark a single notification item visible to the current user as read (BOLA-protected)."""
    role_filter = _inbox_visibility_filter(current_user)
    item = (
        db.query(InAppNotification)
        .filter(InAppNotification.id == notification_id, role_filter)
        .first()
    )
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")
    item.is_read = True
    db.commit()
    return {"status": "success", "id": item.id, "is_read": True}


@router.post("/inbox/read-all")
def mark_all_notifications_read(
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
):
    """Mark all visible notifications as read for the current user."""
    role_filter = _inbox_visibility_filter(current_user)
    updated = (
        db.query(InAppNotification)
        .filter(role_filter, InAppNotification.is_read == False)
        .update({"is_read": True}, synchronize_session=False)
    )
    db.commit()
    return {"status": "success", "updated_count": updated}


@router.get("/config")
def get_web_push_admin_config(
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_system_admin),
):
    """Admin endpoint: retrieve public Web Push settings and subscription statistics."""
    return get_public_web_push_config(db)


@router.put("/config")
def update_web_push_admin_config(
    payload: WebPushConfigUpdateRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_admin_write),
):
    """Admin endpoint: update Web Push master switch and event routing toggles."""
    updated = save_web_push_config(db, payload.model_dump(exclude_unset=True))
    db.add(
        IamAuditLog(
            actor_username=current_admin.username,
            action_type="WEB_PUSH_CONFIG_UPDATED",
            target_username="SYSTEM_SETTINGS",
            affected_app_code="ciam",
            execution_mode="ADMIN_PORTAL",
            ip_address=get_client_ip(request),
            reason="อัปเดตการตั้งค่า PWA Web Push Notification",
            status="SUCCESS",
        )
    )
    db.commit()
    return {"status": "success", "message": "บันทึกการตั้งค่า Web Push สำเร็จ", "config": updated}


@router.post("/broadcast")
async def broadcast_web_push(
    payload: WebPushBroadcastRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_admin_write),
):
    """Admin endpoint: broadcast a Web Push & Inbox notification to admins or all users."""
    is_allowed, _, retry_after = notification_rate_limiter.is_allowed(
        f"push-broadcast:{current_admin.username.lower()}"
    )
    if not is_allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"ส่งประกาศ Web Push ถี่เกินไป กรุณารอ {retry_after} วินาที",
            headers={"Retry-After": str(retry_after)},
        )
    res = await dispatch_broadcast_web_push(
        db=db,
        title=payload.title.strip(),
        body=payload.body.strip(),
        url=payload.url.strip() or "/",
        target=payload.target,
        category="BROADCAST",
        severity=payload.severity,
        actor_username=current_admin.username,
    )
    db.add(
        IamAuditLog(
            actor_username=current_admin.username,
            action_type="WEB_PUSH_BROADCAST",
            target_username=f"TARGET_{res.get('target', 'admins').upper()}",
            affected_app_code="ciam",
            execution_mode="ADMIN_PORTAL",
            ip_address=get_client_ip(request),
            reason=f"ส่ง Broadcast Web Push '{payload.title[:80]}' สำเร็จ {res.get('sent_count', 0)}/{res.get('total_devices', 0)} อุปกรณ์",
            status="SUCCESS",
        )
    )
    db.commit()
    return {
        "status": "success",
        "sent_count": res.get("sent_count", 0),
        "total_devices": res.get("total_devices", 0),
        "target": res.get("target", "admins"),
        "message": f"ส่งประกาศ Web Push สำเร็จ {res.get('sent_count', 0)}/{res.get('total_devices', 0)} อุปกรณ์",
    }
