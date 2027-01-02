"""
Single Source of Truth for SSO Portal per-spoke branding (Color Theme, Standard Icon & Custom Logo).
Enforces strict allowlists for preset keys and XSS/SSRF-safe validation for custom logo URLs/data URIs.
"""
import re
from typing import Optional
from app.core.url_security import validate_outbound_service_url

VALID_PORTAL_COLORS: tuple[str, ...] = (
    "amber",
    "emerald",
    "blue",
    "indigo",
    "cyan",
    "violet",
    "rose",
    "lime",
    "gold",
    "teal",
    "purple",
    "crimson",
    "sky",
    "orange",
    "fuchsia",
    "cobalt",
    "mint",
    "slate",
)

VALID_PORTAL_ICONS: tuple[str, ...] = (
    "boxes",
    "clipboard-check",
    "file-spreadsheet",
    "building-2",
    "activity",
    "monitor",
    "workflow",
    "target",
    "scan-barcode",
    "wallet",
    "shopping-cart",
    "armchair",
    "truck",
    "rocket",
    "package-check",
    "compass",
    "layers",
    "briefcase",
    "factory",
    "bar-chart-3",
    "calculator",
    "users",
    "wrench",
    "calendar-check",
    "globe",
    "database",
    "shield-check",
    "sparkles",
    "folder-kanban",
    "credit-card",
)

DEFAULT_SPOKE_PORTAL_BRANDING: dict[str, tuple[str, str]] = {
    "irm": ("amber", "boxes"),
    "qms": ("emerald", "clipboard-check"),
    "qol": ("blue", "file-spreadsheet"),
    "sap_b1": ("indigo", "building-2"),
    "mtpulse": ("cyan", "activity"),
    "wa_rdt2": ("cobalt", "monitor"),
    "worksync": ("violet", "workflow"),
    "apex": ("rose", "target"),
    "proregis": ("lime", "scan-barcode"),
    "pettycash": ("gold", "wallet"),
    "epcs": ("teal", "shopping-cart"),
    "quad": ("purple", "armchair"),
    "fleetsys": ("orange", "truck"),
}

MAX_PORTAL_LOGO_DATA_URL_LENGTH = 200_000
MAX_PORTAL_LOGO_HTTP_URL_LENGTH = 1000

# Strictly allow raster image base64 data URIs only. SVG data URIs are intentionally rejected to prevent XSS.
_RASTER_DATA_URI_RE = re.compile(
    r"^data:image/(png|jpeg|jpg|webp|gif|x-icon|vnd\.microsoft\.icon);base64,([A-Za-z0-9+/=\s]+)$",
    re.IGNORECASE,
)


def validate_portal_color(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    clean = str(value).strip().lower()
    if not clean:
        return None
    if clean not in VALID_PORTAL_COLORS:
        raise ValueError(
            f"สี Portal '{clean}' ไม่อยู่ในรายการที่รองรับ ({', '.join(VALID_PORTAL_COLORS)})"
        )
    return clean


def validate_portal_icon(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    clean = str(value).strip().lower()
    if not clean:
        return None
    if clean not in VALID_PORTAL_ICONS:
        raise ValueError(
            f"ไอคอน Portal '{clean}' ไม่อยู่ในรายการที่รองรับ"
        )
    return clean


def validate_portal_logo_url(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    raw = str(value).strip()
    if not raw:
        return None

    if raw.lower().startswith("data:"):
        if len(raw) > MAX_PORTAL_LOGO_DATA_URL_LENGTH:
            raise ValueError(
                "ไฟล์โลโก้มีขนาดใหญ่เกินกำหนด กรุณาอัปโหลดรูปภาพขนาดเล็กลง (ระบบย่อเป็น 128x128 PNG อัตโนมัติ)"
            )
        match = _RASTER_DATA_URI_RE.match(raw)
        if not match:
            raise ValueError(
                "รูปแบบโลโก้ Data URI ไม่ได้รับอนุญาต รองรับเฉพาะ PNG, JPEG, WebP, GIF หรือ ICO เท่านั้น (ไม่อนุญาต SVG ดิบ)"
            )
        mime_sub = match.group(1).lower()
        b64_data = re.sub(r"\s+", "", match.group(2))
        if not b64_data:
            raise ValueError("ข้อมูลโลโก้ Base64 ว่างเปล่า")
        return f"data:image/{mime_sub};base64,{b64_data}"

    if len(raw) > MAX_PORTAL_LOGO_HTTP_URL_LENGTH:
        raise ValueError("URL ของโลโก้ยาวเกินกำหนด (สูงสุด 1,000 ตัวอักษร)")

    try:
        return validate_outbound_service_url(raw, allow_mock=False)
    except ValueError as err:
        raise ValueError(f"URL ของโลโก้ไม่ถูกต้อง: {err}") from err
