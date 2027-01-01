import logging
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from app.core.config import settings
from app.initial_data import init_db
from app.api.deps import get_current_admin
from app.models.user import AdminUser
from app.api.v1.auth import router as auth_router
from app.api.v1.webauthn import router as webauthn_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.directory import router as directory_router
from app.api.v1.offboarding import router as offboarding_router
from app.api.v1.applications import router as applications_router
from app.api.v1.audit_logs import router as audit_logs_router, ingest_router as logs_ingest_router
from app.api.v1.oauth import router as oauth_router
from app.api.v1.well_known import router as well_known_router
from app.api.v1.agent import router as agent_router
from app.api.v1.ai import router as ai_router
from app.api.v1.web_push import router as notifications_router
from app.api.v1.blueprint import router as blueprint_router
from app.api.v1.hr_offboarding import router as hr_offboarding_router
from app.api.v1.file_shares import router as file_shares_router
from app.api.v1.backups import router as backups_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("ciam.main")

IS_PRODUCTION = (settings.ENVIRONMENT or "").strip().lower() == "production" and not settings.DEBUG
DEFAULT_DEV_SECRET_KEY = "central_iam_super_secret_jwt_key_2026_change_in_production"


def _build_allowed_origins() -> list[str]:
    candidates = [
        settings.FRONTEND_URL,
        "https://ciam.windowasia.com",
        *[o.strip() for o in (settings.CORS_ALLOWED_ORIGINS or "").split(",") if o.strip()],
    ]
    if not IS_PRODUCTION:
        candidates.extend([
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:3001",
            "http://127.0.0.1:3001",
        ])
    seen = set()
    origins: list[str] = []
    for origin in candidates:
        clean = (origin or "").strip().rstrip("/")
        if clean and clean != "*" and clean not in seen:
            seen.add(clean)
            origins.append(clean)
    return origins


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting Central IAM Engine (env=%s, production=%s)...", settings.ENVIRONMENT, IS_PRODUCTION)
    if IS_PRODUCTION and settings.SECRET_KEY == DEFAULT_DEV_SECRET_KEY:
        logger.critical(
            "SECURITY WARNING: Production environment is using the default SECRET_KEY. "
            "Configure a unique SECRET_KEY in production environment variables."
        )
    try:
        init_db()
        logger.info("Central IAM database initialized and ready.")
        from app.services.scheduler import start_background_scheduler
        start_background_scheduler()
    except Exception as e:
        logger.error("Error during startup database initialization: %s", e)
    yield
    logger.info("Shutting down Central IAM Engine...")


app = FastAPI(
    title="Central IAM API",
    description="Centralized Identity & Access Management Governance Engine for Window Asia PCL",
    version="1.0.0",
    docs_url=None if IS_PRODUCTION else "/docs",
    redoc_url=None if IS_PRODUCTION else "/redoc",
    openapi_url=None if IS_PRODUCTION else "/openapi.json",
    lifespan=lifespan
)

# Enable strict CORS allowlist (OWASP API8: never combine wildcard '*' with allow_credentials=True)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_build_allowed_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "Accept",
        "Origin",
        "X-Requested-With",
        "X-Management-API-Key",
        "X-Spoke-Client-ID",
        "X-Spoke-App-Code",
        "X-Spoke-API-Key",
        "X-FileShare-API-Key",
        "X-Backup-API-Key",
        "X-Request-Timestamp",
        "X-MCP-API-Key",
        "X-VPN-Verified",
    ],
)


@app.middleware("http")
async def api_security_guard_middleware(request: Request, call_next):
    """Enforce payload size caps (API4) and baseline HTTP security headers (API8)."""
    content_length_raw = request.headers.get("content-length")
    if content_length_raw:
        try:
            content_length = int(content_length_raw)
        except ValueError:
            return JSONResponse(
                status_code=400,
                content={"detail": "Invalid Content-Length header"},
            )
        path_lower = request.url.path.lower()
        is_upload_route = (
            "/hr-offboarding/upload-preview" in path_lower
            or "/hr-offboarding/master-seed" in path_lower
            or "/file-shares/agent/sync" in path_lower
        )
        max_bytes = (
            settings.MAX_UPLOAD_BODY_BYTES
            if is_upload_route
            else settings.MAX_REQUEST_BODY_BYTES
        )
        if content_length > max_bytes:
            return JSONResponse(
                status_code=413,
                content={"detail": "ขนาดข้อมูลคำขอเกินขีดจำกัดที่ระบบอนุญาต"},
            )

    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")

    path_lower = request.url.path.lower()
    if (
        "/api/v1/auth/" in path_lower
        or "/credentials" in path_lower
        or "/api/v1/oauth/token" in path_lower
    ):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Pragma"] = "no-cache"

    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    """Prevent internal stack traces or DB details from leaking in 500 responses (API8)."""
    logger.exception("Unhandled exception on %s %s: %s", request.method, request.url.path, exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "เกิดข้อผิดพลาดภายในระบบ กรุณาติดต่อผู้ดูแลระบบ"},
    )

# Register API v1 Routers
app.include_router(auth_router, prefix=settings.API_V1_PREFIX)
app.include_router(webauthn_router, prefix=settings.API_V1_PREFIX)
app.include_router(dashboard_router, prefix=settings.API_V1_PREFIX)
app.include_router(directory_router, prefix=settings.API_V1_PREFIX)
app.include_router(offboarding_router, prefix=settings.API_V1_PREFIX)
app.include_router(applications_router, prefix=settings.API_V1_PREFIX)
app.include_router(audit_logs_router, prefix=settings.API_V1_PREFIX)
app.include_router(logs_ingest_router, prefix=settings.API_V1_PREFIX)
app.include_router(oauth_router, prefix=settings.API_V1_PREFIX)
app.include_router(agent_router, prefix=settings.API_V1_PREFIX)
app.include_router(ai_router, prefix=settings.API_V1_PREFIX)
app.include_router(notifications_router, prefix=settings.API_V1_PREFIX)
app.include_router(blueprint_router, prefix=settings.API_V1_PREFIX)
app.include_router(hr_offboarding_router, prefix=settings.API_V1_PREFIX)
app.include_router(file_shares_router, prefix=settings.API_V1_PREFIX)
app.include_router(backups_router, prefix=settings.API_V1_PREFIX)

# Register Model Context Protocol (MCP) Router & Remote Transport
from app.mcp import create_remote_mcp_app, mcp_router
app.include_router(mcp_router, prefix=settings.API_V1_PREFIX)
app.include_router(mcp_router)
app.mount(f"{settings.API_V1_PREFIX}/mcp", create_remote_mcp_app())
app.mount("/mcp", create_remote_mcp_app())

# Expose standard OIDC Discovery and JWKS at root level (RFC 8414 & OIDC Core spec)
app.include_router(well_known_router)
app.include_router(well_known_router, prefix=settings.API_V1_PREFIX)

@app.get("/")
def root():
    payload = {
        "service": "Central IAM Engine",
        "organization": "Window Asia Public Company Limited",
        "status": "OPERATIONAL",
        "version": "1.0.0",
    }
    if not IS_PRODUCTION:
        payload["docs_url"] = "/docs"
    return payload

@app.get("/health")
def health_check():
    return {"status": "HEALTHY"}

# Double-prefix compatibility route (guards against reverse-proxy / client path duplication)
@app.get("/api/v1/api/v1/applications/spec/download")
def download_spec_double_prefix_fallback(
    current_admin: AdminUser = Depends(get_current_admin),
):
    from app.api.v1.applications import download_spoke_spec
    return download_spoke_spec(current_admin=current_admin)
