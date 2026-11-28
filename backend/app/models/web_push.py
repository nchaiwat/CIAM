from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Boolean, DateTime
from app.core.database import Base


class WebPushSubscription(Base):
    """Stores browser/PWA Web Push (VAPID) subscriptions per user device."""

    __tablename__ = "web_push_subscriptions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    username = Column(String(100), nullable=False, index=True)
    endpoint = Column(String(1000), unique=True, nullable=False)
    p256dh = Column(String(255), nullable=False)
    auth = Column(String(128), nullable=False)
    device_label = Column(String(150), nullable=True)
    user_agent = Column(String(300), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    failure_count = Column(Integer, default=0, nullable=False)
    last_used_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class InAppNotification(Base):
    """Persistent Notification Inbox entries backing Web Push & Portal/Admin bell UI."""

    __tablename__ = "in_app_notifications"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=True, index=True)
    target_role = Column(String(50), nullable=False, default="ADMIN")
    category = Column(String(50), nullable=False, default="SYSTEM")
    severity = Column(String(20), nullable=False, default="info")
    title = Column(String(200), nullable=False)
    body = Column(String(1000), nullable=False)
    url = Column(String(300), nullable=False, default="/")
    is_read = Column(Boolean, default=False, nullable=False)
    push_sent_count = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)
