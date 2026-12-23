"""
Standard External SIEM & Log Forwarding Engine (v2.20.0).

Zero-new-dependency forwarding supporting:
- Protocols: SYSLOG_UDP, SYSLOG_TCP, SYSLOG_TLS, HTTP_WEBHOOK
- Formats:   CEF, RFC5424_JSON, JSON (ECS 8.11), SPLUNK_HEC

Delivery runs asynchronously via a bounded in-memory queue and single daemon
worker thread so normal CIAM login/API transactions are never blocked.
"""
from datetime import datetime, timezone
import json
import logging
import queue
import socket
import ssl
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

import httpx
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.core.audit_events import (
    SEVERITY_RANK,
    SEVERITY_TO_CEF,
    SEVERITY_TO_SYSLOG,
    get_event_definition,
    normalize_severity,
)
from app.core.url_security import _is_cloud_metadata_host, validate_outbound_service_url
from app.models.setting import SystemSetting

logger = logging.getLogger("ciam.siem")

SIEM_SETTING_KEY = "siem_forwarding_config"
SIEM_HOSTNAME = "ciam.windowasia.com"
SIEM_VERSION = "2.20.0"

ALLOWED_PROTOCOLS = {"SYSLOG_UDP", "SYSLOG_TCP", "SYSLOG_TLS", "HTTP_WEBHOOK"}
ALLOWED_FORMATS = {"CEF", "RFC5424_JSON", "JSON", "SPLUNK_HEC"}

DEFAULT_SIEM_CONFIG: Dict[str, Any] = {
    "enabled": False,
    "protocol": "SYSLOG_UDP",
    "payload_format": "CEF",
    "host": "",
    "port": 514,
    "webhook_url": "",
    "auth_header_name": "Authorization",
    "auth_token": "",
    "verify_tls": True,
    "min_severity": "INFO",
    "forward_spoke_logs": True,
    "include_event_ids": [],
    "timeout_seconds": 3.0,
    "facility": 10,  # RFC 5424 authpriv
}

# In-memory cached config + telemetry + async worker
_config_lock = threading.Lock()
_cached_config: Optional[Dict[str, Any]] = None
_cached_config_at: float = 0.0
_CONFIG_CACHE_TTL = 30.0

_telemetry_lock = threading.Lock()
_telemetry: Dict[str, Any] = {
    "total_forwarded": 0,
    "total_failed": 0,
    "last_forwarded_at": None,
    "last_error": None,
}

_siem_queue: "queue.Queue[Dict[str, Any]]" = queue.Queue(maxsize=2000)
_worker_lock = threading.Lock()
_worker_started = False


def _mask_secret(value: str) -> str:
    clean = (value or "").strip()
    if not clean:
        return ""
    if len(clean) <= 6:
        return "*" * len(clean)
    return f"{clean[:3]}{'*' * min(12, len(clean) - 5)}{clean[-2:]}"


def _escape_cef_header(val: Any) -> str:
    return str(val or "").replace("\\", "\\\\").replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def _escape_cef_ext(val: Any) -> str:
    return (
        str(val or "")
        .replace("\\", "\\\\")
        .replace("=", "\\=")
        .replace("\r", " ")
        .replace("\n", " ")
    )


def _escape_sd_param(val: Any) -> str:
    return (
        str(val or "")
        .replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("]", "\\]")
        .replace("\r", " ")
        .replace("\n", " ")
    )


