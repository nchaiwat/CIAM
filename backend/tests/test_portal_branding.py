import uuid
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.database import SessionLocal
from app.core.security import create_access_token
from app.models.application import ConnectedApplication
from app.models.user import AdminUser
from app.initial_data import init_db


def _admin_headers() -> dict:
    db = SessionLocal()
    try:
        admin = db.query(AdminUser).filter(AdminUser.username == "admin").first()
        assert admin is not None
        token = create_access_token(admin.username)
        return {"Authorization": f"Bearer {token}"}
    finally:
        db.close()


def _cleanup_apps(app_codes: list[str]) -> None:
    db = SessionLocal()
    try:
        db.query(ConnectedApplication).filter(
            ConnectedApplication.app_code.in_(app_codes)
        ).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()


def test_register_and_update_portal_branding_and_portal_apps_response():
    client = TestClient(app)
    headers = _admin_headers()
    code = f"brandtest_{uuid.uuid4().hex[:6]}"
    tiny_png_data_url = (
        "data:image/png;base64,"
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
    )

    try:
        reg_resp = client.post(
            "/api/v1/applications",
            headers=headers,
            json={
                "app_code": code,
                "app_name": "Branding Test App",
                "connector_type": "SSO_ONLY",
                "base_url": f"https://{code}.windowasia.com",
                "portal_color": "rose",
                "portal_icon": "rocket",
                "portal_logo_url": "https://example.com/logo.png",
            },
        )
        assert reg_resp.status_code == 200, reg_resp.text
        created = reg_resp.json()
        app_id = created["id"]
        assert created["portal_color"] == "rose"
        assert created["portal_icon"] == "rocket"
        assert created["portal_logo_url"] == "https://example.com/logo.png"

        list_resp = client.get("/api/v1/applications", headers=headers)
        assert list_resp.status_code == 200
        match = next(a for a in list_resp.json() if a["id"] == app_id)
        assert match["portal_color"] == "rose"
        assert match["portal_icon"] == "rocket"
        assert match["portal_logo_url"] == "https://example.com/logo.png"

        cred_resp = client.get(f"/api/v1/applications/{app_id}/credentials", headers=headers)
        assert cred_resp.status_code == 200
        creds = cred_resp.json()
        assert creds["portal_color"] == "rose"
        assert creds["portal_icon"] == "rocket"
        assert creds["portal_logo_url"] == "https://example.com/logo.png"

        portal_resp = client.get("/api/v1/oauth/portal/apps", headers=headers)
        assert portal_resp.status_code == 200
        portal_app = next(a for a in portal_resp.json() if a["app_code"] == code)
        assert portal_app["portal_color"] == "rose"
        assert portal_app["portal_icon"] == "rocket"
        assert portal_app["portal_logo_url"] == "https://example.com/logo.png"

        # Update logo with valid rasterized PNG data URI
        upd_resp = client.patch(
            f"/api/v1/applications/{app_id}",
            headers=headers,
            json={
                "portal_color": "teal",
                "portal_icon": "sparkles",
                "portal_logo_url": tiny_png_data_url,
            },
        )
        assert upd_resp.status_code == 200, upd_resp.text
        updated = upd_resp.json()
        assert updated["portal_color"] == "teal"
        assert updated["portal_icon"] == "sparkles"
        assert updated["portal_logo_url"] == tiny_png_data_url

        # Clearing logo with empty string must set portal_logo_url back to None
        clear_resp = client.patch(
            f"/api/v1/applications/{app_id}",
            headers=headers,
            json={"portal_logo_url": ""},
        )
        assert clear_resp.status_code == 200, clear_resp.text
        assert clear_resp.json()["portal_logo_url"] is None
    finally:
        _cleanup_apps([code])


@pytest.mark.parametrize(
    "payload",
    [
        {"portal_color": "neon-rainbow"},
        {"portal_icon": "../../etc"},
        {"portal_logo_url": "data:image/svg+xml;base64,PHN2Zz48c2NyaXB0PmFsZXJ0KDEpPC9zY3JpcHQ+PC9zdmc+"},
        {"portal_logo_url": "javascript:alert(1)"},
        {"portal_logo_url": "http://169.254.169.254/latest/meta-data/"},
    ],
)
def test_portal_branding_validation_blocks_xss_and_ssrf(payload: dict):
    client = TestClient(app)
    headers = _admin_headers()
    code = f"brandbad_{uuid.uuid4().hex[:6]}"
    try:
        reg_resp = client.post(
            "/api/v1/applications",
            headers=headers,
            json={
                "app_code": code,
                "app_name": "Bad Branding App",
                "connector_type": "SSO_ONLY",
                "base_url": f"https://{code}.windowasia.com",
                **payload,
            },
        )
        assert reg_resp.status_code == 400, f"Expected 400 for {payload}, got {reg_resp.status_code}: {reg_resp.text}"
    finally:
        _cleanup_apps([code])


def test_portal_branding_soft_warning_allows_duplicate_color_and_icon():
    client = TestClient(app)
    headers = _admin_headers()
    code1 = f"dup1_{uuid.uuid4().hex[:6]}"
    code2 = f"dup2_{uuid.uuid4().hex[:6]}"
    try:
        for code in (code1, code2):
            resp = client.post(
                "/api/v1/applications",
                headers=headers,
                json={
                    "app_code": code,
                    "app_name": f"Dup App {code}",
                    "connector_type": "SSO_ONLY",
                    "base_url": f"https://{code}.windowasia.com",
                    "portal_color": "amber",
                    "portal_icon": "boxes",
                },
            )
            assert resp.status_code == 200, resp.text
            assert resp.json()["portal_color"] == "amber"
            assert resp.json()["portal_icon"] == "boxes"
    finally:
        _cleanup_apps([code1, code2])


def test_init_db_backfill_preserves_custom_portal_branding():
    db = SessionLocal()
    try:
        irm = db.query(ConnectedApplication).filter(ConnectedApplication.app_code == "irm").first()
        qms = db.query(ConnectedApplication).filter(ConnectedApplication.app_code == "qms").first()
        assert irm is not None and qms is not None

        orig_irm_color, orig_irm_icon = irm.portal_color, irm.portal_icon
        orig_qms_color, orig_qms_icon = qms.portal_color, qms.portal_icon
        try:
            irm.portal_color = "fuchsia"
            irm.portal_icon = "sparkles"
            qms.portal_color = None
            qms.portal_icon = None
            db.commit()

            init_db()
            db.expire_all()

            irm_after = db.query(ConnectedApplication).filter(ConnectedApplication.app_code == "irm").first()
            qms_after = db.query(ConnectedApplication).filter(ConnectedApplication.app_code == "qms").first()
            assert irm_after.portal_color == "fuchsia"
            assert irm_after.portal_icon == "sparkles"
            assert qms_after.portal_color == "emerald"
            assert qms_after.portal_icon == "clipboard-check"
        finally:
            irm_restore = db.query(ConnectedApplication).filter(ConnectedApplication.app_code == "irm").first()
            qms_restore = db.query(ConnectedApplication).filter(ConnectedApplication.app_code == "qms").first()
            irm_restore.portal_color, irm_restore.portal_icon = orig_irm_color, orig_irm_icon
            qms_restore.portal_color, qms_restore.portal_icon = orig_qms_color, orig_qms_icon
            db.commit()
    finally:
        db.close()
