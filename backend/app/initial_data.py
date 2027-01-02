import logging
from datetime import datetime, timezone, timedelta
from app.core.database import engine, SessionLocal, Base
from app.core.security import hash_password
from app.models.user import AdminUser
from app.models.application import ConnectedApplication
from app.models.identity import MasterIdentity
from app.models.mapping import AppAccountMapping
from app.models.audit import IamAuditLog
from app.models.oauth import OAuthAuthorizationCode
from app.models.setting import SystemSetting
from app.models.hr_offboarding import (
    HrResignationBatch,
    HrResignationRecord,
    HrEmployeeSnapshot,
    HrApiSyncRun,
)
from app.models.webauthn import UserPasskey, WebAuthnChallenge
from app.models.file_share import (
    FileShareSyncRun,
    FileShareFolder,
    FileSharePermission,
    FileShareChangeLog,
)
from app.models.backup import BackupRun
from sqlalchemy import func
from app.core.config import settings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ciam.init")

def init_db():
    logger.info("Creating database tables if they do not exist...")
    Base.metadata.create_all(bind=engine)

    # Safe auto-migration for security columns in existing databases (Postgres & SQLite)
    try:
        from sqlalchemy import inspect, text
        inspector = inspect(engine)
        columns = [c["name"] for c in inspector.get_columns("central_iam_admins")]
        with engine.connect() as conn:
            if "failed_login_attempts" not in columns:
                conn.execute(text("ALTER TABLE central_iam_admins ADD COLUMN failed_login_attempts INTEGER DEFAULT 0;"))
            if "locked_until" not in columns:
                conn.execute(text("ALTER TABLE central_iam_admins ADD COLUMN locked_until TIMESTAMP;"))
            if "telegram_id" not in columns:
                conn.execute(text("ALTER TABLE central_iam_admins ADD COLUMN telegram_id VARCHAR(100);"))
            if "must_change_password" not in columns:
                conn.execute(text("ALTER TABLE central_iam_admins ADD COLUMN must_change_password BOOLEAN DEFAULT FALSE;"))
            if "password_changed_at" not in columns:
                conn.execute(text("ALTER TABLE central_iam_admins ADD COLUMN password_changed_at TIMESTAMP WITH TIME ZONE;"))
                conn.execute(text("UPDATE central_iam_admins SET password_changed_at = COALESCE(created_at, CURRENT_TIMESTAMP) WHERE password_changed_at IS NULL;"))
            if "portal_preferences" not in columns:
                conn.execute(text("ALTER TABLE central_iam_admins ADD COLUMN portal_preferences TEXT;"))
            if "last_activity_at" not in columns:
                conn.execute(text("ALTER TABLE central_iam_admins ADD COLUMN last_activity_at TIMESTAMP WITH TIME ZONE;"))
            if "session_revoked_before" not in columns:
                conn.execute(text("ALTER TABLE central_iam_admins ADD COLUMN session_revoked_before TIMESTAMP WITH TIME ZONE;"))

            # Safe auto-migration for master_identities
            identity_columns = [c["name"] for c in inspector.get_columns("master_identities")]
            if "telegram_id" not in identity_columns:
                conn.execute(text("ALTER TABLE master_identities ADD COLUMN telegram_id VARCHAR(100);"))
            if "is_approved_exception" not in identity_columns:
                conn.execute(text("ALTER TABLE master_identities ADD COLUMN is_approved_exception BOOLEAN DEFAULT FALSE;"))
            if "exception_type" not in identity_columns:
                conn.execute(text("ALTER TABLE master_identities ADD COLUMN exception_type VARCHAR(50);"))
            if "exception_reason" not in identity_columns:
                conn.execute(text("ALTER TABLE master_identities ADD COLUMN exception_reason VARCHAR(255);"))
            if "exception_approved_by" not in identity_columns:
                conn.execute(text("ALTER TABLE master_identities ADD COLUMN exception_approved_by VARCHAR(100);"))
            if "exception_approved_at" not in identity_columns:
                conn.execute(text("ALTER TABLE master_identities ADD COLUMN exception_approved_at TIMESTAMP;"))
            if "full_name_th" not in identity_columns:
                conn.execute(text("ALTER TABLE master_identities ADD COLUMN full_name_th VARCHAR(200);"))
            if "hr_status" not in identity_columns:
                conn.execute(text("ALTER TABLE master_identities ADD COLUMN hr_status VARCHAR(30) DEFAULT 'ACTIVE';"))
                conn.execute(text("UPDATE master_identities SET hr_status = 'ACTIVE' WHERE hr_status IS NULL;"))
            if "resignation_date" not in identity_columns:
                conn.execute(text("ALTER TABLE master_identities ADD COLUMN resignation_date DATE;"))
            if "hr_blocked_at" not in identity_columns:
                conn.execute(text("ALTER TABLE master_identities ADD COLUMN hr_blocked_at TIMESTAMP WITH TIME ZONE;"))
            if "hr_source" not in identity_columns:
                conn.execute(text("ALTER TABLE master_identities ADD COLUMN hr_source VARCHAR(50);"))
            if "hr_notes" not in identity_columns:
                conn.execute(text("ALTER TABLE master_identities ADD COLUMN hr_notes VARCHAR(255);"))
            if "hr_company_id" not in identity_columns:
                conn.execute(text("ALTER TABLE master_identities ADD COLUMN hr_company_id VARCHAR(100);"))
            if "hr_external_id" not in identity_columns:
                conn.execute(text("ALTER TABLE master_identities ADD COLUMN hr_external_id VARCHAR(100);"))
            if "hr_hire_date" not in identity_columns:
                conn.execute(text("ALTER TABLE master_identities ADD COLUMN hr_hire_date DATE;"))

            # Safe auto-migration for app_account_mappings
            mapping_columns = [c["name"] for c in inspector.get_columns("app_account_mappings")]
            if "is_approved_exception" not in mapping_columns:
                conn.execute(text("ALTER TABLE app_account_mappings ADD COLUMN is_approved_exception BOOLEAN DEFAULT FALSE;"))
            if "exception_type" not in mapping_columns:
                conn.execute(text("ALTER TABLE app_account_mappings ADD COLUMN exception_type VARCHAR(50);"))
            if "exception_reason" not in mapping_columns:
                conn.execute(text("ALTER TABLE app_account_mappings ADD COLUMN exception_reason VARCHAR(255);"))
            if "exception_approved_by" not in mapping_columns:
                conn.execute(text("ALTER TABLE app_account_mappings ADD COLUMN exception_approved_by VARCHAR(100);"))
            if "exception_approved_at" not in mapping_columns:
                conn.execute(text("ALTER TABLE app_account_mappings ADD COLUMN exception_approved_at TIMESTAMP;"))
            if "exception_expires_at" not in mapping_columns:
                conn.execute(text("ALTER TABLE app_account_mappings ADD COLUMN exception_expires_at TIMESTAMP;"))
            if "status_origin" not in mapping_columns:
                conn.execute(text("ALTER TABLE app_account_mappings ADD COLUMN status_origin VARCHAR(50) DEFAULT 'CIAM_ADMIN';"))
            if "status_updated_at" not in mapping_columns:
                conn.execute(text("ALTER TABLE app_account_mappings ADD COLUMN status_updated_at TIMESTAMP WITH TIME ZONE;"))
            if "status_reason" not in mapping_columns:
                conn.execute(text("ALTER TABLE app_account_mappings ADD COLUMN status_reason VARCHAR(255);"))
            if "is_status_locked" not in mapping_columns:
                conn.execute(text("ALTER TABLE app_account_mappings ADD COLUMN is_status_locked BOOLEAN DEFAULT FALSE;"))
            if "spoke_status_updated_at" not in mapping_columns:
                conn.execute(text("ALTER TABLE app_account_mappings ADD COLUMN spoke_status_updated_at TIMESTAMP WITH TIME ZONE;"))

            # Auto-clean: Purge erroneous PENDING_PROVISION from non-SSO / direct infrastructure systems
            try:
                conn.execute(text("""
                    DELETE FROM app_account_mappings 
                    WHERE last_sync_status = 'PENDING_PROVISION' 
                    AND application_id IN (
                        SELECT id FROM connected_applications 
                        WHERE LOWER(app_code) IN ('pfsense_ho', 'pfsense_fac', 'm365', 'sap_b1', 'ad', 'wa_rdt2')
                        OR sso_enabled = FALSE
                    );
                """))
            except Exception as clean_err:
                logger.debug("Auto-clean direct infra PENDING_PROVISION: %s", clean_err)

            # Safe auto-migration for connected_applications
            app_columns = [c["name"] for c in inspector.get_columns("connected_applications")]
            if "spoke_sso_status" not in app_columns:
                conn.execute(text("ALTER TABLE connected_applications ADD COLUMN spoke_sso_status VARCHAR(50) DEFAULT 'UNKNOWN';"))
            if "network_policy" not in app_columns:
                conn.execute(text("ALTER TABLE connected_applications ADD COLUMN network_policy VARCHAR(50) DEFAULT 'ANYWHERE';"))
            if "vpn_restriction_mode" not in app_columns:
                conn.execute(text("ALTER TABLE connected_applications ADD COLUMN vpn_restriction_mode VARCHAR(50) DEFAULT 'HIDE';"))
            if "allowed_network_cidrs" not in app_columns:
                conn.execute(text("ALTER TABLE connected_applications ADD COLUMN allowed_network_cidrs VARCHAR(500);"))
            if "portal_launch_url" not in app_columns:
                conn.execute(text("ALTER TABLE connected_applications ADD COLUMN portal_launch_url VARCHAR(500);"))
            if "spoke_framework_version" not in app_columns:
                conn.execute(text("ALTER TABLE connected_applications ADD COLUMN spoke_framework_version VARCHAR(50);"))
            if "idle_timeout_minutes" not in app_columns:
                conn.execute(text("ALTER TABLE connected_applications ADD COLUMN idle_timeout_minutes INTEGER DEFAULT 30;"))
            if "portal_color" not in app_columns:
                conn.execute(text("ALTER TABLE connected_applications ADD COLUMN portal_color VARCHAR(40);"))
            if "portal_icon" not in app_columns:
                conn.execute(text("ALTER TABLE connected_applications ADD COLUMN portal_icon VARCHAR(60);"))
            if "portal_logo_url" not in app_columns:
                conn.execute(text("ALTER TABLE connected_applications ADD COLUMN portal_logo_url TEXT;"))

            # Safe auto-migration for oauth_authorization_codes
            if inspector.has_table("oauth_authorization_codes"):
                oauth_columns = [c["name"] for c in inspector.get_columns("oauth_authorization_codes")]
                if "nonce" not in oauth_columns:
                    conn.execute(text("ALTER TABLE oauth_authorization_codes ADD COLUMN nonce VARCHAR(255);"))

            # Safe auto-migration for iam_audit_logs (v2.20.0 Event ID, Severity, Source App & SIEM metadata)
            if inspector.has_table("iam_audit_logs"):
                audit_columns = [c["name"] for c in inspector.get_columns("iam_audit_logs")]
                if "event_id" not in audit_columns:
                    conn.execute(text("ALTER TABLE iam_audit_logs ADD COLUMN event_id INTEGER;"))
                if "event_category" not in audit_columns:
                    conn.execute(text("ALTER TABLE iam_audit_logs ADD COLUMN event_category VARCHAR(40);"))
                if "severity" not in audit_columns:
                    conn.execute(text("ALTER TABLE iam_audit_logs ADD COLUMN severity VARCHAR(20) DEFAULT 'INFO';"))
                if "source_app_code" not in audit_columns:
                    conn.execute(text("ALTER TABLE iam_audit_logs ADD COLUMN source_app_code VARCHAR(50) DEFAULT 'CIAM';"))
                if "source_app_name" not in audit_columns:
                    conn.execute(text("ALTER TABLE iam_audit_logs ADD COLUMN source_app_name VARCHAR(120) DEFAULT 'Central IAM';"))
                if "external_event_id" not in audit_columns:
                    conn.execute(text("ALTER TABLE iam_audit_logs ADD COLUMN external_event_id VARCHAR(120);"))
                if "user_agent" not in audit_columns:
                    conn.execute(text("ALTER TABLE iam_audit_logs ADD COLUMN user_agent VARCHAR(255);"))
                for idx_sql in (
                    "CREATE INDEX IF NOT EXISTS idx_iam_audit_event_id ON iam_audit_logs(event_id);",
                    "CREATE INDEX IF NOT EXISTS idx_iam_audit_event_cat ON iam_audit_logs(event_category);",
                    "CREATE INDEX IF NOT EXISTS idx_iam_audit_severity ON iam_audit_logs(severity);",
                    "CREATE INDEX IF NOT EXISTS idx_iam_audit_source_app ON iam_audit_logs(source_app_code);",
                    "CREATE INDEX IF NOT EXISTS idx_iam_audit_ext_event_id ON iam_audit_logs(external_event_id);",
                ):
                    try:
                        conn.execute(text(idx_sql))
                    except Exception:
                        pass

            if not inspector.has_table("spoke_pending_commands"):
                conn.execute(text("""
                    CREATE TABLE spoke_pending_commands (
                        id SERIAL PRIMARY KEY,
                        command_id VARCHAR(50) UNIQUE NOT NULL,
                        app_code VARCHAR(50) NOT NULL,
                        action VARCHAR(50) NOT NULL,
                        username VARCHAR(100) NOT NULL,
                        reason VARCHAR(255),
                        status VARCHAR(20) DEFAULT 'PENDING' NOT NULL,
                        issued_by VARCHAR(100) DEFAULT 'Central-IAM' NOT NULL,
                        created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                        executed_at TIMESTAMP WITH TIME ZONE,
                        result_message VARCHAR(500)
                    );
                    CREATE INDEX IF NOT EXISTS idx_spoke_cmd_app_code ON spoke_pending_commands(app_code);
                    CREATE INDEX IF NOT EXISTS idx_spoke_cmd_status ON spoke_pending_commands(status);
                """))

            conn.commit()
    except Exception as e:
        logger.debug("Auto-migration notice: %s", e)


    db = SessionLocal()
    try:
        # 1. Seed Super Admin
        admin = db.query(AdminUser).filter(AdminUser.username == "admin").first()
        if not admin:
            admin = AdminUser(
                username="admin",
                hashed_password=hash_password("admin123"),
                full_name="Somchai N. (IT Security Lead)",
                email="admin.ciam@windowasia.com",
                role="SUPER_ADMIN",
                is_active=True
            )
            db.add(admin)
            logger.info("Created default admin user: admin / admin123")

        # 2. Seed Connected Applications (Real enterprise spokes)
        apps_data = [
            {
                "app_code": "irm",
                "app_name": "Incoming Raw Material (IRM)",
                "connector_type": "REST_API",
                "base_url": "https://irm.windowasia.com",
                "api_key": "sec_irm_mgmt_9a4f21e8d3b76c501e4a",
                "client_id": "irm-spoke-client",
                "client_secret": "sec_irm_oauth_secret_2026",
                "redirect_uris": "https://irm.windowasia.com/auth/callback,http://localhost:3001/auth/callback,http://localhost:3000/portal/callback",
                "sso_enabled": True,
                "health_status": "ONLINE",
                "latency_ms": 32
            },
            {
                "app_code": "qms",
                "app_name": "Quality Management System (QMS)",
                "connector_type": "REST_API",
                "base_url": "https://qms.windowasia.com",
                "api_key": "sec_qms_mgmt_f49b10398dc3a011ef",
                "client_id": "qms-spoke-client",
                "client_secret": "sec_qms_oauth_secret_2026",
                "redirect_uris": "https://qms.windowasia.com/auth/callback,http://localhost:3002/auth/callback,http://localhost:3000/portal/callback",
                "sso_enabled": True,
                "health_status": "ONLINE",
                "latency_ms": 28
            },
            {
                "app_code": "qol",
                "app_name": "QT Online",
                "connector_type": "REST_API",
                "base_url": "https://qol.windowasia.com",
                "api_key": "sec_qol_mgmt_7e1c8430a911bb",
                "client_id": "qol-spoke-client",
                "client_secret": "sec_qol_oauth_secret_2026",
                "redirect_uris": "https://qol.windowasia.com/auth/callback,http://localhost:3000/portal/callback",
                "sso_enabled": True,
                "health_status": "ONLINE",
                "latency_ms": 25
            },
            {
                "app_code": "sap_b1",
                "app_name": "SAP Business One (ERP)",
                "connector_type": "SAP_B1",
                "base_url": "https://sapb1.waapps.net",
                "api_key": "sec_sap_b1_mgmt_8b2e1f409c3d",
                "sap_company_db": "WA_PROD",
                "sap_username": "ciam_reader",
                "sap_password": "",
                "client_id": "sap-b1-spoke-client",
                "client_secret": "sec_sap_b1_oauth_secret_2026",
                "redirect_uris": "http://localhost:3000/portal/callback",
                "sso_enabled": False,
                "health_status": "ONLINE",
                "latency_ms": 22
            },
            {
                "app_code": "ad",
                "app_name": "Active Directory (DC Gateway)",
                "connector_type": "AD_PROXY",
                "base_url": "http://172.18.0.1:3100",
                "api_key": "aa0a27f191208cbe6543c88636d18ff40b9bea422dfc51d426bf920ca54c1823",
                "client_id": "CIAM",
                "client_secret": "aa0a27f191208cbe6543c88636d18ff40b9bea422dfc51d426bf920ca54c1823",
                "sap_company_db": "157.173.219.153",
                "ad_allow_status_patch": False,
                "sso_enabled": False,
                "health_status": "ONLINE",
                "latency_ms": 246
            },
            {
                "app_code": "m365",
                "app_name": "Microsoft 365 (Entra ID & Exchange)",
                "connector_type": "M365",
                "base_url": "https://graph.microsoft.com",
                "api_key": settings.M365_CLIENT_SECRET,
                "client_id": settings.M365_CLIENT_ID,
                "client_secret": settings.M365_CLIENT_SECRET,
                "sap_company_db": settings.M365_TENANT_ID,
                "sso_enabled": False,
                "health_status": "ONLINE",
                "latency_ms": 115
            },
            {
                "app_code": "mtpulse",
                "app_name": "MT Pulse",
                "connector_type": "SSO_ONLY",
                "base_url": "https://wa-mtpulse.wa.net",
                "client_id": "mtpulse-spoke-client",
                "client_secret": "sec_mtpulse_oauth_secret_2026",
                "portal_launch_url": "https://wa-mtpulse.wa.net/auth/start",
                "redirect_uris": "https://wa-mtpulse.wa.net/auth/callback,https://wa-mtpulse.wa.net/api/auth/callback,http://localhost:3000/portal/callback",
                "sso_enabled": True,
                "health_status": "ONLINE",
                "latency_ms": 30
            },
            {
                "app_code": "pfsense_fac",
                "app_name": "pfSense Firewall & VPN (Factory)",
                "connector_type": "PFSENSE",
                "base_url": "http://172.18.0.1:3100/api/v1/pfsense/fac",
                "api_key": "mgmt_ciam_key_9a88b1c0d2e3f4a5",
                "client_id": "pfsense-fac-spoke-client",
                "client_secret": "sec_pfsense_fac_oauth_secret_2026",
                "redirect_uris": "http://localhost:3000/portal/callback",
                "sso_enabled": False,
                "network_policy": "VPN_ONLY",
                "health_status": "ONLINE",
                "latency_ms": 25
            },
            {
                "app_code": "pfsense_ho",
                "app_name": "pfSense Firewall & VPN (Head Office)",
                "connector_type": "PFSENSE",
                "base_url": "http://172.18.0.1:3100/api/v1/pfsense/ho",
                "api_key": "mgmt_ciam_key_9a88b1c0d2e3f4a5",
                "client_id": "pfsense-ho-spoke-client",
                "client_secret": "sec_pfsense_ho_oauth_secret_2026",
                "redirect_uris": "http://localhost:3000/portal/callback",
                "sso_enabled": False,
                "network_policy": "VPN_ONLY",
                "health_status": "ONLINE",
                "latency_ms": 15
            },
            {
                "app_code": "wa_rdt2",
                "app_name": "WA-RDT2 (SAP Remote Desktop)",
                "connector_type": "RDP",
                "base_url": "rdp://WA-RDT2",
                "portal_launch_url": "/api/v1/oauth/portal/rdp/wa_rdt2.rdp",
                "client_id": "wa-rdt2-spoke-client",
                "client_secret": "sec_wa_rdt2_oauth_secret_2026",
                "redirect_uris": "http://localhost:3000/portal/callback",
                "sso_enabled": True,
                "network_policy": "VPN_ONLY",
                "health_status": "ONLINE",
                "latency_ms": 5
            }
        ]

        app_objs = {}
        for item in apps_data:
            app = db.query(ConnectedApplication).filter(ConnectedApplication.app_code == item["app_code"]).first()
            if not app:
                app = ConnectedApplication(
                    app_code=item["app_code"],
                    app_name=item["app_name"],
                    connector_type=item["connector_type"],
                    base_url=item.get("base_url"),
                    api_key=item.get("api_key"),
                    sap_company_db=item.get("sap_company_db"),
                    sap_username=item.get("sap_username"),
                    sap_password=item.get("sap_password"),
                    ad_allow_status_patch=item.get("ad_allow_status_patch", False),
                    client_id=item.get("client_id"),
                    client_secret=item.get("client_secret"),
                    redirect_uris=item.get("redirect_uris"),
                    portal_launch_url=item.get("portal_launch_url"),
                    sso_enabled=item.get("sso_enabled", True),
                    network_policy=item.get("network_policy", "ANYWHERE"),
                    health_status=item["health_status"],
                    latency_ms=item["latency_ms"],
                    last_health_check_at=datetime.now(timezone.utc),
                    last_sync_at=datetime.now(timezone.utc)
                )
                db.add(app)
                db.flush()
            else:
                # Auto-heal legacy 192.168.12.11 base_urls on existing applications
                if app.base_url and "192.168.12.11" in app.base_url:
                    if app.app_code == "ad":
                        app.base_url = "http://172.18.0.1:3100"
                    else:
                        app.base_url = app.base_url.replace("192.168.12.11", "172.18.0.1")
                    logger.info("Auto-healed legacy 192.168 IP for %s to %s", app.app_code, app.base_url)
                # Update client credentials if not already populated
                if not app.client_id:
                    app.client_id = item.get("client_id")
                    app.client_secret = item.get("client_secret")
                    app.redirect_uris = item.get("redirect_uris")
                    app.portal_launch_url = item.get("portal_launch_url")
                    app.sso_enabled = item.get("sso_enabled", True)
                elif item.get("redirect_uris"):
                    target_redirects = item["redirect_uris"]
                    current_redirects = app.redirect_uris or ""
                    if current_redirects.startswith("http://localhost:3000/portal/callback") or current_redirects != target_redirects:
                        app.redirect_uris = target_redirects
                        logger.info("Updated redirect_uris for %s to prioritize spoke callbacks: %s", app.app_code, target_redirects)
                if item.get("sap_company_db") and not app.sap_company_db:
                    app.sap_company_db = item.get("sap_company_db")
                    app.sap_username = item.get("sap_username")
                # Auto-upgrade AD configuration if holding old placeholder key
                if item["app_code"] == "ad":
                    if not app.api_key or app.api_key == "mgmt_ciam_key_9a88b1c0d2e3f4a5":
                        app.api_key = item.get("api_key")
                    if not app.client_secret or app.client_secret == "mgmt_ciam_key_9a88b1c0d2e3f4a5":
                        app.client_secret = item.get("client_secret")
                    if not app.client_id:
                        app.client_id = "CIAM"
                # Auto-upgrade MTPulse redirect_uris and portal_launch_url
                if item["app_code"] == "mtpulse":
                    needed_mt = [
                        "https://wa-mtpulse.wa.net/auth/callback",
                        "https://wa-mtpulse.wa.net/api/auth/callback",
                        "http://localhost:3000/portal/callback"
                    ]
                    cur_uris = [u.strip() for u in (app.redirect_uris or "").split(",") if u.strip()]
                    for nu in needed_mt:
                        if nu not in cur_uris:
                            cur_uris.append(nu)
                    app.redirect_uris = ",".join(cur_uris)
                    app.portal_launch_url = "https://wa-mtpulse.wa.net/auth/start"
                    if not app.client_id:
                        app.client_id = "mtpulse-spoke-client"
                    if not app.base_url:
                        app.base_url = "https://wa-mtpulse.wa.net"
                    app.sso_enabled = True
                    app.network_policy = "VPN_ONLY"
                    app.vpn_restriction_mode = "LOCK_WITH_BANNER"
                    if app.spoke_framework_version == "2.15":
                        app.spoke_framework_version = None
                    logger.info("Ensured MTPulse portal_launch_url configured: %s, network_policy: VPN_ONLY, vpn_restriction_mode: LOCK_WITH_BANNER", app.portal_launch_url)
                # Auto-upgrade WA-RDT2 Remote Desktop configuration
                if item["app_code"] == "wa_rdt2":
                    app.connector_type = "RDP"
                    app.base_url = "rdp://WA-RDT2"
                    app.portal_launch_url = "/api/v1/oauth/portal/rdp/wa_rdt2.rdp"
                    app.sso_enabled = True
                    app.network_policy = "VPN_ONLY"
                    app.vpn_restriction_mode = "LOCK_WITH_BANNER"
                    if not app.client_id:
                        app.client_id = "wa-rdt2-spoke-client"
                    logger.info("Ensured WA-RDT2 RDP Spoke configured: %s, network_policy: VPN_ONLY", app.portal_launch_url)
                db.flush()
            app_objs[item["app_code"]] = app

        # Idempotent backfill of default distinct SSO Portal colors/icons (never overwrites admin customizations)
        try:
            from app.core.portal_branding import DEFAULT_SPOKE_PORTAL_BRANDING
            branding_updated = 0
            for existing_app in db.query(ConnectedApplication).all():
                default_pair = DEFAULT_SPOKE_PORTAL_BRANDING.get((existing_app.app_code or "").lower())
                if not default_pair:
                    continue
                def_color, def_icon = default_pair
                changed = False
                if existing_app.portal_color is None:
                    existing_app.portal_color = def_color
                    changed = True
                if existing_app.portal_icon is None:
                    existing_app.portal_icon = def_icon
                    changed = True
                if changed:
                    branding_updated += 1
            if branding_updated:
                db.commit()
                logger.info("Backfilled default portal branding for %d applications.", branding_updated)
        except Exception as brand_err:
            db.rollback()
            logger.debug("Portal branding backfill notice: %s", brand_err)

        # Auto-heal AD master identities and spoke account mappings:
        # Recover corporate identities wrongly set to inactive in AD due to 04:00 AM sync-absence bug
        ad_app_obj = app_objs.get("ad")
        offboarded_usernames = set()
        try:
            offboard_logs = db.query(IamAuditLog).filter(
                IamAuditLog.action_type == "OFFBOARD",
                IamAuditLog.status == "SUCCESS"
            ).all()
            for l in offboard_logs:
                if l.target_username:
                    offboarded_usernames.add(l.target_username.strip().lower())
        except Exception as e:
            logger.warning("Could not query offboard audit logs: %s", e)

        # Backfill v2.20.0 Event ID, category, severity, and source_app_code on historical audit logs
        try:
            from app.core.audit_events import resolve_event_metadata
            legacy_logs = db.query(IamAuditLog).filter(
                (IamAuditLog.event_id.is_(None)) | (IamAuditLog.source_app_code.is_(None))
            ).limit(5000).all()
            if legacy_logs:
                for row in legacy_logs:
                    src_code = (row.source_app_code or "CIAM").strip().upper()
                    meta = resolve_event_metadata(
                        action_type=row.action_type or "UNKNOWN",
                        explicit_event_id=row.event_id,
                        status=row.status,
                        source_app_code=src_code,
                        explicit_category=row.event_category,
                        explicit_severity=row.severity,
                    )
                    row.event_id = meta["event_id"]
                    row.event_category = meta["event_category"]
                    row.severity = meta["severity"]
                    row.source_app_code = src_code
                    if not row.source_app_name:
                        row.source_app_name = "Central IAM" if src_code == "CIAM" else src_code
                db.commit()
                logger.info("Backfilled Event ID metadata for %d historical audit logs.", len(legacy_logs))
        except Exception as bf_err:
            db.rollback()
            logger.debug("Audit log backfill notice: %s", bf_err)

        all_master_identities = db.query(MasterIdentity).all()
        for cid in all_master_identities:
            u_low = (cid.username or "").strip().lower()
            is_shop_user = (
                u_low.startswith("wa-shop")
                or u_low.startswith("ws-")
                or "wa_shop" in u_low
                or "ws_" in u_low
                or "shop_" in u_low
                or (len(u_low) > 2 and u_low[:2].isdigit() and "-ws" in u_low)
            )
            if is_shop_user:
                # Local pfSense / FreeRADIUS accounts for branch shops MUST NOT be AD accounts
                cid.is_active_in_ad = False
                cid.ad_guid = None
                cid.employee_id = None
                if ad_app_obj:
                    db.query(AppAccountMapping).filter(
                        AppAccountMapping.identity_id == cid.id,
                        AppAccountMapping.application_id == ad_app_obj.id
                    ).delete()
                continue

        # Ensure Pinyada.S (local spoke account in IRM) is treated as Local Acc, not AD
        local_ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == "pinyada.s").first()
        if local_ident:
            local_ident.is_active_in_ad = False
            local_ident.ad_guid = None
            local_ident.employee_id = None
            local_ident.last_login_ad_at = None
            if ad_app_obj:
                db.query(AppAccountMapping).filter(
                    AppAccountMapping.identity_id == local_ident.id,
                    AppAccountMapping.application_id == ad_app_obj.id
                ).delete()
            db.flush()

        # Prune duplicate AppAccountMapping records for the same (application_id, lower(app_username))
        # so distinct multi-account usernames sharing (identity_id, application_id) survive restarts.
        duplicate_groups = (
            db.query(
                AppAccountMapping.application_id,
                func.lower(AppAccountMapping.app_username),
                func.count(AppAccountMapping.id),
            )
            .filter(AppAccountMapping.app_username.isnot(None))
            .group_by(AppAccountMapping.application_id, func.lower(AppAccountMapping.app_username))
            .having(func.count(AppAccountMapping.id) > 1)
            .all()
        )
        for app_id, low_username, count in duplicate_groups:
            records = (
                db.query(AppAccountMapping)
                .filter(
                    AppAccountMapping.application_id == app_id,
                    func.lower(AppAccountMapping.app_username) == low_username,
                )
                .order_by(AppAccountMapping.is_active_in_app.desc(), AppAccountMapping.id.desc())
                .all()
            )
            for redundant in records[1:]:
                db.delete(redundant)
        db.flush()

        # Synchronize remaining AD spoke account mappings to match MasterIdentity AD status
        if ad_app_obj:
            ad_mappings = db.query(AppAccountMapping).filter(AppAccountMapping.application_id == ad_app_obj.id).all()
            for m in ad_mappings:
                if m.identity and m.is_active_in_app != m.identity.is_active_in_ad:
                    m.is_active_in_app = m.identity.is_active_in_ad
            db.flush()

        # 3. Seed Real Master Identities from Active Directory & IRM
        now = datetime.now(timezone.utc)
        real_identities = [
            {
                "username": "Patcha.S",
                "full_name": "Patcha Suksawas",
                "email": "patcha.s@windowasia.com",
                "department": "Purchasing",
                "is_active_in_ad": True,
                "mappings": [
                    {"app": "ad", "role": "Domain Users", "active": True},
                    {"app": "irm", "role": "PU User", "active": True},
                    {"app": "sap_b1", "role": "SAP B1 User", "active": True}
                ]
            },
            {
                "username": "pinyada.r",
                "full_name": "Pinyada Rungrattanaporn",
                "email": "pinyada.r@windowasia.com",
                "department": "Purchasing",
                "is_active_in_ad": True,
                "mappings": [
                    {"app": "ad", "role": "Domain Users", "active": True},
                    {"app": "irm", "role": "PU User", "active": True},
                    {"app": "sap_b1", "role": "SAP B1 User", "active": True}
                ]
            },
            {
                "username": "Chaiwat.N",
                "full_name": "Chaiwat Nilawan",
                "email": "chaiwat.n@windowasia.com",
                "department": "IT",
                "is_active_in_ad": True,
                "mappings": [
                    {"app": "ad", "role": "Domain Users", "active": True},
                    {"app": "irm", "role": "PU User", "active": True},
                    {"app": "sap_b1", "role": "SAP B1 Superuser", "active": True}
                ]
            },
            {
                "username": "Apichai.P",
                "full_name": "Apichai Parimanara",
                "email": "apichai.p@windowasia.com",
                "department": "Purchasing",
                "is_active_in_ad": True,
                "mappings": [
                    {"app": "ad", "role": "Domain Users", "active": True},
                    {"app": "irm", "role": "PU User", "active": True}
                ]
            },
            {
                "username": "Praewwalee.K",
                "full_name": "Praewwalee Khunthong",
                "email": "praewwalee.k@windowasia.com",
                "department": "Purchasing",
                "is_active_in_ad": True,
                "mappings": [
                    {"app": "ad", "role": "Domain Users", "active": True},
                    {"app": "irm", "role": "PU User", "active": True}
                ]
            },
            {
                "username": "Ronnakorn.P",
                "full_name": "Ronnakorn Pinwiset",
                "email": "ronnakorn.p@windowasia.com",
                "department": "IT",
                "is_active_in_ad": True,
                "mappings": [
                    {"app": "ad", "role": "Domain Users", "active": True},
                    {"app": "mtpulse", "role": "User", "active": True}
                ]
            },
            {
                "username": "Wimonpan.P",
                "full_name": "Wimonpan Promsuwan",
                "email": "wimonpan.p@windowasia.com",
                "department": "SC",
                "is_active_in_ad": True,
                "mappings": [
                    {"app": "ad", "role": "Domain Users", "active": True},
                    {"app": "mtpulse", "role": "User", "active": True}
                ]
            },
            {
                "username": "Hermes.N",
                "full_name": "Hermess Nilawan",
                "email": "hermes.n@windowasia.com",
                "department": "Warehouse",
                "is_active_in_ad": False,
                "mappings": [
                    {"app": "irm", "role": "WH User", "active": True}
                ]
            }
        ]

        for item in real_identities:
            ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == item["username"].lower()).first()
            if not ident:
                ident = MasterIdentity(
                    username=item["username"],
                    full_name=item["full_name"],
                    email=item.get("email"),
                    department=item.get("department"),
                    is_active_in_ad=item["is_active_in_ad"],
                    last_login_ad_at=now - timedelta(hours=2)
                )
                db.add(ident)
                db.flush()

                for map_spec in item.get("mappings", []):
                    app_obj = app_objs.get(map_spec["app"])
                    if app_obj:
                        mapping = AppAccountMapping(
                            identity_id=ident.id,
                            application_id=app_obj.id,
                            app_username=ident.username,
                            app_group_name=map_spec["role"],
                            is_active_in_app=map_spec["active"],
                            last_sync_status="IN_SYNC"
                        )
                        db.add(mapping)
                logger.info("Seeded real master identity: %s (%s)", ident.full_name, ident.username)
            else:
                ident.is_active_in_ad = item["is_active_in_ad"]
                if ident.username.lower() == "chaiwat.n":
                    ident.department = "IT"
                elif ident.username.lower() == "wimonpan.p":
                    ident.department = "SC"
                elif item.get("department") and not ident.department:
                    ident.department = item.get("department")

                for map_spec in item.get("mappings", []):
                    app_obj = app_objs.get(map_spec["app"])
                    if app_obj:
                        m = db.query(AppAccountMapping).filter(
                            AppAccountMapping.application_id == app_obj.id,
                            (AppAccountMapping.identity_id == ident.id) |
                            (func.lower(AppAccountMapping.app_username) == ident.username.lower())
                        ).first()
                        if not m:
                            m = AppAccountMapping(
                                identity_id=ident.id,
                                application_id=app_obj.id,
                                app_username=ident.username,
                                app_group_name=map_spec["role"],
                                is_active_in_app=map_spec["active"],
                                last_sync_status="IN_SYNC"
                            )
                            db.add(m)
                        else:
                            m.is_active_in_app = map_spec["active"]
                            m.last_sync_status = "IN_SYNC"

        # Auto-heal phonetic / transliteration duplicate pairs into canonical AD identity
        for canon_u, dup_u in [("wachirawoot.b", "wachirawut.b"), ("duanghathai.p", "duanghatai.p"), ("natcha.s", "nattcha.s")]:
            canonical_ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == canon_u).first()
            duplicate_ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == dup_u).first()
            if canonical_ident and duplicate_ident and canonical_ident.id != duplicate_ident.id:
                logger.info("Auto-healing duplicate %s into canonical %s...", dup_u, canon_u)
                dup_mappings = db.query(AppAccountMapping).filter(AppAccountMapping.identity_id == duplicate_ident.id).all()
                for dm in dup_mappings:
                    dm_low = (dm.app_username or "").strip().lower()
                    existing_cm = db.query(AppAccountMapping).filter(
                        AppAccountMapping.identity_id == canonical_ident.id,
                        AppAccountMapping.application_id == dm.application_id,
                        func.lower(AppAccountMapping.app_username) == dm_low,
                    ).first()
                    if not existing_cm:
                        dm.identity_id = canonical_ident.id
                        dm.last_sync_status = "IN_SYNC" if canonical_ident.is_active_in_ad else "DISCREPANCY"
                    else:
                        db.delete(dm)
                db.flush()
                db.delete(duplicate_ident)
                db.flush()
                logger.info("Successfully merged %s into %s (spoke mappings preserved)", dup_u, canon_u)

        # Correct verified full names for Natcha.S and Natcha.R
        natcha_s_ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == "natcha.s").first()
        if natcha_s_ident:
            natcha_s_ident.full_name = "Natcha Samrongsap"
            db.flush()

        natcha_r_ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == "natcha.r").first()
        if natcha_r_ident:
            natcha_r_ident.full_name = "Natcha Ratsameeruengdet"
            db.flush()

        # Auto-recover MTPulse commands for legitimate IT users
        from app.models.application import SpokePendingCommand
        import secrets
        # Delete any accidental DISABLE_USER commands
        db.query(SpokePendingCommand).filter(
            SpokePendingCommand.app_code == "mtpulse",
            SpokePendingCommand.action == "DISABLE_USER",
            func.lower(SpokePendingCommand.username).in_(["wimonpan.p", "winmonpan.p", "ronnakorn.p"])
        ).delete()

        # Fix misspelled Winmonpan.P to ensure is_active_in_ad is False (Local Spoke account only)
        win_ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == "winmonpan.p").first()
        if win_ident:
            win_ident.is_active_in_ad = False
            ad_app = app_objs.get("ad")
            if ad_app:
                db.query(AppAccountMapping).filter(
                    AppAccountMapping.identity_id == win_ident.id,
                    AppAccountMapping.application_id == ad_app.id
                ).delete()

        # Fix worawut.s: removed from Active Directory, must not be active in AD
        worawut_ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == "worawut.s").first()
        if worawut_ident:
            worawut_ident.is_active_in_ad = False
            ad_app = app_objs.get("ad")
            if ad_app:
                db.query(AppAccountMapping).filter(
                    AppAccountMapping.identity_id == worawut_ident.id,
                    AppAccountMapping.application_id == ad_app.id
                ).delete()

        # Fix Hermes.N: Local non-AD IRM account (Warehouse)
        hermes_ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == "hermes.n").first()
        if hermes_ident:
            hermes_ident.is_active_in_ad = False
            hermes_ident.is_approved_exception = True
            hermes_ident.exception_type = "LOCAL_ACCOUNT"
            hermes_ident.exception_reason = "บัญชีเฉพาะระบบ IRM (Non-AD Local Account)"
            ad_app = app_objs.get("ad")
            if ad_app:
                db.query(AppAccountMapping).filter(
                    AppAccountMapping.identity_id == hermes_ident.id,
                    AppAccountMapping.application_id == ad_app.id
                ).delete()

        # Auto-heal: Ensure any identity marked active in AD but absent from AD account mappings is set to is_active_in_ad = False
        ad_app = app_objs.get("ad")
        if ad_app:
            ad_ident_ids = [r[0] for r in db.query(AppAccountMapping.identity_id).filter(AppAccountMapping.application_id == ad_app.id).all()]
            if ad_ident_ids:
                orphaned_ad_active = (
                    db.query(MasterIdentity)
                    .filter(
                        MasterIdentity.is_active_in_ad == True,
                        MasterIdentity.ad_guid.is_(None),
                        MasterIdentity.last_login_ad_at.is_(None),
                        ~MasterIdentity.id.in_(ad_ident_ids)
                    )
                    .all()
                )
                for orphan in orphaned_ad_active:
                    logger.info("Auto-healing: User '%s' has no Active Directory account mapping. Setting is_active_in_ad = False", orphan.username)
                    orphan.is_active_in_ad = False
                db.flush()

        # Clean up any obsolete recovery commands for MTPulse
        db.query(SpokePendingCommand).filter(
            SpokePendingCommand.app_code == "mtpulse",
            SpokePendingCommand.action == "ENABLE_USER",
            SpokePendingCommand.command_id.like("cmd_recov_%")
        ).delete()

        # Auto-heal: Ensure Julaluck.B (AD) and julaluk.b (M365) are unified permanently
        julaluck_ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == "julaluck.b").first()
        julaluk_ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == "julaluk.b").first()
        if julaluck_ident:
            julaluck_ident.email = "julaluk.b@windowasia.com"
            if julaluk_ident and julaluk_ident.id != julaluck_ident.id:
                # Reassign all spoke mappings from julaluk.b to Julaluck.B
                j_maps = db.query(AppAccountMapping).filter(AppAccountMapping.identity_id == julaluk_ident.id).all()
                for jm in j_maps:
                    jm_low = (jm.app_username or "").strip().lower()
                    existing_tm = db.query(AppAccountMapping).filter(
                        AppAccountMapping.identity_id == julaluck_ident.id,
                        AppAccountMapping.application_id == jm.application_id,
                        func.lower(AppAccountMapping.app_username) == jm_low,
                        AppAccountMapping.id != jm.id
                    ).first()
                    if existing_tm:
                        db.delete(existing_tm)
                    jm.identity_id = julaluck_ident.id
                    jm.last_sync_status = "IN_SYNC" if julaluck_ident.is_active_in_ad else "DISCREPANCY"
                db.flush()
                db.delete(julaluk_ident)
                logger.info("Auto-healed: Unified julaluk.b into Julaluck.B")

            # Also ensure M365 mapping with app_username julaluk.b is assigned to Julaluck.B
            m365_app_lookup = app_objs.get("m365") or db.query(ConnectedApplication).filter(func.lower(ConnectedApplication.app_code) == "m365").first()
            if m365_app_lookup:
                m365_map = db.query(AppAccountMapping).filter(
                    AppAccountMapping.application_id == m365_app_lookup.id,
                    func.lower(AppAccountMapping.app_username) == "julaluk.b"
                ).first()
                if m365_map and m365_map.identity_id != julaluck_ident.id:
                    m365_map.identity_id = julaluck_ident.id
                    m365_map.last_sync_status = "IN_SYNC"
                    logger.info("Auto-healed: Pointed M365 mapping julaluk.b to Julaluck.B")
 
        # 4. Seed Corporate VPN / Office Network Subnets
        vpn_setting = db.query(SystemSetting).filter(SystemSetting.setting_key == "corporate_vpn_networks").first()
        if not vpn_setting:
            vpn_setting = SystemSetting(
                setting_key="corporate_vpn_networks",
                setting_value={
                    "cidrs": [
                        "49.231.185.245/32",
                        "58.8.190.63/32",
                        "10.8.0.0/24",
                        "192.168.0.0/16",
                        "172.18.0.0/16",
                        "127.0.0.1/32",
                        "::1/128"
                    ]
                },
                description="Corporate Office Public IPs and OpenVPN Gateway CIDRs for On-Prem Spoke Security"
            )
            db.add(vpn_setting)
            logger.info("Seeded corporate_vpn_networks setting")

        # 5. Clean up illegitimate emails and non-OU departments in MasterIdentities
        # Rule 1: Email belongs EXCLUSIVELY to users with an active Microsoft 365 mapping
        # Rule 2: Department belongs EXCLUSIVELY to Active Directory accounts with a valid OU
        m365_app_row = db.query(ConnectedApplication).filter(func.lower(ConnectedApplication.app_code) == "m365").first()
        m365_ident_ids = set()
        if m365_app_row:
            m_rows = db.query(AppAccountMapping).filter(
                AppAccountMapping.application_id == m365_app_row.id,
                AppAccountMapping.is_active_in_app == True
            ).all()
            m365_ident_ids = {m.identity_id for m in m_rows if m.identity_id}

        junk_exact = {
            "openvpn", "captive portal", "m365 user", "radius", "firewall",
            "active directory", "wa shop", "general", "employee", "user", "ç",
            "ทั่วไป", "none", "n/a", "-", "null", "undefined"
        }
        junk_substrings = [
            "openvpn", "captive portal", "m365 user", "radius", "firewall",
            "wa shop", "active directory"
        ]
        cleared_emails = 0
        cleared_depts = 0
        all_idents = db.query(MasterIdentity).all()
        for ident in all_idents:
            # Clear email if user does not have active M365 account
            if ident.id not in m365_ident_ids and ident.email:
                ident.email = None
                cleared_emails += 1

            # Clear department if user is not in AD or department is a surrogate/junk string
            d_val = (ident.department or "").strip().lower()
            if not ident.is_active_in_ad and not ident.ad_guid:
                if ident.department:
                    ident.department = None
                    cleared_depts += 1
            elif d_val in junk_exact or any(j in d_val for j in junk_substrings):
                ident.department = None
                cleared_depts += 1

        if cleared_emails > 0 or cleared_depts > 0:
            logger.info("Cleaned up %d non-M365 emails and %d non-OU departments", cleared_emails, cleared_depts)

        # Auto-heal: sanitize admin & identity email addresses and purge non-routable local domains (e.g. @ciam.local)
        from sqlalchemy.orm.attributes import flag_modified
        from app.services.daily_digest_service import sanitize_email_address, is_deliverable_email_domain, _clean_recipient_list
        all_admins = db.query(AdminUser).filter(AdminUser.email != None).all()
        for a in all_admins:
            if not is_deliverable_email_domain(a.email):
                logger.info("Auto-healed AdminUser %s: cleared non-routable email %s", a.username, a.email)
                a.email = None
            else:
                clean_em = sanitize_email_address(a.email)
                if clean_em and clean_em != a.email:
                    logger.info("Auto-healed AdminUser %s email: %s -> %s", a.username, a.email, clean_em)
                    a.email = clean_em

        all_ident_emails = db.query(MasterIdentity).filter(MasterIdentity.email != None).all()
        for ident_em in all_ident_emails:
            if not is_deliverable_email_domain(ident_em.email):
                logger.info("Auto-healed MasterIdentity %s: cleared non-routable email %s", ident_em.username, ident_em.email)
                ident_em.email = None

        digest_setting = db.query(SystemSetting).filter_by(setting_key="daily_email_digest_schedule").first()
        if digest_setting and isinstance(digest_setting.setting_value, dict):
            raw_rcpts = digest_setting.setting_value.get("recipients")
            if raw_rcpts:
                cleaned_rcpts = _clean_recipient_list(raw_rcpts)
                if cleaned_rcpts != raw_rcpts:
                    val_copy = dict(digest_setting.setting_value)
                    val_copy["recipients"] = cleaned_rcpts
                    digest_setting.setting_value = val_copy
                    flag_modified(digest_setting, "setting_value")
                    logger.info("Auto-healed daily_email_digest_schedule recipients: %s -> %s", raw_rcpts, cleaned_rcpts)

        # Auto-heal: Reset falsely cached spoke_sso_status='DISABLED' on SSO-enabled apps at startup
        db.query(ConnectedApplication).filter(
            ConnectedApplication.sso_enabled == True,
            ConnectedApplication.spoke_sso_status == "DISABLED"
        ).update({"spoke_sso_status": "ACTIVE"}, synchronize_session=False)

        # Auto-heal Rollback: Revert falsely marked exceptions caused by blanket System-AutoHeal.
        # Corporate identities (e.g. M365 accounts, @windowasia.com emails, corporate departments)
        # that are not legitimate local users must NOT be exceptions, and must be tracked as Ghost Accounts.
        from sqlalchemy import or_
        known_local_whitelist = {"test.1", "hermes.n", "pinyada.s", "winmonpan.p"}
        autoheal_candidates = (
            db.query(MasterIdentity)
            .filter(
                MasterIdentity.is_approved_exception == True,
                or_(
                    MasterIdentity.exception_approved_by == "System-AutoHeal",
                    MasterIdentity.exception_reason == "บัญชี Local Account ที่สร้างผ่าน Central IAM",
                )
            )
            .all()
        )
        reverted_count = 0
        for ident in autoheal_candidates:
            u_clean = (ident.username or "").strip().lower()
            if u_clean in known_local_whitelist:
                continue

            # Check if this user was explicitly created via AdminUser as a genuine portal local user
            admin_user = (
                db.query(AdminUser)
                .filter(func.lower(AdminUser.username) == u_clean)
                .first()
            )
            has_corp_email = bool(ident.email and ("@windowasia.com" in ident.email.lower() or "@wa.net" in ident.email.lower()))
            if admin_user and admin_user.role == "PORTAL_USER" and not has_corp_email:
                continue

            # Revert false exception on MasterIdentity
            ident.is_approved_exception = False
            ident.exception_type = None
            ident.exception_reason = None
            ident.exception_approved_by = None
            ident.exception_approved_at = None

            # Revert associated mappings
            for m in db.query(AppAccountMapping).filter(AppAccountMapping.identity_id == ident.id).all():
                m.is_approved_exception = False
                m.exception_type = None
                m.exception_reason = None
                m.exception_approved_by = None
                m.exception_approved_at = None
                if m.last_sync_status == "APPROVED_EXCEPTION":
                    m.last_sync_status = "DISCREPANCY"
            reverted_count += 1

        if reverted_count > 0:
            logger.info("Auto-heal rollback: Reverted %d falsely marked exceptions back to normal Ghost Account tracking", reverted_count)

        # Auto-heal: Ensure ONLY designated test account 'Test.1' is marked as LOCAL_ACCOUNT
        # and queued for Spoke provisioning.
        import secrets as _secrets
        from app.models.application import SpokePendingCommand
        test_ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == "test.1").first()
        if test_ident:
            heal_now = datetime.now(timezone.utc)
            direct_infra_codes = {"pfsense_fac", "pfsense_ho", "m365", "sap_b1", "ad", "wa_rdt2"}
            if not test_ident.is_approved_exception or test_ident.exception_type != "LOCAL_ACCOUNT":
                test_ident.is_approved_exception = True
                test_ident.exception_type = "LOCAL_ACCOUNT"
                test_ident.exception_reason = "บัญชี Local Account ทดสอบ (Test.1)"
                test_ident.exception_approved_by = "System-AutoHeal"
                test_ident.exception_approved_at = heal_now

            for m in db.query(AppAccountMapping).filter(AppAccountMapping.identity_id == test_ident.id).all():
                m.is_approved_exception = True
                m.exception_type = "LOCAL_ACCOUNT"
                m.exception_reason = m.exception_reason or "บัญชี Local Account ทดสอบ (Test.1)"
                m.exception_approved_by = m.exception_approved_by or "System-AutoHeal"
                m.exception_approved_at = m.exception_approved_at or heal_now
                app_obj = db.query(ConnectedApplication).filter(ConnectedApplication.id == m.application_id).first()
                is_sso_spoke = bool(app_obj and app_obj.sso_enabled and (app_obj.app_code or "").lower() not in direct_infra_codes)
                if is_sso_spoke and m.is_active_in_app:
                    m.last_sync_status = "PENDING_PROVISION"
                    existing_cmd = (
                        db.query(SpokePendingCommand)
                        .filter(
                            SpokePendingCommand.app_code == app_obj.app_code,
                            SpokePendingCommand.action == "PROVISION_USER",
                            func.lower(SpokePendingCommand.username) == (m.app_username or test_ident.username).lower(),
                            SpokePendingCommand.status.in_(["PENDING", "SENT"]),
                        )
                        .first()
                    )
                    if not existing_cmd:
                        db.add(SpokePendingCommand(
                            command_id=f"cmd_prov_{_secrets.token_hex(4)}",
                            app_code=app_obj.app_code,
                            action="PROVISION_USER",
                            username=m.app_username or test_ident.username,
                            reason="Auto-Heal: Re-queue provisioning to Spoke App",
                            status="PENDING",
                            issued_by="System-AutoHeal",
                            created_at=heal_now,
                        ))
        db.flush()

        # Auto-clean: Remove zero-system orphaned identities (e.g., accounts removed from all spokes & AD)
        from app.services.scheduler import cleanup_orphan_identities
        cleanup_orphan_identities(db)

        # Initialize Web Push VAPID keys & configuration in system_settings (Zero .env dependency)
        try:
            from app.services.web_push_service import get_or_init_web_push_config
            get_or_init_web_push_config(db)
        except Exception as wp_err:
            logger.warning("Web Push VAPID initialization notice: %s", wp_err)

        db.commit()
        logger.info("Database initialization and seeding complete with real data!")
    except Exception as e:
        db.rollback()
        logger.error("Database initialization failed: %s", e)
        raise
    finally:
        db.close()

if __name__ == "__main__":
    init_db()
