import io
import zipfile
from pathlib import Path
from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models.audit import IamAuditLog
from app.models.user import AdminUser

client = TestClient(app)


def _get_admin_headers() -> dict:
    res = client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_system_blueprint_admin_access_and_audit():
    """Admin can view and export System Blueprint; both actions write Audit Logs with IP."""
    headers = {**_get_admin_headers(), "X-Forwarded-For": "203.0.113.45"}

    res = client.get("/api/v1/system/blueprint", headers=headers)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["app_code"] == "central_iam"
    assert data["total_sections"] >= 5
    filenames = [s["filename"] for s in data["sections"]]
    assert "01-architecture.md" in filenames
    assert "02-business-flows.md" in filenames
    assert "03-functions-catalog.md" in filenames
    assert "04-data-and-api.md" in filenames
    assert "05-decisions-and-gotchas.md" in filenames
    assert any(s["has_mermaid"] for s in data["sections"])

    export_res = client.get("/api/v1/system/blueprint/export", headers=headers)
    assert export_res.status_code == 200, export_res.text
    assert "text/markdown" in export_res.headers.get("content-type", "")
    assert "CIAM_SYSTEM_BLUEPRINT_" in export_res.headers.get("content-disposition", "")
    assert "# Central IAM — System Application Blueprint" in export_res.text

    db = SessionLocal()
    try:
        view_log = (
            db.query(IamAuditLog)
            .filter(
                IamAuditLog.action_type == "VIEW_SYSTEM_BLUEPRINT",
                IamAuditLog.ip_address == "203.0.113.45",
            )
            .order_by(IamAuditLog.id.desc())
            .first()
        )
        export_log = (
            db.query(IamAuditLog)
            .filter(
                IamAuditLog.action_type == "EXPORT_SYSTEM_BLUEPRINT",
                IamAuditLog.ip_address == "203.0.113.45",
            )
            .order_by(IamAuditLog.id.desc())
            .first()
        )
        assert view_log is not None
        assert export_log is not None
    finally:
        db.close()


def test_system_blueprint_rbac_blocks_non_admin_roles():
    """PORTAL_USER and IT_HELPDESK must receive HTTP 403 Forbidden on Blueprint endpoints."""
    db = SessionLocal()
    portal_username = "bp_test_portal_user"
    helpdesk_username = "bp_test_helpdesk_user"
    try:
        for uname, role in ((portal_username, "PORTAL_USER"), (helpdesk_username, "IT_HELPDESK")):
            existing = db.query(AdminUser).filter(AdminUser.username == uname).first()
            if not existing:
                db.add(
                    AdminUser(
                        username=uname,
                        hashed_password=hash_password("TestPass!2026"),
                        full_name=f"Test {role}",
                        role=role,
                        is_active=True,
                    )
                )
        db.commit()

        portal_token = create_access_token(portal_username)
        helpdesk_token = create_access_token(helpdesk_username)

        for tok in (portal_token, helpdesk_token):
            hdrs = {"Authorization": f"Bearer {tok}"}
            assert client.get("/api/v1/system/blueprint", headers=hdrs).status_code == 403
            assert client.get("/api/v1/system/blueprint/export", headers=hdrs).status_code == 403
            assert client.get("/api/v1/system/blueprint/starter-kit", headers=hdrs).status_code == 403
            assert client.get("/api/v1/system/blueprint/starter-kit/download", headers=hdrs).status_code == 403
    finally:
        for uname in (portal_username, helpdesk_username):
            row = db.query(AdminUser).filter(AdminUser.username == uname).first()
            if row:
                db.delete(row)
        db.commit()
        db.close()


def test_blueprint_markdown_contains_no_real_secrets():
    """ISO 27001 guard: ensure docs/blueprint/*.md and starter-kit/* never leak real keys or passwords."""
    repo_root = Path(__file__).resolve().parents[2]
    bp_dir = repo_root / "docs" / "blueprint"
    kit_dir = repo_root / "starter-kit"
    assert bp_dir.exists()
    assert kit_dir.exists()
    forbidden_fragments = [
        "sec_irm_mgmt_",
        "sec_irm_oauth_",
        "sec_qms_mgmt_",
        "ciam_secure_pass_2026",
        "aa0a27f191208cbe",
        "admin123",
    ]
    for target_file in list(bp_dir.glob("*.md")) + [p for p in kit_dir.rglob("*") if p.is_file()]:
        content = target_file.read_text(encoding="utf-8")
        for frag in forbidden_fragments:
            assert frag not in content, f"Forbidden secret fragment found in {target_file.name}"


def test_starter_kit_manifest_and_zip_download_admin():
    """Admin can view Starter Kit manifest and download a complete ZIP including Spoke Spec + Audit Log."""
    headers = {**_get_admin_headers(), "X-Forwarded-For": "203.0.113.88"}

    manifest_res = client.get("/api/v1/system/blueprint/starter-kit", headers=headers)
    assert manifest_res.status_code == 200, manifest_res.text
    manifest = manifest_res.json()
    assert manifest["total_files"] >= 11
    paths = {f["path"] for f in manifest["files"]}
    expected_paths = {
        "README.md",
        "AGENTS_TEMPLATE.md",
        "GREENFIELD_PROMPT.md",
        "BROWNFIELD_AUDIT_PROMPT.md",
        "GO_LIVE_CHECKLIST.md",
        ".github/PULL_REQUEST_TEMPLATE.md",
        "docs/blueprint/01-architecture.md",
        "docs/blueprint/02-business-flows.md",
        "docs/blueprint/03-functions-catalog.md",
        "docs/blueprint/04-data-and-api.md",
        "docs/blueprint/05-decisions-and-gotchas.md",
    }
    assert expected_paths.issubset(paths)

    zip_res = client.get("/api/v1/system/blueprint/starter-kit/download", headers=headers)
    assert zip_res.status_code == 200, zip_res.text
    assert "application/zip" in zip_res.headers.get("content-type", "")
    assert "WindowAsia_Enterprise_Dev_Starter_Kit_" in zip_res.headers.get("content-disposition", "")

    with zipfile.ZipFile(io.BytesIO(zip_res.content), "r") as zf:
        names = set(zf.namelist())
        for rel in expected_paths:
            assert f"windowasia-dev-starter-kit/{rel}" in names
        assert "windowasia-dev-starter-kit/SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md" in names

    db = SessionLocal()
    try:
        kit_log = (
            db.query(IamAuditLog)
            .filter(
                IamAuditLog.action_type == "EXPORT_STARTER_KIT",
                IamAuditLog.ip_address == "203.0.113.88",
            )
            .order_by(IamAuditLog.id.desc())
            .first()
        )
        assert kit_log is not None
    finally:
        db.close()
