"""
URL & SSRF Validation Helpers (OWASP API7:2023 & API10:2023).
Guards outbound requests against cloud metadata endpoints, arbitrary push URLs,
and malformed/userinfo URLs while preserving legitimate corporate LAN/VPN spokes.
"""
import ipaddress
from urllib.parse import urlparse

ALLOWED_WEB_PUSH_HOST_SUFFIXES = (
    "fcm.googleapis.com",
    "android.googleapis.com",
    "web.push.apple.com",
    ".push.apple.com",
    "updates.push.services.mozilla.com",
    ".push.services.mozilla.com",
    "push.services.mozilla.com",
    ".notify.windows.com",
)

CLOUD_METADATA_HOSTS = {
    "169.254.169.254",
    "metadata.google.internal",
    "metadata.goog",
    "fd00:ec2::254",
}


def _is_ip_literal(host: str) -> bool:
    clean = host.strip("[]")
    try:
        ipaddress.ip_address(clean)
        return True
    except ValueError:
        return False


def _is_cloud_metadata_host(host: str) -> bool:
    low = host.strip().lower().strip("[]")
    if low in CLOUD_METADATA_HOSTS:
        return True
    try:
        ip_obj = ipaddress.ip_address(low)
        # Link-local range (169.254.0.0/16 and fe80::/10) covers AWS/GCP/Azure metadata
        return ip_obj.is_link_local
    except ValueError:
        return False


def validate_web_push_endpoint(endpoint: str) -> str:
    """
    Strictly validate browser Web Push endpoints against an explicit vendor allowlist
    to prevent SSRF (OWASP API7:2023).
    """
    raw = (endpoint or "").strip()
    parsed = urlparse(raw)
    if parsed.scheme.lower() != "https":
        raise ValueError("Push endpoint must start with https://")
    if parsed.username or parsed.password or "@" in (parsed.netloc or ""):
        raise ValueError("Push endpoint must not contain embedded credentials")
    if parsed.port not in (None, 443):
        raise ValueError("Push endpoint must use standard HTTPS port 443")

    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host:
        raise ValueError("Push endpoint hostname is missing")
    if _is_ip_literal(host) or _is_cloud_metadata_host(host):
        raise ValueError("Push endpoint must use an approved push service domain, not an IP address")
    if host == "localhost" or host.endswith(".local") or host.endswith(".internal"):
        raise ValueError("Push endpoint cannot target internal or local hostnames")

    allowed = any(
        (host == suffix[1:] or host.endswith(suffix))
        if suffix.startswith(".")
        else host == suffix
        for suffix in ALLOWED_WEB_PUSH_HOST_SUFFIXES
    )
    if not allowed:
        raise ValueError(
            "Push endpoint domain is not in the approved browser push provider allowlist"
        )
    return raw


def validate_outbound_service_url(url: str, *, allow_mock: bool = False) -> str:
    """
    Validate administrator-configured outbound URLs (Spoke base_url, AD Gateway, AI base_url).
    Blocks cloud metadata services and malformed userinfo while allowing on-prem LAN/VPN spokes.
    """
    raw = (url or "").strip()
    if not raw:
        raise ValueError("URL cannot be empty")

    parsed = urlparse(raw)
    scheme = (parsed.scheme or "").lower()
    if allow_mock and scheme in {"mock", "rdp"}:
        return raw
    if scheme not in {"http", "https"}:
        raise ValueError("URL must use http:// or https://")
    if parsed.username or parsed.password or "@" in (parsed.netloc or ""):
        raise ValueError("URL must not contain embedded credentials")

    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host:
        raise ValueError("URL hostname is missing")
    if _is_cloud_metadata_host(host):
        raise ValueError("URL cannot target cloud metadata or link-local endpoints")
    return raw
