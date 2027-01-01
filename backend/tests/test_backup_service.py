import hashlib
import io
import json
import tarfile
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.security import create_access_token
from app.main import app
from app.models.audit import IamAuditLog
from app.models.backup import BackupRun
from app.models.setting import SystemSetting
from app.models.user import AdminUser
from app.services.backup_service import (
    BACKUP_CONFIG_KEY,
    decrypt_backup_bytes,
    encrypt_backup_bytes,
)


def _auth_header(username: str) -> dict:
    token = create_access_token(subject=username)
    return {"Authorization": f"Bearer {token}"}


def _ensure_admin(db, username: str, role: str) -> AdminUser:
    user = db.query(AdminUser).filter(AdminUser.username == username).first()
    if user:
        user.role = role
        user.is_active = True
        user.session_revoked_before = None
        user.last_activity_at = datetime.now(timezone.utc)
        db.commit()
        return user
    user = AdminUser(
        username=username,
        full_name=f"Backup Test {role}",
        email=f"{username}@windowasia.test",
        hashed_password="not-used-in-jwt-test",
        role=role,
        is_active=True,
        last_activity_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def test_backup_aes256_gcm_roundtrip_and_wrong_passphrase():
    raw = b"window-asia-ciam-backup-payload" * 100
    enc = encrypt_backup_bytes(raw, "StrongPassphrase!2027")
    assert enc.startswith(b"CIAMBK01")
    assert enc != raw
    assert decrypt_backup_bytes(enc, "StrongPassphrase!2027") == raw
    with pytest.raises(Exception):
        decrypt_backup_bytes(enc, "WrongPassphrase!2027")


def test_backup_end_to_end_rbac_encryption_download_pull_scripts_and_retention(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "BACKUP_DIR", str(tmp_path))
    tag = uuid4().hex[:6]
    db = SessionLocal()
    admin_names = [
        f"bk_admin_{tag}",
        f"bk_helpdesk_{tag}",
        f"bk_auditor_{tag}",
        f"bk_portal_{tag}",
    ]

    try:
        for name, role in zip(admin_names, ["ADMIN", "IT_HELPDESK", "AUDITOR", "PORTAL_USER"]):
            _ensure_admin(db, name, role)

        db.query(BackupRun).delete()
        db.query(SystemSetting).filter(SystemSetting.setting_key == BACKUP_CONFIG_KEY).delete()
        db.commit()

        client = TestClient(app)
        h_admin = _auth_header(admin_names[0])

        # 1) Strict Admin-only RBAC
        for denied_user in admin_names[1:]:
            assert client.get("/api/v1/backups/overview", headers=_auth_header(denied_user)).status_code == 403
            assert client.post("/api/v1/backups/run-now", headers=_auth_header(denied_user)).status_code == 403

        # 2) Configure backup (enabled, retention=3, encrypted, no Telegram in test)
        r_cfg = client.put(
            "/api/v1/backups/config",
            json={
                "enabled": True,
                "schedule_time": "02:30",
                "retention_count": 3,
                "encrypt_backups": True,
                "include_oidc_keys": True,
                "notify_telegram": False,
                "notify_web_push_on_failure": False,
                "pull_api_enabled": True,
            },
            headers=h_admin,
        )
        assert r_cfg.status_code == 200, r_cfg.text
        assert r_cfg.json()["retention_count"] == 3

        # 3) Rotate encryption passphrase & pull API key (one-time reveal)
        r_pw = client.post("/api/v1/backups/config/rotate-passphrase", headers=h_admin)
        assert r_pw.status_code == 200
        passphrase = r_pw.json()["passphrase"]
        assert len(passphrase) >= 16

        r_key = client.post("/api/v1/backups/config/rotate-key", headers=h_admin)
        assert r_key.status_code == 200
        pull_key = r_key.json()["api_key"]
        assert pull_key.startswith("ciambk_")

        # Overview must mask secrets
        r_ov = client.get("/api/v1/backups/overview", headers=h_admin)
        assert r_ov.status_code == 200
        ov_cfg = r_ov.json()["config"]
        assert pull_key not in json.dumps(ov_cfg)
        assert passphrase not in json.dumps(ov_cfg)
        assert ov_cfg["has_pull_api_key"] is True
        assert ov_cfg["has_passphrase"] is True

        # 4) Run manual backup -> encrypted file on disk + decryptable tar.gz with manifest
        r_run = client.post("/api/v1/backups/run-now", headers=h_admin)
        assert r_run.status_code == 200, r_run.text
        bk1 = r_run.json()
        assert bk1["status"] == "SUCCESS"
        assert bk1["is_encrypted"] is True
        assert bk1["filename"].endswith(".tar.gz.enc")
        assert bk1["sha256"] and len(bk1["sha256"]) == 64

        # Event ID 5305 recorded
        bk_log = (
            db.query(IamAuditLog)
            .filter(IamAuditLog.action_type == "BACKUP_CREATED", IamAuditLog.target_username == bk1["backup_code"])
            .first()
        )
        assert bk_log is not None
        assert bk_log.event_id == 5305

        # 5) Admin web download matches SHA-256 and decrypts cleanly
        r_dl = client.get(f"/api/v1/backups/{bk1['id']}/download", headers=h_admin)
        assert r_dl.status_code == 200
        assert r_dl.headers.get("x-backup-sha256") == bk1["sha256"]
        assert hashlib.sha256(r_dl.content).hexdigest() == bk1["sha256"]

        plain_tar = decrypt_backup_bytes(r_dl.content, passphrase)
        with tarfile.open(fileobj=io.BytesIO(plain_tar), mode="r:gz") as tar:
            names = tar.getnames()
            assert "manifest.json" in names
            assert any(n in names for n in ("database.sqlite3", "database.sql", "database_logical.json"))
            manifest = json.loads(tar.extractfile("manifest.json").read().decode("utf-8"))
            assert manifest["backup_code"] == bk1["backup_code"]

        dl_log = (
            db.query(IamAuditLog)
            .filter(IamAuditLog.action_type == "BACKUP_DOWNLOADED", IamAuditLog.target_username == bk1["backup_code"])
            .first()
        )
        assert dl_log is not None
        assert dl_log.event_id == 5602

        # 6) On-Premise Pull API: reject bad key, allow valid key, update last_pulled_at
        assert client.get("/api/v1/backups/pull/latest", headers={"X-Backup-API-Key": "invalid"}).status_code == 401
        r_meta = client.get("/api/v1/backups/pull/latest", headers={"X-Backup-API-Key": pull_key})
        assert r_meta.status_code == 200
        assert r_meta.json()["backup_code"] == bk1["backup_code"]
        assert r_meta.json()["sha256"] == bk1["sha256"]

        r_pull = client.get("/api/v1/backups/pull/latest/download", headers={"X-Backup-API-Key": pull_key})
        assert r_pull.status_code == 200
        assert r_pull.content == r_dl.content

        db.expire_all()
        bk1_db = db.query(BackupRun).filter(BackupRun.id == bk1["id"]).first()
        assert bk1_db.last_pulled_at is not None

        pull_log = (
            db.query(IamAuditLog)
            .filter(IamAuditLog.action_type == "BACKUP_PULL_DOWNLOADED", IamAuditLog.target_username == bk1["backup_code"])
            .first()
        )
        assert pull_log is not None
        assert pull_log.event_id == 5602

        # 7) Download scripts must never embed real secrets
        for stype in ("windows", "linux", "decrypt"):
            r_sc = client.get(f"/api/v1/backups/scripts/{stype}", headers=h_admin)
            assert r_sc.status_code == 200
            body_txt = r_sc.content.decode("utf-8")
            assert pull_key not in body_txt
            assert passphrase not in body_txt

        # 8) Retention pruning (retention_count=3; run 3 more backups -> total 4 runs, oldest pruned)
        from app.services.backup_service import create_backup

        for idx in range(3):
            create_backup(db, triggered_by=admin_names[0], trigger_type="MANUAL")

        db.expire_all()
        ov_after = client.get("/api/v1/backups/overview", headers=h_admin).json()
        assert ov_after["total_stored_backups"] == 3
        bk1_after = db.query(BackupRun).filter(BackupRun.id == bk1["id"]).first()
        assert bk1_after.status == "PRUNED"
        assert bk1_after.storage_exists is False

        # 9) Manual delete removes stored file & records 4719
        newest_id = ov_after["latest_backup"]["id"]
        r_del = client.delete(f"/api/v1/backups/{newest_id}", headers=h_admin)
        assert r_del.status_code == 200
        assert r_del.json()["status"] == "DELETED"
        assert r_del.json()["storage_exists"] is False
        del_log = db.query(IamAuditLog).filter(IamAuditLog.action_type == "BACKUP_DELETED").first()
        assert del_log is not None
        assert del_log.event_id == 4719
    finally:
        db.query(BackupRun).delete()
        db.query(SystemSetting).filter(SystemSetting.setting_key == BACKUP_CONFIG_KEY).delete()
        db.query(IamAuditLog).filter(
            IamAuditLog.action_type.in_([
                "BACKUP_CREATED",
                "BACKUP_FAILED",
                "BACKUP_DOWNLOADED",
                "BACKUP_PULL_DOWNLOADED",
                "BACKUP_CONFIG_UPDATED",
                "BACKUP_KEY_ROTATED",
                "BACKUP_PASSPHRASE_UPDATED",
                "BACKUP_DELETED",
            ])
        ).delete(synchronize_session=False)
        db.query(AdminUser).filter(AdminUser.username.in_(admin_names)).delete(synchronize_session=False)
        db.commit()
        db.close()
