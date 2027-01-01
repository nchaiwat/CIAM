"""
Central IAM Encrypted Database Backup & Off-Site On-Premise Pull Service.

Features:
- Scheduled daily or manual encrypted backups of PostgreSQL (pg_dump or logical snapshot fallback)
  and SQLite (online backup API or logical snapshot fallback).
- Optional inclusion of OIDC RS256 signing keys (*.pem).
- AES-256-GCM encryption with PBKDF2-HMAC-SHA256 (600,000 iterations), magic header b"CIAMBK01".
- SHA-256 integrity hash, atomic file write, retention pruning, and path-traversal guards.
- Zero-embedded-secret pull scripts (Windows PowerShell, Linux/NAS Bash) & offline Python decryptor.
"""
import base64
import hashlib
import hmac
import io
import json
import logging
import os
import re
import secrets
import shutil
import sqlite3
import subprocess
import tarfile
import tempfile
import time
import uuid
from datetime import date, datetime, time as dt_time, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from sqlalchemy import desc, select, text
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.core.config import settings
from app.core.database import Base, engine
from app.models.audit import IamAuditLog
from app.models.backup import BackupRun
from app.models.setting import SystemSetting

logger = logging.getLogger("ciam.backup")

BACKUP_CONFIG_KEY = "ciam_backup_config"
BANGKOK_TZ = timezone(timedelta(hours=7))

MAGIC_HEADER = b"CIAMBK01"
PBKDF2_ITERATIONS = 600_000
SALT_SIZE = 16
NONCE_SIZE = 12

DEFAULT_BACKUP_CONFIG: Dict[str, Any] = {
    "enabled": False,
    "schedule_time": "02:30",
    "retention_count": 14,
    "encrypt_backups": True,
    "include_oidc_keys": True,
    "notify_telegram": True,
    "notify_web_push_on_failure": True,
    "pull_api_enabled": True,
    "pull_api_key_encrypted": "",
    "pull_api_key_hash": "",
    "pull_api_key_preview": "",
    "passphrase_encrypted": "",
    "passphrase_preview": "",
    "last_run_at": None,
    "last_status": "IDLE",
    "last_summary": None,
    "last_scheduled_date": None,
}

_BACKEND_DIR = Path(__file__).resolve().parent.parent.parent


# ---------------------------------------------------------------------------
# Crypto & Path Helpers
# ---------------------------------------------------------------------------

def _get_fernet() -> Fernet:
    digest = hashlib.sha256((settings.SECRET_KEY or "ciam-fallback-secret").encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def _encrypt_secret(plain: str) -> str:
    if not plain:
        return ""
    return _get_fernet().encrypt(plain.encode("utf-8")).decode("utf-8")


def _decrypt_secret(token: str) -> str:
    if not token:
        return ""
    try:
        return _get_fernet().decrypt(token.encode("utf-8")).decode("utf-8")
    except (InvalidToken, Exception):
        return ""


def _hash_key(plain: str) -> str:
    return hashlib.sha256((plain or "").encode("utf-8")).hexdigest()


def _mask_secret(plain: str) -> str:
    if not plain:
        return ""
    if len(plain) <= 10:
        return "****"
    return f"{plain[:6]}...{plain[-4:]}"


def get_backup_dir() -> Path:
    configured = (getattr(settings, "BACKUP_DIR", "") or os.environ.get("BACKUP_DIR") or "").strip()
    target = Path(configured) if configured else (_BACKEND_DIR / "backups")
    target.mkdir(parents=True, exist_ok=True)
    return target.resolve()


def _get_keys_dir() -> Path:
    configured = (os.environ.get("KEYS_DIR") or "").strip()
    if configured:
        return Path(configured)
    return _BACKEND_DIR / "keys"


def _derive_aes_key(passphrase: str, salt: bytes) -> bytes:
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=PBKDF2_ITERATIONS,
    )
    return kdf.derive(passphrase.encode("utf-8"))


def encrypt_backup_bytes(plaintext: bytes, passphrase: str) -> bytes:
    """Encrypt archive bytes using AES-256-GCM + PBKDF2-HMAC-SHA256 with CIAMBK01 header."""
    if not passphrase:
        raise ValueError("Encryption passphrase is required")
    salt = secrets.token_bytes(SALT_SIZE)
    nonce = secrets.token_bytes(NONCE_SIZE)
    key = _derive_aes_key(passphrase, salt)
    aesgcm = AESGCM(key)
    ciphertext = aesgcm.encrypt(nonce, plaintext, MAGIC_HEADER)
    return MAGIC_HEADER + salt + nonce + ciphertext


def decrypt_backup_bytes(blob: bytes, passphrase: str) -> bytes:
    """Decrypt CIAMBK01 AES-256-GCM encrypted backup bytes."""
    min_len = len(MAGIC_HEADER) + SALT_SIZE + NONCE_SIZE + 16
    if len(blob) < min_len or not blob.startswith(MAGIC_HEADER):
        raise ValueError("Invalid encrypted backup file format")
    pos = len(MAGIC_HEADER)
    salt = blob[pos : pos + SALT_SIZE]
    pos += SALT_SIZE
    nonce = blob[pos : pos + NONCE_SIZE]
    pos += NONCE_SIZE
    ciphertext = blob[pos:]
    key = _derive_aes_key(passphrase, salt)
    aesgcm = AESGCM(key)
    return aesgcm.decrypt(nonce, ciphertext, MAGIC_HEADER)


# ---------------------------------------------------------------------------
# Configuration Management
# ---------------------------------------------------------------------------

def _load_raw_config(db: Session) -> Tuple[Optional[SystemSetting], Dict[str, Any]]:
    setting = db.query(SystemSetting).filter_by(setting_key=BACKUP_CONFIG_KEY).first()
    if not setting or not isinstance(setting.setting_value, dict):
        return setting, dict(DEFAULT_BACKUP_CONFIG)
    return setting, {**DEFAULT_BACKUP_CONFIG, **setting.setting_value}


