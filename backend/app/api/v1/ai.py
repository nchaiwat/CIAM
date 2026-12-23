from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.api.deps import get_current_admin, require_admin_write, require_system_admin
from app.core.bot_defense import ai_chat_rate_limiter
from app.core.url_security import validate_outbound_service_url
from app.models.user import AdminUser
from app.schemas.ai import (
    AICopilotSettings,
    AICopilotSettingsUpdate,
    AIChatRequest,
    AIChatResponse,
    AITestRequest,
    AITestResponse,
)
from app.services.ai_service import (
    get_ai_settings,
    update_ai_settings,
    test_ai_connection,
    process_ai_chat,
)

router = APIRouter(prefix="/ai", tags=["AI Copilot & Intelligence Engine"])

@router.get("/settings", response_model=AICopilotSettings)
def get_copilot_settings(
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_system_admin),
):
    """Retrieve AI Copilot Configuration (API keys are masked)"""
    return get_ai_settings(db)

@router.put("/settings", response_model=AICopilotSettings)
def update_copilot_settings(
    update_data: AICopilotSettingsUpdate,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_admin_write),
):
    """Update AI Copilot Configuration (Admin only)"""
    if update_data.base_url is not None and update_data.base_url.strip():
        try:
            update_data.base_url = validate_outbound_service_url(update_data.base_url)
        except ValueError as ve:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))
    return update_ai_settings(db, update_data)

@router.post("/test", response_model=AITestResponse)
async def test_copilot_connection(
    req: AITestRequest,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(require_admin_write),
):
    """Test AI Provider API connection with provided or saved API key"""
    if req.base_url is not None and req.base_url.strip():
        try:
            req.base_url = validate_outbound_service_url(req.base_url)
        except ValueError as ve:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))
    return await test_ai_connection(db, req)

@router.post("/chat", response_model=AIChatResponse)
async def chat_with_copilot(
    req: AIChatRequest,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
):
    """Engage in interactive conversation with Central IAM Copilot agent"""
    is_allowed, _, retry_after = ai_chat_rate_limiter.is_allowed(
        f"user:{(current_admin.username or 'unknown').lower()}"
    )
    if not is_allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"ใช้งาน AI Copilot ถี่เกินไป กรุณารอ {retry_after} วินาทีแล้วลองใหม่อีกครั้ง",
            headers={"Retry-After": str(retry_after)},
        )
    return await process_ai_chat(db, req, current_admin)
