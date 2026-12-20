from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from app.core.database import Base


class UserPasskey(Base):
    """Registered WebAuthn / Passkey credential bound to a user's device (Face ID / Touch ID / Windows Hello)."""
    __tablename__ = "user_passkeys"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("central_iam_admins.id"), nullable=False, index=True)
    username = Column(String(100), nullable=False, index=True)
    credential_id = Column(String(512), unique=True, nullable=False, index=True)
    public_key_pem = Column(Text, nullable=False)
    algorithm = Column(Integer, nullable=False, default=-7)  # -7 = ES256 (P-256), -257 = RS256
    sign_count = Column(Integer, nullable=False, default=0)
    aaguid = Column(String(64), nullable=True)
    device_label = Column(String(150), nullable=False, default="Passkey Device")
    transports = Column(String(255), nullable=True)  # JSON array string
    backup_eligible = Column(Boolean, nullable=False, default=False)
    backup_state = Column(Boolean, nullable=False, default=False)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    last_used_at = Column(DateTime(timezone=True), nullable=True)


class WebAuthnChallenge(Base):
    """Single-use expiring WebAuthn registration or authentication challenge (anti-replay)."""
    __tablename__ = "webauthn_challenges"

    id = Column(Integer, primary_key=True, index=True)
    challenge = Column(String(128), unique=True, nullable=False, index=True)
    challenge_type = Column(String(30), nullable=False)  # "registration" | "authentication"
    username = Column(String(100), nullable=True)
    rp_id = Column(String(150), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    is_used = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