def _save_raw_config(db: Session, setting: Optional[SystemSetting], cfg: Dict[str, Any]) -> None:
    if setting is None:
        setting = SystemSetting(
            setting_key=BACKUP_CONFIG_KEY,
            setting_value=dict(cfg),
            description="Central IAM automated encrypted database backup & on-premise pull settings",
        )
        db.add(setting)
    else:
        setting.setting_value = dict(cfg)
        flag_modified(setting, "setting_value")
    db.flush()


def _calculate_next_run_iso(schedule_time: str) -> Optional[str]:
    try:
        parts = str(schedule_time or "02:30").strip().split(":")
        h = int(parts[0])
        m = int(parts[1]) if len(parts) > 1 else 0
        now_bkk = datetime.now(timezone.utc).astimezone(BANGKOK_TZ)
        nxt = now_bkk.replace(hour=h, minute=m, second=0, microsecond=0)
        if nxt <= now_bkk:
            nxt += timedelta(days=1)
        return nxt.isoformat()
    except Exception:
        return None


def get_backup_config(db: Session) -> Dict[str, Any]:
    _, cfg = _load_raw_config(db)
    has_key = bool(cfg.get("pull_api_key_hash"))
    has_pass = bool(cfg.get("passphrase_encrypted"))
    return {
        "enabled": bool(cfg.get("enabled", False)),
        "schedule_time": str(cfg.get("schedule_time") or "02:30"),
        "retention_count": int(cfg.get("retention_count") or 14),
        "encrypt_backups": bool(cfg.get("encrypt_backups", True)),
        "include_oidc_keys": bool(cfg.get("include_oidc_keys", True)),
        "notify_telegram": bool(cfg.get("notify_telegram", True)),
        "notify_web_push_on_failure": bool(cfg.get("notify_web_push_on_failure", True)),
        "pull_api_enabled": bool(cfg.get("pull_api_enabled", True)),
        "has_pull_api_key": has_key,
        "pull_api_key_masked": str(cfg.get("pull_api_key_preview") or "") if has_key else "",
        "has_passphrase": has_pass,
        "passphrase_masked": str(cfg.get("passphrase_preview") or "") if has_pass else "",
        "backup_dir": str(get_backup_dir()),
        "last_run_at": cfg.get("last_run_at"),
        "last_status": cfg.get("last_status") or "IDLE",
        "last_summary": cfg.get("last_summary"),
        "last_scheduled_date": cfg.get("last_scheduled_date"),
        "next_run_at": _calculate_next_run_iso(str(cfg.get("schedule_time") or "02:30")),
    }


def save_backup_config(
    db: Session,
    update_data: Dict[str, Any],
    actor_username: str,
    client_ip: str = "127.0.0.1",
) -> Dict[str, Any]:
    setting, cfg = _load_raw_config(db)

    if update_data.get("enabled") is not None:
        cfg["enabled"] = bool(update_data["enabled"])
    if update_data.get("schedule_time"):
        raw_t = str(update_data["schedule_time"]).strip()
        parts = raw_t.split(":")
        if len(parts) < 2:
            raise ValueError("รูปแบบเวลาไม่ถูกต้อง (ต้องเป็น HH:MM)")
        h, m = int(parts[0]), int(parts[1])
        if not (0 <= h <= 23 and 0 <= m <= 59):
            raise ValueError("เวลาที่ระบุไม่อยู่ในช่วง 00:00–23:59")
        cfg["schedule_time"] = f"{h:02d}:{m:02d}"
    if update_data.get("retention_count") is not None:
        cfg["retention_count"] = max(3, min(90, int(update_data["retention_count"])))
    if update_data.get("encrypt_backups") is not None:
        cfg["encrypt_backups"] = bool(update_data["encrypt_backups"])
    if update_data.get("include_oidc_keys") is not None:
        cfg["include_oidc_keys"] = bool(update_data["include_oidc_keys"])
    if update_data.get("notify_telegram") is not None:
        cfg["notify_telegram"] = bool(update_data["notify_telegram"])
    if update_data.get("notify_web_push_on_failure") is not None:
        cfg["notify_web_push_on_failure"] = bool(update_data["notify_web_push_on_failure"])
    if update_data.get("pull_api_enabled") is not None:
        cfg["pull_api_enabled"] = bool(update_data["pull_api_enabled"])

    if update_data.get("passphrase"):
        pw = str(update_data["passphrase"]).strip()
        if len(pw) < 12:
            raise ValueError("รหัสผ่านเข้ารหัส Backup ต้องยาวอย่างน้อย 12 ตัวอักษร")
        cfg["passphrase_encrypted"] = _encrypt_secret(pw)
        cfg["passphrase_preview"] = _mask_secret(pw)

    _save_raw_config(db, setting, cfg)
    db.add(IamAuditLog(
        actor_username=actor_username,
        action_type="BACKUP_CONFIG_UPDATED",
        target_username="CIAM_BACKUP",
        affected_app_code="CIAM",
        execution_mode="ADMIN_CONFIG",
        ip_address=client_ip,
        status="SUCCESS",
        reason=(
            f"อัปเดตการตั้งค่า Database Backup (enabled={cfg['enabled']}, "
            f"time={cfg['schedule_time']}, retention={cfg['retention_count']}, "
            f"encrypt={cfg['encrypt_backups']}, pull_api={cfg['pull_api_enabled']})"
        ),
    ))
    db.commit()
    return get_backup_config(db)


