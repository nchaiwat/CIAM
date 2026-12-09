from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text
from app.core.database import Base

class AdminUser(Base):
    __tablename__ = "central_iam_admins"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(100), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(200), nullable=False)
    email = Column(String(150), nullable=True)
    role = Column(String(50), default="SUPER_ADMIN", nullable=False) # SUPER_ADMIN, AUDITOR, IT_HELPDESK
    is_active = Column(Boolean, default=True, nullable=False)
    telegram_id = Column(String(100), nullable=True) # Telegram username or user ID (e.g. @chaiwat_n)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    last_login_at = Column(DateTime(timezone=True), nullable=True)
    failed_login_attempts = Column(Integer, default=0, nullable=False)
    locked_until = Column(DateTime(timezone=True), nullable=True)
    must_change_password = Column(Boolean, default=False, nullable=False)
    password_changed_at = Column(DateTime(timezone=True), nullable=True)
    portal_preferences = Column(Text, nullable=True) # JSON string: {"app_order": [...], "theme": "light"|"dark"}
    last_activity_at = Column(DateTime(timezone=True), nullable=True)
    session_revoked_before = Column(DateTime(timezone=True), nullable=True)