def _to_iso_utc(dt_or_str: Any) -> Tuple[str, float]:
    if isinstance(dt_or_str, datetime):
        dt = dt_or_str if dt_or_str.tzinfo else dt_or_str.replace(tzinfo=timezone.utc)
        dt = dt.astimezone(timezone.utc)
    elif isinstance(dt_or_str, str) and dt_or_str.strip():
        try:
            raw = dt_or_str.strip().replace("Z", "+00:00")
            parsed = datetime.fromisoformat(raw)
            dt = parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
            dt = dt.astimezone(timezone.utc)
        except ValueError:
            dt = datetime.now(timezone.utc)
    else:
        dt = datetime.now(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z", dt.timestamp()


def normalize_event_snapshot(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize an IamAuditLog dict snapshot with canonical Event ID metadata."""
    action = str(raw.get("action_type") or "UNKNOWN")
    source_code = str(raw.get("source_app_code") or "CIAM").upper()
    ev_def = get_event_definition(raw.get("event_id"), action, source_code)
    severity = normalize_severity(raw.get("severity"), ev_def["default_severity"])
    iso_ts, epoch_s = _to_iso_utc(raw.get("created_at"))
    return {
        "id": raw.get("id"),
        "event_id": int(ev_def["event_id"]),
        "event_category": str(raw.get("event_category") or ev_def["category"]).upper(),
        "event_label_en": ev_def["label_en"],
        "event_label_th": ev_def["label_th"],
        "windows_ref": ev_def.get("windows_ref"),
        "severity": severity,
        "source_app_code": source_code,
        "source_app_name": str(raw.get("source_app_name") or ("Central IAM" if source_code == "CIAM" else source_code)),
        "actor_username": str(raw.get("actor_username") or "SYSTEM"),
        "action_type": action,
        "target_username": str(raw.get("target_username") or "-"),
        "affected_app_code": str(raw.get("affected_app_code") or "ALL"),
        "previous_status": raw.get("previous_status"),
        "new_status": raw.get("new_status"),
        "execution_mode": str(raw.get("execution_mode") or "SYNC_REST"),
        "reason": str(raw.get("reason") or ""),
        "ip_address": str(raw.get("ip_address") or ""),
        "status": str(raw.get("status") or "SUCCESS").upper(),
        "details": raw.get("details"),
        "external_event_id": raw.get("external_event_id"),
        "user_agent": raw.get("user_agent"),
        "timestamp_iso": iso_ts,
        "timestamp_epoch": epoch_s,
    }


def format_event_cef(event: Dict[str, Any]) -> str:
    """Format an audit event as ArcSight / Standard CEF v0 string."""
    ev = normalize_event_snapshot(event)
    cef_sev = SEVERITY_TO_CEF.get(ev["severity"], 1)
    rt_ms = int(ev["timestamp_epoch"] * 1000)

    ext_pairs = [
        f"rt={rt_ms}",
        f"src={_escape_cef_ext(ev['ip_address'] or '0.0.0.0')}",
        f"suser={_escape_cef_ext(ev['actor_username'])}",
        f"duser={_escape_cef_ext(ev['target_username'])}",
        f"cs1={_escape_cef_ext(ev['source_app_code'])}",
        "cs1Label=SourceApp",
        f"cs2={_escape_cef_ext(ev['action_type'])}",
        "cs2Label=ActionType",
        f"cs3={_escape_cef_ext(ev['event_category'])}",
        "cs3Label=Category",
        f"cs4={_escape_cef_ext(ev['affected_app_code'])}",
        "cs4Label=AffectedApp",
        f"outcome={_escape_cef_ext(ev['status'])}",
    ]
    if ev.get("windows_ref"):
        ext_pairs.append(f"cs5={_escape_cef_ext(ev['windows_ref'])}")
        ext_pairs.append("cs5Label=StandardRef")
    if ev.get("reason"):
        ext_pairs.append(f"msg={_escape_cef_ext(ev['reason'][:500])}")
    if ev.get("external_event_id"):
        ext_pairs.append(f"externalId={_escape_cef_ext(ev['external_event_id'])}")

    return (
        f"CEF:0|WindowAsia|CentralIAM|{SIEM_VERSION}|"
        f"{_escape_cef_header(ev['event_id'])}|"
        f"{_escape_cef_header(ev['event_label_en'])}|"
        f"{cef_sev}|"
        + " ".join(ext_pairs)
    )


def format_event_ecs_json(event: Dict[str, Any]) -> Dict[str, Any]:
    """Format an audit event using Elastic Common Schema (ECS 8.11) compatible JSON."""
    ev = normalize_event_snapshot(event)
    outcome = "success" if ev["status"] in ("SUCCESS", "COMPLETED") else "failure" if ev["status"] in ("FAILED", "ERROR", "PARTIAL_FAILED") else "unknown"
    return {
        "@timestamp": ev["timestamp_iso"],
        "ecs": {"version": "8.11"},
        "event": {
            "id": str(ev["id"]) if ev.get("id") is not None else ev.get("external_event_id"),
            "code": str(ev["event_id"]),
            "action": ev["action_type"],
            "category": [ev["event_category"].lower()],
            "severity": SEVERITY_TO_CEF.get(ev["severity"], 1),
            "outcome": outcome,
            "kind": "event",
        },
        "log": {"level": ev["severity"].lower()},
        "service": {
            "name": ev["source_app_code"],
            "type": "ciam" if ev["source_app_code"] == "CIAM" else "spoke",
            "version": SIEM_VERSION,
        },
        "source": {"ip": ev["ip_address"] or None},
        "user": {"name": ev["actor_username"]},
        "related": {"user": [u for u in (ev["actor_username"], ev["target_username"]) if u and u != "-"]},
        "message": ev["reason"] or ev["event_label_en"],
        "ciam": {
            "event_id": ev["event_id"],
            "event_label_th": ev["event_label_th"],
            "event_label_en": ev["event_label_en"],
            "windows_ref": ev.get("windows_ref"),
            "source_app_name": ev["source_app_name"],
            "target_username": ev["target_username"],
            "affected_app_code": ev["affected_app_code"],
            "previous_status": ev.get("previous_status"),
            "new_status": ev.get("new_status"),
            "execution_mode": ev["execution_mode"],
            "status": ev["status"],
            "external_event_id": ev.get("external_event_id"),
            "user_agent": ev.get("user_agent"),
            "details": ev.get("details"),
        },
    }


def format_event_rfc5424(
    event: Dict[str, Any],
    payload_format: str = "CEF",
    facility: int = 10,
) -> str:
    """Format an audit event as an RFC 5424 Syslog frame wrapping CEF or ECS JSON."""
    ev = normalize_event_snapshot(event)
    syslog_sev = SEVERITY_TO_SYSLOG.get(ev["severity"], 6)
    safe_facility = max(0, min(23, int(facility if facility is not None else 10)))
    pri = (safe_facility * 8) + syslog_sev
    app_name = (ev["source_app_code"] or "CIAM").replace(" ", "_")[:48]
    msg_id = str(ev["event_id"])[:32]
    sd = (
        f'[ciam@59999 source="{_escape_sd_param(ev["source_app_code"])}" '
        f'category="{_escape_sd_param(ev["event_category"])}" '
        f'severity="{_escape_sd_param(ev["severity"])}" '
        f'status="{_escape_sd_param(ev["status"])}"]'
    )
    if payload_format == "RFC5424_JSON" or payload_format == "JSON":
        body = json.dumps(format_event_ecs_json(ev), ensure_ascii=False)
    else:
        body = format_event_cef(ev)
    return f"<{pri}>1 {ev['timestamp_iso']} {SIEM_HOSTNAME} {app_name} - {msg_id} {sd} {body}"


def format_event_splunk_hec(event: Dict[str, Any]) -> Dict[str, Any]:
    """Format an audit event as a Splunk HTTP Event Collector (HEC) envelope."""
    ev = normalize_event_snapshot(event)
    return {
        "time": round(ev["timestamp_epoch"], 3),
        "host": SIEM_HOSTNAME,
        "source": ev["source_app_code"],
        "sourcetype": "windowasia:ciam:audit",
        "event": format_event_ecs_json(ev),
    }


def format_payload(event: Dict[str, Any], protocol: str, payload_format: str, facility: int = 10) -> str:
    """Render the exact wire payload string for the chosen protocol and format."""
    proto = (protocol or "SYSLOG_UDP").upper()
    fmt = (payload_format or "CEF").upper()

    if proto.startswith("SYSLOG_"):
        return format_event_rfc5424(event, payload_format=fmt, facility=facility)
    if fmt == "SPLUNK_HEC":
        return json.dumps(format_event_splunk_hec(event), ensure_ascii=False)
    if fmt == "CEF":
        return format_event_cef(event)
    return json.dumps(format_event_ecs_json(event), ensure_ascii=False)


def _merge_config(raw: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    cfg = dict(DEFAULT_SIEM_CONFIG)
    if isinstance(raw, dict):
        for k in DEFAULT_SIEM_CONFIG:
            if k in raw and raw[k] is not None:
                cfg[k] = raw[k]
    cfg["protocol"] = str(cfg["protocol"]).upper()
    if cfg["protocol"] not in ALLOWED_PROTOCOLS:
        cfg["protocol"] = "SYSLOG_UDP"
    cfg["payload_format"] = str(cfg["payload_format"]).upper()
    if cfg["payload_format"] not in ALLOWED_FORMATS:
        cfg["payload_format"] = "CEF"
    cfg["min_severity"] = normalize_severity(cfg.get("min_severity"), "INFO")
    try:
        cfg["port"] = max(1, min(65535, int(cfg.get("port") or 514)))
    except (TypeError, ValueError):
        cfg["port"] = 514
    try:
        cfg["timeout_seconds"] = max(1.0, min(15.0, float(cfg.get("timeout_seconds") or 3.0)))
    except (TypeError, ValueError):
        cfg["timeout_seconds"] = 3.0
    try:
        cfg["facility"] = max(0, min(23, int(cfg.get("facility") if cfg.get("facility") is not None else 10)))
    except (TypeError, ValueError):
        cfg["facility"] = 10
    if not isinstance(cfg.get("include_event_ids"), list):
        cfg["include_event_ids"] = []
    else:
        clean_ids: List[int] = []
        for item in cfg["include_event_ids"]:
            try:
                val = int(item)
                if val > 0 and val not in clean_ids:
                    clean_ids.append(val)
            except (TypeError, ValueError):
                continue
        cfg["include_event_ids"] = clean_ids
    return cfg


def load_siem_config(db: Session, *, use_cache: bool = False) -> Dict[str, Any]:
    """Load raw SIEM forwarding config (including auth_token for internal delivery)."""
    global _cached_config, _cached_config_at
    now = time.monotonic()
    if use_cache:
        with _config_lock:
            if _cached_config is not None and (now - _cached_config_at) < _CONFIG_CACHE_TTL:
                return dict(_cached_config)

    row = db.query(SystemSetting).filter(SystemSetting.setting_key == SIEM_SETTING_KEY).first()
    merged = _merge_config(row.setting_value if row else None)
    with _config_lock:
        _cached_config = dict(merged)
        _cached_config_at = now
    return merged


def invalidate_siem_config_cache() -> None:
    global _cached_config, _cached_config_at
    with _config_lock:
        _cached_config = None
        _cached_config_at = 0.0


def get_siem_telemetry() -> Dict[str, Any]:
    with _telemetry_lock:
        return dict(_telemetry)


def get_siem_config_for_ui(db: Session) -> Dict[str, Any]:
    """Return SIEM forwarding config safe for Admin UI (never exposes raw auth_token)."""
    cfg = load_siem_config(db, use_cache=False)
    token = str(cfg.get("auth_token") or "")
    out = dict(cfg)
    out.pop("auth_token", None)
    out["has_auth_token"] = bool(token)
    out["auth_token_masked"] = _mask_secret(token)
    out["telemetry"] = get_siem_telemetry()
    return out


def validate_siem_config_values(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Validate SIEM destination fields and enforce SSRF protections."""
    proto = str(cfg.get("protocol") or "SYSLOG_UDP").upper()
    if proto not in ALLOWED_PROTOCOLS:
        raise ValueError(f"Unsupported protocol '{proto}'. Allowed: {', '.join(sorted(ALLOWED_PROTOCOLS))}")

    fmt = str(cfg.get("payload_format") or "CEF").upper()
    if fmt not in ALLOWED_FORMATS:
        raise ValueError(f"Unsupported payload format '{fmt}'. Allowed: {', '.join(sorted(ALLOWED_FORMATS))}")

    host = str(cfg.get("host") or "").strip()
    webhook_url = str(cfg.get("webhook_url") or "").strip()

    if proto.startswith("SYSLOG_"):
        if cfg.get("enabled") or host:
            if not host:
                raise ValueError("ต้องระบุ Syslog Hostname / IP Address")
            if _is_cloud_metadata_host(host):
                raise ValueError("Syslog host cannot target cloud metadata or link-local endpoints")
            port = int(cfg.get("port") or 514)
            if port < 1 or port > 65535:
                raise ValueError("Syslog port must be between 1 and 65535")
    elif proto == "HTTP_WEBHOOK":
        if cfg.get("enabled") or webhook_url:
            if not webhook_url:
                raise ValueError("ต้องระบุ Webhook / HEC URL")
            validate_outbound_service_url(webhook_url, allow_mock=False)

    return _merge_config(cfg)


def save_siem_config(db: Session, updates: Dict[str, Any]) -> Dict[str, Any]:
    """Persist validated SIEM forwarding config into SystemSetting and invalidate cache."""
    current = load_siem_config(db, use_cache=False)
    merged_input = dict(current)

    for k, v in updates.items():
        if k == "auth_token":
            # Preserve existing token if omitted or explicitly blank sentinel not set
            if v is None:
                continue
            clean_tok = str(v).strip()
            if clean_tok == "__CLEAR__":
                merged_input["auth_token"] = ""
            elif clean_tok:
                merged_input["auth_token"] = clean_tok
        elif v is not None:
            merged_input[k] = v

    validated = validate_siem_config_values(merged_input)

    row = db.query(SystemSetting).filter(SystemSetting.setting_key == SIEM_SETTING_KEY).first()
    if not row:
        row = SystemSetting(
            setting_key=SIEM_SETTING_KEY,
            setting_value=validated,
            description="External SIEM / Syslog forwarding configuration (v2.20.0)",
        )
        db.add(row)
    else:
        row.setting_value = validated
        flag_modified(row, "setting_value")

    db.commit()
    invalidate_siem_config_cache()
    return get_siem_config_for_ui(db)


def should_forward_event(event: Dict[str, Any], cfg: Dict[str, Any]) -> bool:
    if not cfg.get("enabled"):
        return False
    if str(event.get("action_type") or "").upper() == "SIEM_FORWARD_FAILED":
        return False

    source = str(event.get("source_app_code") or "CIAM").upper()
    if source != "CIAM" and not cfg.get("forward_spoke_logs", True):
        return False

    min_sev = normalize_severity(cfg.get("min_severity"), "INFO")
    ev_sev = normalize_severity(event.get("severity"), "INFO")
    if SEVERITY_RANK.get(ev_sev, 0) < SEVERITY_RANK.get(min_sev, 0):
        return False

    include_ids = cfg.get("include_event_ids") or []
    if include_ids:
        try:
            ev_id = int(event.get("event_id") or 0)
        except (TypeError, ValueError):
            ev_id = 0
        if ev_id not in include_ids:
            return False

    return True


def deliver_event_sync(event: Dict[str, Any], cfg: Dict[str, Any]) -> Tuple[bool, str, int, str]:
    """Synchronously deliver a single formatted audit event to the configured SIEM target."""
    merged = _merge_config(cfg)
    protocol = merged["protocol"]
    payload_format = merged["payload_format"]
    timeout = merged["timeout_seconds"]
    payload = format_payload(event, protocol=protocol, payload_format=payload_format, facility=merged["facility"])
    payload_bytes = payload.encode("utf-8")
    t0 = time.monotonic()

    try:
        if protocol == "SYSLOG_UDP":
            host = str(merged.get("host") or "").strip()
            if not host or _is_cloud_metadata_host(host):
                return False, "Invalid or blocked Syslog host", 0, payload
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.settimeout(timeout)
                sock.sendto(payload_bytes, (host, merged["port"]))
            latency_ms = int((time.monotonic() - t0) * 1000)
            return True, f"Sent UDP datagram ({len(payload_bytes)} bytes) to {host}:{merged['port']}", latency_ms, payload

        if protocol == "SYSLOG_TCP":
            host = str(merged.get("host") or "").strip()
            if not host or _is_cloud_metadata_host(host):
                return False, "Invalid or blocked Syslog host", 0, payload
            with socket.create_connection((host, merged["port"]), timeout=timeout) as sock:
                sock.settimeout(timeout)
                sock.sendall(payload_bytes + b"\n")
            latency_ms = int((time.monotonic() - t0) * 1000)
            return True, f"Sent TCP frame ({len(payload_bytes)} bytes) to {host}:{merged['port']}", latency_ms, payload

        if protocol == "SYSLOG_TLS":
            host = str(merged.get("host") or "").strip()
            if not host or _is_cloud_metadata_host(host):
                return False, "Invalid or blocked Syslog host", 0, payload
            ctx = ssl.create_default_context()
            if not merged.get("verify_tls", True):
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
            with socket.create_connection((host, merged["port"]), timeout=timeout) as raw_sock:
                with ctx.wrap_socket(raw_sock, server_hostname=host) as tls_sock:
                    tls_sock.settimeout(timeout)
                    tls_sock.sendall(payload_bytes + b"\n")
            latency_ms = int((time.monotonic() - t0) * 1000)
            return True, f"Sent TLS Syslog frame ({len(payload_bytes)} bytes) to {host}:{merged['port']}", latency_ms, payload

        if protocol == "HTTP_WEBHOOK":
            url = validate_outbound_service_url(str(merged.get("webhook_url") or ""), allow_mock=False)
            headers: Dict[str, str] = {
                "Content-Type": "application/json" if payload_format in ("JSON", "RFC5424_JSON", "SPLUNK_HEC") else "text/plain; charset=utf-8",
                "User-Agent": f"WindowAsia-CIAM-SIEM/{SIEM_VERSION}",
            }
            auth_token = str(merged.get("auth_token") or "").strip()
            auth_header = str(merged.get("auth_header_name") or "Authorization").strip()
            if auth_token and auth_header:
                headers[auth_header] = auth_token
            with httpx.Client(
                timeout=timeout,
                follow_redirects=False,
                verify=bool(merged.get("verify_tls", True)),
            ) as client:
                resp = client.post(url, content=payload_bytes, headers=headers)
            latency_ms = int((time.monotonic() - t0) * 1000)
            if 200 <= resp.status_code < 300:
                return True, f"HTTP {resp.status_code} accepted by {url}", latency_ms, payload
            return False, f"HTTP {resp.status_code}: {resp.text[:200]}", latency_ms, payload

        return False, f"Unsupported protocol: {protocol}", 0, payload
    except Exception as exc:
        latency_ms = int((time.monotonic() - t0) * 1000)
        return False, str(exc)[:300], latency_ms, payload


def _record_delivery_result(success: bool, message: str) -> None:
    now_iso = datetime.now(timezone.utc).isoformat()
    with _telemetry_lock:
        if success:
            _telemetry["total_forwarded"] += 1
            _telemetry["last_forwarded_at"] = now_iso
            _telemetry["last_error"] = None
        else:
            _telemetry["total_failed"] += 1
            _telemetry["last_error"] = message


def _siem_worker_loop() -> None:
    while True:
        item = _siem_queue.get()
        try:
            event = item["event"]
            cfg = item["config"]
            ok, msg, _, _ = deliver_event_sync(event, cfg)
            _record_delivery_result(ok, msg)
            if not ok:
                logger.warning("SIEM forward failed (%s): %s", cfg.get("protocol"), msg)
        except Exception as exc:
            _record_delivery_result(False, str(exc)[:300])
            logger.warning("SIEM worker exception: %s", exc)
        finally:
            _siem_queue.task_done()


def _ensure_worker_started() -> None:
    global _worker_started
    if _worker_started:
        return
    with _worker_lock:
        if not _worker_started:
            t = threading.Thread(target=_siem_worker_loop, name="ciam-siem-forwarder", daemon=True)
            t.start()
            _worker_started = True


def _get_cached_config_fast() -> Optional[Dict[str, Any]]:
    now = time.monotonic()
    with _config_lock:
        if _cached_config is not None and (now - _cached_config_at) < _CONFIG_CACHE_TTL:
            return dict(_cached_config)
    return None


def enqueue_siem_events(events: List[Dict[str, Any]]) -> int:
    """
    Non-blocking enqueue of committed IamAuditLog snapshots for SIEM forwarding.
    Returns number of events enqueued (0 immediately when disabled).
    """
    if not events:
        return 0
    cfg = _get_cached_config_fast()
    if cfg is None:
        # Lazy-load once on cache miss without interfering with callers
        from app.core.database import SessionLocal
        db = SessionLocal()
        try:
            cfg = load_siem_config(db, use_cache=True)
        except Exception:
            return 0
        finally:
            db.close()

    if not cfg.get("enabled"):
        return 0

    _ensure_worker_started()
    enqueued = 0
    for ev in events:
        if not should_forward_event(ev, cfg):
            continue
        try:
            _siem_queue.put_nowait({"event": ev, "config": cfg})
            enqueued += 1
        except queue.Full:
            _record_delivery_result(False, "SIEM forwarding queue full (dropped event)")
            logger.warning("SIEM queue full; dropping event_id=%s", ev.get("event_id"))
            break
    return enqueued