def rotate_backup_pull_api_key(
    db: Session,
    actor_username: str,
    client_ip: str = "127.0.0.1",
) -> Dict[str, str]:
    setting, cfg = _load_raw_config(db)
    plain_key = f"ciambk_{secrets.token_urlsafe(32)}"
    masked = _mask_secret(plain_key)
    cfg["pull_api_key_encrypted"] = _encrypt_secret(plain_key)
    cfg["pull_api_key_hash"] = _hash_key(plain_key)
    cfg["pull_api_key_preview"] = masked
    _save_raw_config(db, setting, cfg)
    db.add(IamAuditLog(
        actor_username=actor_username,
        action_type="BACKUP_KEY_ROTATED",
        target_username="CIAM_BACKUP",
        affected_app_code="CIAM",
        execution_mode="ADMIN_CONFIG",
        ip_address=client_ip,
        status="SUCCESS",
        reason="สร้าง/หมุนเวียน On-Premise Backup Pull API Key ใหม่",
    ))
    db.commit()
    return {"api_key": plain_key, "api_key_masked": masked}


def rotate_backup_passphrase(
    db: Session,
    actor_username: str,
    client_ip: str = "127.0.0.1",
    custom_passphrase: Optional[str] = None,
) -> Dict[str, str]:
    setting, cfg = _load_raw_config(db)
    if custom_passphrase and custom_passphrase.strip():
        pw = custom_passphrase.strip()
        if len(pw) < 12:
            raise ValueError("รหัสผ่านเข้ารหัส Backup ต้องยาวอย่างน้อย 12 ตัวอักษร")
    else:
        pw = secrets.token_urlsafe(24)
    masked = _mask_secret(pw)
    cfg["passphrase_encrypted"] = _encrypt_secret(pw)
    cfg["passphrase_preview"] = masked
    _save_raw_config(db, setting, cfg)
    db.add(IamAuditLog(
        actor_username=actor_username,
        action_type="BACKUP_PASSPHRASE_UPDATED",
        target_username="CIAM_BACKUP",
        affected_app_code="CIAM",
        execution_mode="ADMIN_CONFIG",
        ip_address=client_ip,
        status="SUCCESS",
        reason="สร้าง/เปลี่ยนรหัสผ่านเข้ารหัส Backup (AES-256-GCM)",
    ))
    db.commit()
    return {"passphrase": pw, "passphrase_masked": masked}


def verify_backup_pull_api_key(db: Session, raw_key: Optional[str]) -> bool:
    if not raw_key or not raw_key.strip():
        return False
    _, cfg = _load_raw_config(db)
    if not cfg.get("pull_api_enabled", True):
        return False
    expected_hash = str(cfg.get("pull_api_key_hash") or "").strip()
    if not expected_hash:
        return False
    provided_hash = _hash_key(raw_key.strip())
    return hmac.compare_digest(expected_hash, provided_hash)


def _get_or_create_passphrase(db: Session, setting: Optional[SystemSetting], cfg: Dict[str, Any]) -> str:
    enc = str(cfg.get("passphrase_encrypted") or "").strip()
    if enc:
        plain = _decrypt_secret(enc)
        if plain:
            return plain
    generated = secrets.token_urlsafe(24)
    cfg["passphrase_encrypted"] = _encrypt_secret(generated)
    cfg["passphrase_preview"] = _mask_secret(generated)
    _save_raw_config(db, setting, cfg)
    return generated


# ---------------------------------------------------------------------------
# Database Dump Helpers
# ---------------------------------------------------------------------------

def _json_default(val: Any) -> Any:
    if isinstance(val, datetime):
        aware = val if val.tzinfo else val.replace(tzinfo=timezone.utc)
        return aware.isoformat()
    if isinstance(val, (date, dt_time)):
        return val.isoformat()
    if isinstance(val, Decimal):
        return str(val)
    if isinstance(val, (bytes, bytearray)):
        return base64.b64encode(bytes(val)).decode("ascii")
    return str(val)


def _collect_table_stats_and_logical_dump(db: Session) -> Tuple[bytes, Dict[str, int], int]:
    """Export all SQLAlchemy metadata tables as portable UTF-8 JSON snapshot."""
    tables_data: Dict[str, List[Dict[str, Any]]] = {}
    table_counts: Dict[str, int] = {}
    total_rows = 0

    for table in Base.metadata.sorted_tables:
        try:
            rows = db.execute(select(table)).mappings().all()
            row_list = [dict(r) for r in rows]
        except Exception as exc:
            logger.warning("Logical snapshot skipped table %s: %s", table.name, exc)
            continue
        tables_data[table.name] = row_list
        table_counts[table.name] = len(row_list)
        total_rows += len(row_list)

    payload = {
        "schema_version": "1.0",
        "exported_at_utc": datetime.now(timezone.utc).isoformat(),
        "table_counts": table_counts,
        "total_rows": total_rows,
        "tables": tables_data,
    }
    raw_bytes = json.dumps(payload, default=_json_default, ensure_ascii=False).encode("utf-8")
    return raw_bytes, table_counts, total_rows


def _count_table_rows(db: Session) -> Tuple[Dict[str, int], int]:
    counts: Dict[str, int] = {}
    total = 0
    for table in Base.metadata.sorted_tables:
        try:
            cnt = db.execute(text(f'SELECT COUNT(*) FROM "{table.name}"')).scalar() or 0
            counts[table.name] = int(cnt)
            total += int(cnt)
        except Exception:
            continue
    return counts, total


def _parse_pg_dump_major(pg_dump_path: str) -> Optional[int]:
    try:
        res = subprocess.run(
            [pg_dump_path, "--version"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        m = re.search(r"(\d+)(?:\.\d+)?", res.stdout or "")
        return int(m.group(1)) if m else None
    except Exception:
        return None


def _get_pg_server_major(db: Session) -> Optional[int]:
    try:
        ver_num = db.execute(text("SHOW server_version_num")).scalar()
        if ver_num is None:
            return None
        return int(ver_num) // 10000
    except Exception:
        return None


def _try_pg_dump(db: Session, dest_sql_path: Path) -> Tuple[bool, str]:
    pg_dump_bin = shutil.which("pg_dump")
    if not pg_dump_bin:
        return False, "pg_dump binary not installed"

    client_major = _parse_pg_dump_major(pg_dump_bin)
    server_major = _get_pg_server_major(db)
    if client_major is not None and server_major is not None and client_major < server_major:
        return False, f"pg_dump v{client_major} older than PostgreSQL server v{server_major}"

    url = engine.url
    env = os.environ.copy()
    if url.password:
        env["PGPASSWORD"] = str(url.password)
    cmd = [
        pg_dump_bin,
        "--no-owner",
        "--no-privileges",
        "--clean",
        "--if-exists",
        "-h",
        str(url.host or settings.POSTGRES_HOST or "localhost"),
        "-p",
        str(url.port or settings.POSTGRES_PORT or 5432),
        "-U",
        str(url.username or settings.POSTGRES_USER or "postgres"),
        "-d",
        str(url.database or settings.POSTGRES_DB or "central_iam"),
        "-f",
        str(dest_sql_path),
    ]
    res = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=300, check=False)
    if res.returncode != 0 or not dest_sql_path.exists() or dest_sql_path.stat().st_size == 0:
        err = (res.stderr or res.stdout or "pg_dump failed")[:300]
        return False, err
    return True, "ok"


def _sqlite_online_backup(dest_path: Path) -> bool:
    db_path = engine.url.database
    if not db_path or db_path == ":memory:":
        return False
    src_path = Path(db_path)
    if not src_path.exists():
        return False
    src_conn = sqlite3.connect(str(src_path))
    dst_conn = sqlite3.connect(str(dest_path))
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()
    return dest_path.exists() and dest_path.stat().st_size > 0


# ---------------------------------------------------------------------------
# Backup Execution, Retention & Management
# ---------------------------------------------------------------------------

def _prune_old_backups(db: Session, retention_count: int) -> int:
    keep = max(3, int(retention_count or 14))
    stored_runs = (
        db.query(BackupRun)
        .filter(BackupRun.status == "SUCCESS", BackupRun.storage_exists == True)
        .order_by(desc(BackupRun.created_at), desc(BackupRun.id))
        .all()
    )
    pruned = 0
    backup_dir = get_backup_dir()
    for old_run in stored_runs[keep:]:
        try:
            candidate = Path(old_run.file_path).resolve()
            if candidate.parent == backup_dir and candidate.exists():
                candidate.unlink()
        except Exception as exc:
            logger.warning("Failed removing pruned backup %s: %s", old_run.filename, exc)
        old_run.storage_exists = False
        old_run.status = "PRUNED"
        pruned += 1
    if pruned:
        db.flush()
    return pruned


def create_backup(
    db: Session,
    triggered_by: str,
    trigger_type: str = "MANUAL",
    client_ip: str = "127.0.0.1",
) -> BackupRun:
    """Create a complete (optionally AES-256-GCM encrypted) backup archive of the Central IAM database."""
    started = time.monotonic()
    now_utc = datetime.now(timezone.utc)
    now_bkk = now_utc.astimezone(BANGKOK_TZ)
    stamp = now_bkk.strftime("%Y%m%d_%H%M%S")
    rand_tag = uuid.uuid4().hex[:6].upper()
    backup_code = f"BK-{stamp}-{rand_tag}"

    setting, cfg = _load_raw_config(db)
    encrypt_enabled = bool(cfg.get("encrypt_backups", True))
    include_keys = bool(cfg.get("include_oidc_keys", True))
    retention_count = int(cfg.get("retention_count") or 14)
    dialect_name = (engine.dialect.name or "sqlite").lower()

    ext = ".tar.gz.enc" if encrypt_enabled else ".tar.gz"
    filename = f"ciam_backup_{stamp}_{rand_tag.lower()}{ext}"
    backup_dir = get_backup_dir()
    final_path = (backup_dir / filename).resolve()

    run = BackupRun(
        backup_code=backup_code,
        filename=filename,
        file_path=str(final_path),
        storage_exists=False,
        status="FAILED",
        triggered_by=(triggered_by or "SYSTEM")[:100],
        trigger_type="AUTO_SCHEDULED" if trigger_type == "AUTO_SCHEDULED" else "MANUAL",
        db_engine="postgresql" if "postgres" in dialect_name else dialect_name,
        backup_method="pending",
        is_encrypted=encrypt_enabled,
        includes_oidc_keys=False,
        created_at=now_utc,
    )

    try:
        table_counts: Dict[str, int] = {}
        total_rows = 0
        backup_method = "logical_snapshot"
        keys_included: List[str] = []

        tar_buffer = io.BytesIO()
        with tempfile.TemporaryDirectory(prefix="ciam_bk_") as tmp_dir_str:
            tmp_dir = Path(tmp_dir_str)
            with tarfile.open(fileobj=tar_buffer, mode="w:gz") as tar:
                if "postgres" in dialect_name:
                    sql_path = tmp_dir / "database.sql"
                    ok, reason = _try_pg_dump(db, sql_path)
                    if ok:
                        backup_method = "pg_dump"
                        table_counts, total_rows = _count_table_rows(db)
                        tar.add(str(sql_path), arcname="database.sql")
                    else:
                        logger.warning("Falling back to logical snapshot (%s)", reason)
                        logical_bytes, table_counts, total_rows = _collect_table_stats_and_logical_dump(db)
                        backup_method = "logical_snapshot"
                        info = tarfile.TarInfo(name="database_logical.json")
                        info.size = len(logical_bytes)
                        tar.addfile(info, io.BytesIO(logical_bytes))
                else:
                    sqlite_path = tmp_dir / "database.sqlite3"
                    if _sqlite_online_backup(sqlite_path):
                        backup_method = "sqlite_backup"
                        table_counts, total_rows = _count_table_rows(db)
                        tar.add(str(sqlite_path), arcname="database.sqlite3")
                    else:
                        logical_bytes, table_counts, total_rows = _collect_table_stats_and_logical_dump(db)
                        backup_method = "logical_snapshot"
                        info = tarfile.TarInfo(name="database_logical.json")
                        info.size = len(logical_bytes)
                        tar.addfile(info, io.BytesIO(logical_bytes))

                # Optionally bundle OIDC signing keys (*.pem)
                if include_keys:
                    keys_dir = _get_keys_dir()
                    if keys_dir.exists() and keys_dir.is_dir():
                        for pem_file in sorted(keys_dir.glob("*.pem")):
                            if pem_file.is_file():
                                tar.add(str(pem_file), arcname=f"keys/{pem_file.name}")
                                keys_included.append(pem_file.name)

                manifest = {
                    "backup_code": backup_code,
                    "created_at_utc": now_utc.isoformat(),
                    "created_at_bkk": now_bkk.strftime("%Y-%m-%d %H:%M:%S ICT"),
                    "db_engine": run.db_engine,
                    "backup_method": backup_method,
                    "is_encrypted": encrypt_enabled,
                    "includes_oidc_keys": bool(keys_included),
                    "oidc_key_files": keys_included,
                    "table_count": len(table_counts),
                    "total_rows": total_rows,
                    "table_counts": table_counts,
                }
                manifest_bytes = json.dumps(manifest, indent=2, ensure_ascii=False).encode("utf-8")
                m_info = tarfile.TarInfo(name="manifest.json")
                m_info.size = len(manifest_bytes)
                tar.addfile(m_info, io.BytesIO(manifest_bytes))

        archive_bytes = tar_buffer.getvalue()
        if encrypt_enabled:
            passphrase = _get_or_create_passphrase(db, setting, cfg)
            payload_bytes = encrypt_backup_bytes(archive_bytes, passphrase)
        else:
            payload_bytes = archive_bytes

        sha256_hex = hashlib.sha256(payload_bytes).hexdigest()

        # Atomic write to backup_dir
        fd, tmp_file_str = tempfile.mkstemp(prefix=".tmp_bk_", dir=str(backup_dir))
        try:
            with os.fdopen(fd, "wb") as out_f:
                out_f.write(payload_bytes)
                out_f.flush()
                os.fsync(out_f.fileno())
            os.replace(tmp_file_str, str(final_path))
        except Exception:
            if os.path.exists(tmp_file_str):
                os.unlink(tmp_file_str)
            raise

        duration_ms = int((time.monotonic() - started) * 1000)
        run.storage_exists = True
        run.status = "SUCCESS"
        run.backup_method = backup_method
        run.includes_oidc_keys = bool(keys_included)
        run.size_bytes = len(payload_bytes)
        run.sha256 = sha256_hex
        run.table_count = len(table_counts)
        run.total_rows = total_rows
        run.duration_ms = duration_ms
        db.add(run)
        db.flush()

        pruned = _prune_old_backups(db, retention_count)
        size_mb = round(len(payload_bytes) / (1024 * 1024), 2)
        summary_msg = (
            f"สำรองข้อมูลสำเร็จ ({filename}): {size_mb} MB | {len(table_counts)} ตาราง | "
            f"{total_rows} แถว | วิธี: {backup_method}"
            + (f" | ลบไฟล์เก่า {pruned} ไฟล์" if pruned else "")
        )

        cfg["last_run_at"] = now_utc.isoformat()
        cfg["last_status"] = "SUCCESS"
        cfg["last_summary"] = summary_msg
        if trigger_type == "AUTO_SCHEDULED":
            cfg["last_scheduled_date"] = now_bkk.strftime("%Y-%m-%d")
        _save_raw_config(db, setting, cfg)

        db.add(IamAuditLog(
            actor_username=triggered_by,
            action_type="BACKUP_CREATED",
            target_username=backup_code,
            affected_app_code="CIAM",
            execution_mode=backup_method.upper(),
            ip_address=client_ip,
            status="SUCCESS",
            reason=summary_msg,
            details=json.dumps({
                "backup_code": backup_code,
                "filename": filename,
                "size_bytes": len(payload_bytes),
                "sha256": sha256_hex,
                "is_encrypted": encrypt_enabled,
                "includes_oidc_keys": bool(keys_included),
                "pruned_count": pruned,
            }, ensure_ascii=False),
        ))
        db.commit()
        db.refresh(run)
        return run

    except Exception as exc:
        db.rollback()
        duration_ms = int((time.monotonic() - started) * 1000)
        err_str = str(exc)[:500]
        logger.exception("Database backup failed: %s", err_str)

        run.storage_exists = False
        run.status = "FAILED"
        run.duration_ms = duration_ms
        run.error_message = err_str
        db.add(run)

        setting2, cfg2 = _load_raw_config(db)
        cfg2["last_run_at"] = now_utc.isoformat()
        cfg2["last_status"] = "FAILED"
        cfg2["last_summary"] = f"สำรองข้อมูลล้มเหลว: {err_str}"
        if trigger_type == "AUTO_SCHEDULED":
            cfg2["last_scheduled_date"] = now_bkk.strftime("%Y-%m-%d")
        _save_raw_config(db, setting2, cfg2)

        db.add(IamAuditLog(
            actor_username=triggered_by,
            action_type="BACKUP_FAILED",
            target_username=backup_code,
            affected_app_code="CIAM",
            execution_mode="BACKUP",
            ip_address=client_ip,
            status="FAILED",
            reason=f"สำรองข้อมูลฐานข้อมูลล้มเหลว: {err_str}",
        ))
        db.commit()
        db.refresh(run)
        return run


def resolve_backup_file_path(run: BackupRun) -> Path:
    """Strictly verify backup file exists on disk and stays inside backup_dir."""
    if not run or not run.storage_exists or not run.file_path:
        raise FileNotFoundError("ไม่พบไฟล์ Backup บนเซิร์ฟเวอร์ (อาจถูกลบหรือหมดอายุ Retention แล้ว)")
    backup_dir = get_backup_dir()
    candidate = Path(run.file_path).resolve()
    if candidate.parent != backup_dir:
        raise PermissionError("ไม่อนุญาตให้เข้าถึงไฟล์นอกโฟลเดอร์ Backup")
    if not candidate.exists() or not candidate.is_file():
        raise FileNotFoundError("ไม่พบไฟล์ Backup บนดิสก์")
    return candidate


def delete_backup_run(
    db: Session,
    backup_id: int,
    actor_username: str,
    client_ip: str = "127.0.0.1",
) -> BackupRun:
    run = db.query(BackupRun).filter(BackupRun.id == backup_id).first()
    if not run:
        raise FileNotFoundError("ไม่พบประวัติการสำรองข้อมูลที่ระบุ")
    try:
        backup_dir = get_backup_dir()
        candidate = Path(run.file_path).resolve()
        if candidate.parent == backup_dir and candidate.exists():
            candidate.unlink()
    except Exception as exc:
        logger.warning("Failed deleting backup file %s: %s", run.filename, exc)

    run.storage_exists = False
    run.status = "DELETED"
    db.add(IamAuditLog(
        actor_username=actor_username,
        action_type="BACKUP_DELETED",
        target_username=run.backup_code,
        affected_app_code="CIAM",
        execution_mode="ADMIN_CONFIG",
        ip_address=client_ip,
        status="SUCCESS",
        reason=f"ลบไฟล์ Backup: {run.filename}",
    ))
    db.commit()
    db.refresh(run)
    return run


def get_backup_overview(db: Session, limit: int = 50) -> Dict[str, Any]:
    cfg = get_backup_config(db)
    stored_runs = (
        db.query(BackupRun)
        .filter(BackupRun.status == "SUCCESS", BackupRun.storage_exists == True)
        .order_by(desc(BackupRun.created_at), desc(BackupRun.id))
        .all()
    )
    total_bytes = sum(int(r.size_bytes or 0) for r in stored_runs)
    all_runs = (
        db.query(BackupRun)
        .order_by(desc(BackupRun.created_at), desc(BackupRun.id))
        .limit(max(1, min(limit, 200)))
        .all()
    )
    return {
        "config": cfg,
        "total_stored_backups": len(stored_runs),
        "total_stored_bytes": total_bytes,
        "latest_backup": stored_runs[0] if stored_runs else None,
        "runs": all_runs,
    }


def get_latest_available_backup(db: Session) -> Optional[BackupRun]:
    return (
        db.query(BackupRun)
        .filter(BackupRun.status == "SUCCESS", BackupRun.storage_exists == True)
        .order_by(desc(BackupRun.created_at), desc(BackupRun.id))
        .first()
    )


async def notify_backup_result(db: Session, run: BackupRun, cfg: Dict[str, Any]) -> None:
    """Send Telegram / Web Push notification for backup outcome (best-effort)."""
    size_mb = round((run.size_bytes or 0) / (1024 * 1024), 2)
    short_sha = (run.sha256 or "")[:12] or "-"
    enc_label = "🔒 AES-256-GCM" if run.is_encrypted else "📦 Plain .tar.gz"
    now_bkk = datetime.now(timezone.utc).astimezone(BANGKOK_TZ).strftime("%d/%m/%Y %H:%M น.")

    if run.status == "SUCCESS" and cfg.get("notify_telegram", True):
        try:
            from app.services.telegram_service import get_health_monitor_config, send_telegram_message
            tg_cfg = get_health_monitor_config(db)
            bot_token = tg_cfg.get("bot_token") or ""
            chat_id = tg_cfg.get("chat_id") or ""
            if bot_token and chat_id:
                msg = (
                    f"💾 <b>[Central-IAM] สำรองข้อมูลฐานข้อมูลสำเร็จ</b>\n"
                    f"ไฟล์: <code>{run.filename}</code>\n"
                    f"ขนาด: <b>{size_mb} MB</b> | วิธี: <code>{run.backup_method}</code>\n"
                    f"การเข้ารหัส: {enc_label}\n"
                    f"SHA-256: <code>{short_sha}...</code>\n"
                    f"ผู้สั่งงาน: {run.triggered_by} | {now_bkk}"
                )
                for target in [x.strip() for x in str(chat_id).split(",") if x.strip()]:
                    await send_telegram_message(bot_token=bot_token, chat_id=target, text=msg, parse_mode="HTML")
        except Exception as tg_err:
            logger.debug("Backup Telegram success alert skipped: %s", tg_err)

    elif run.status != "SUCCESS":
        err_msg = (run.error_message or "Unknown error")[:240]
        if cfg.get("notify_telegram", True):
            try:
                from app.services.telegram_service import get_health_monitor_config, send_telegram_message
                tg_cfg = get_health_monitor_config(db)
                bot_token = tg_cfg.get("bot_token") or ""
                chat_id = tg_cfg.get("chat_id") or ""
                if bot_token and chat_id:
                    msg = (
                        f"🚨 <b>[Central-IAM] สำรองข้อมูลฐานข้อมูลล้มเหลว!</b>\n"
                        f"รหัส: <code>{run.backup_code}</code>\n"
                        f"สาเหตุ: {err_msg}\n"
                        f"เวลา: {now_bkk}"
                    )
                    for target in [x.strip() for x in str(chat_id).split(",") if x.strip()]:
                        await send_telegram_message(bot_token=bot_token, chat_id=target, text=msg, parse_mode="HTML")
            except Exception as tg_err:
                logger.debug("Backup Telegram failure alert skipped: %s", tg_err)

        if cfg.get("notify_web_push_on_failure", True):
            try:
                from app.services.web_push_service import dispatch_admin_web_push
                await dispatch_admin_web_push(
                    db,
                    category="backup_failed",
                    severity="critical",
                    title="🚨 Central IAM Backup ล้มเหลว",
                    body=f"{run.backup_code}: {err_msg}",
                    url="/settings",
                )
            except Exception as push_err:
                logger.debug("Backup Web Push alert skipped: %s", push_err)


# ---------------------------------------------------------------------------
# Off-Site On-Premise Pull Scripts & Offline Decryptor (Zero Embedded Secrets)
# ---------------------------------------------------------------------------

def render_windows_pull_script(ciam_base_url: str = "https://ciam.windowasia.com") -> str:
    clean_url = (ciam_base_url or "https://ciam.windowasia.com").rstrip("/")
    return f'''<#
.SYNOPSIS
    Window Asia Central IAM - Off-Site Backup Pull Agent for Windows (PowerShell 5.1+)
    Security: Never hardcodes secrets. Pass API key via -ApiKey parameter.

.EXAMPLE
    .\\Invoke-CiamBackupPull.ps1 -CiamUrl "{clean_url}" -ApiKey "<YOUR_BACKUP_API_KEY>" -DestDir "D:\\CIAM_Backups" -RetentionDays 30

.EXAMPLE
    # Windows Task Scheduler (Daily at 03:00 AM after 02:30 AM VPS backup):
    schtasks /create /tn "CIAM_Backup_Offsite_Pull" /tr "powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:\\CIAMBackup\\Invoke-CiamBackupPull.ps1 -CiamUrl {clean_url} -ApiKey <YOUR_BACKUP_API_KEY> -DestDir D:\\CIAM_Backups -RetentionDays 30" /sc daily /st 03:00 /ru SYSTEM
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $false)][string]$CiamUrl = "{clean_url}",
    [Parameter(Mandatory = $true)][string]$ApiKey,
    [Parameter(Mandatory = $false)][string]$DestDir = "D:\\CIAM_Backups",
    [Parameter(Mandatory = $false)][int]$RetentionDays = 30
)

$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

if (-not (Test-Path -LiteralPath $DestDir)) {{
    New-Item -ItemType Directory -Path $DestDir -Force | Out-Null
}}

$base = $CiamUrl.TrimEnd("/")
$headers = @{{ "X-Backup-API-Key" = $ApiKey }}

Write-Host "[1/3] Checking latest backup metadata from $base ..." -ForegroundColor Cyan
$meta = Invoke-RestMethod -Uri "$base/api/v1/backups/pull/latest" -Method Get -Headers $headers -TimeoutSec 30
$fileName = [string]$meta.filename
$expectedSha = ([string]$meta.sha256).ToLower()
$targetPath = Join-Path $DestDir $fileName
$shaSidecar = "$targetPath.sha256"

if ((Test-Path -LiteralPath $targetPath) -and $expectedSha) {{
    $existingHash = (Get-FileHash -LiteralPath $targetPath -Algorithm SHA256).Hash.ToLower()
    if ($existingHash -eq $expectedSha) {{
        Write-Host "[OK] Already have verified copy: $fileName (SHA-256 matches)." -ForegroundColor Green
        exit 0
    }}
}}

$tmpPath = "$targetPath.tmp"
Write-Host "[2/3] Downloading $fileName ($([Math]::Round(($meta.size_bytes / 1MB), 2)) MB) ..." -ForegroundColor Cyan
$response = Invoke-WebRequest -Uri "$base/api/v1/backups/pull/latest/download" -Method Get -Headers $headers -OutFile $tmpPath -PassThru -TimeoutSec 300

$actualHash = (Get-FileHash -LiteralPath $tmpPath -Algorithm SHA256).Hash.ToLower()
$headerHash = ([string]$response.Headers["X-Backup-SHA256"]).ToLower()

if ($expectedSha -and ($actualHash -ne $expectedSha)) {{
    Remove-Item -LiteralPath $tmpPath -Force -ErrorAction SilentlyContinue
    throw "SHA-256 mismatch against metadata! Expected=$expectedSha Actual=$actualHash"
}}
if ($headerHash -and ($actualHash -ne $headerHash)) {{
    Remove-Item -LiteralPath $tmpPath -Force -ErrorAction SilentlyContinue
    throw "SHA-256 mismatch against response header! Header=$headerHash Actual=$actualHash"
}}

Move-Item -LiteralPath $tmpPath -Destination $targetPath -Force
"$actualHash  $fileName" | Out-File -FilePath $shaSidecar -Encoding ascii -Force
Write-Host "[OK] Saved & verified: $targetPath" -ForegroundColor Green

if ($RetentionDays -gt 0) {{
    Write-Host "[3/3] Pruning local backups older than $RetentionDays days ..." -ForegroundColor Cyan
    $cutoff = (Get-Date).AddDays(-$RetentionDays)
    Get-ChildItem -LiteralPath $DestDir -File | Where-Object {{
        ($_.Name -like "ciam_backup_*.tar.gz*") -and ($_.LastWriteTime -lt $cutoff)
    }} | ForEach-Object {{
        Remove-Item -LiteralPath $_.FullName -Force
        Write-Host "  Removed old file: $($_.Name)" -ForegroundColor DarkGray
    }}
}}
Write-Host "[DONE] Off-site backup pull completed." -ForegroundColor Green
'''


def render_linux_pull_script(ciam_base_url: str = "https://ciam.windowasia.com") -> str:
    clean_url = (ciam_base_url or "https://ciam.windowasia.com").rstrip("/")
    return f'''#!/usr/bin/env bash
# Window Asia Central IAM - Off-Site Backup Pull Agent for Linux / Synology NAS
# Security: Never hardcode API keys in this file. Export CIAM_BACKUP_API_KEY in env or pass --api-key.
#
# Cron example (Daily at 03:00 AM):
#   0 3 * * * CIAM_BACKUP_API_KEY="<YOUR_BACKUP_API_KEY>" /opt/ciam/pull-ciam-backup.sh --dest /volume1/backups/ciam --retention-days 30 >> /var/log/ciam-backup-pull.log 2>&1

set -euo pipefail

CIAM_URL="{clean_url}"
API_KEY="${{CIAM_BACKUP_API_KEY:-}}"
DEST_DIR="/var/backups/ciam"
RETENTION_DAYS=30

while [[ $# -gt 0 ]]; do
  case "$1" in
    --url) CIAM_URL="$2"; shift 2 ;;
    --api-key) API_KEY="$2"; shift 2 ;;
    --dest) DEST_DIR="$2"; shift 2 ;;
    --retention-days) RETENTION_DAYS="$2"; shift 2 ;;
    *) echo "Unknown arg: $1" >&2; exit 1 ;;
  esac
done

if [[ -z "$API_KEY" ]]; then
  echo "ERROR: Set CIAM_BACKUP_API_KEY env var or pass --api-key <KEY>" >&2
  exit 1
fi

mkdir -p "$DEST_DIR"
BASE="${{CIAM_URL%/}}"

META_JSON="$(curl -fsSL -H "X-Backup-API-Key: $API_KEY" "$BASE/api/v1/backups/pull/latest")"
FILENAME="$(printf '%s' "$META_JSON" | python3 -c "import sys,json; print(json.load(sys.stdin)['filename'])")"
EXPECTED_SHA="$(printf '%s' "$META_JSON" | python3 -c "import sys,json; print((json.load(sys.stdin).get('sha256') or '').lower())")"

TARGET_FILE="$DEST_DIR/$FILENAME"
if [[ -f "$TARGET_FILE" && -n "$EXPECTED_SHA" ]]; then
  EXISTING_SHA="$(sha256sum "$TARGET_FILE" | awk '{{print tolower($1)}}')"
  if [[ "$EXISTING_SHA" == "$EXPECTED_SHA" ]]; then
    echo "[OK] Already verified: $FILENAME"
    exit 0
  fi
fi

TMP_FILE="$TARGET_FILE.tmp"
echo "[DOWNLOAD] Fetching $FILENAME ..."
curl -fsSL -H "X-Backup-API-Key: $API_KEY" "$BASE/api/v1/backups/pull/latest/download" -o "$TMP_FILE"

ACTUAL_SHA="$(sha256sum "$TMP_FILE" | awk '{{print tolower($1)}}')"
if [[ -n "$EXPECTED_SHA" && "$ACTUAL_SHA" != "$EXPECTED_SHA" ]]; then
  rm -f "$TMP_FILE"
  echo "ERROR: SHA-256 mismatch! expected=$EXPECTED_SHA actual=$ACTUAL_SHA" >&2
  exit 1
fi

mv -f "$TMP_FILE" "$TARGET_FILE"
printf '%s  %s\\n' "$ACTUAL_SHA" "$FILENAME" > "$TARGET_FILE.sha256"
echo "[OK] Saved & verified: $TARGET_FILE"

if [[ "$RETENTION_DAYS" -gt 0 ]]; then
  find "$DEST_DIR" -maxdepth 1 -type f -name "ciam_backup_*.tar.gz*" -mtime "+$RETENTION_DAYS" -delete
fi
echo "[DONE] Off-site pull completed."
'''


def render_decrypt_script() -> str:
    return '''#!/usr/bin/env python3
"""
Standalone Offline Decryptor for Window Asia Central IAM Encrypted Backups (CIAMBK01).
Requires: pip install cryptography

Usage:
    python decrypt_ciam_backup.py ciam_backup_YYYYMMDD_HHMMSS_xxxxxx.tar.gz.enc -o restored.tar.gz
"""
import argparse
import getpass
from pathlib import Path
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

MAGIC_HEADER = b"CIAMBK01"
PBKDF2_ITERATIONS = 600_000
SALT_SIZE = 16
NONCE_SIZE = 12


def decrypt_file(src: Path, dst: Path, passphrase: str) -> None:
    blob = src.read_bytes()
    min_len = len(MAGIC_HEADER) + SALT_SIZE + NONCE_SIZE + 16
    if len(blob) < min_len or not blob.startswith(MAGIC_HEADER):
        raise ValueError("Invalid CIAMBK01 encrypted backup file header.")
    pos = len(MAGIC_HEADER)
    salt = blob[pos : pos + SALT_SIZE]
    pos += SALT_SIZE
    nonce = blob[pos : pos + NONCE_SIZE]
    pos += NONCE_SIZE
    ciphertext = blob[pos:]

    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=PBKDF2_ITERATIONS,
    )
    key = kdf.derive(passphrase.encode("utf-8"))
    plaintext = AESGCM(key).decrypt(nonce, ciphertext, MAGIC_HEADER)
    dst.write_bytes(plaintext)


def main() -> None:
    parser = argparse.ArgumentParser(description="Decrypt Central IAM .tar.gz.enc backup offline.")
    parser.add_argument("input_file", help="Path to .tar.gz.enc file")
    parser.add_argument("-o", "--output", help="Output .tar.gz path")
    parser.add_argument("-p", "--passphrase", help="Backup passphrase (omit for interactive prompt)")
    args = parser.parse_args()

    src = Path(args.input_file)
    if not src.exists():
        raise SystemExit(f"Input file not found: {src}")
    out = Path(args.output) if args.output else src.with_suffix("")
    pw = args.passphrase if args.passphrase is not None else getpass.getpass("Enter Backup Passphrase: ")
    decrypt_file(src, out, pw)
    print(f"[OK] Decrypted successfully: {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
'''
