import csv
import html
import io
import json
import logging
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.connectors.factory import get_connector_for_app
from app.models.application import ConnectedApplication
from app.models.audit import IamAuditLog
from app.models.hr_offboarding import HrResignationBatch, HrResignationRecord
from app.models.identity import MasterIdentity
from app.models.mapping import AppAccountMapping
from app.models.setting import SystemSetting
from app.models.user import AdminUser

logger = logging.getLogger("ciam.hr_offboarding")

BANGKOK_TZ = timezone(timedelta(hours=7))
HR_OFFBOARDING_SETTING_KEY = "hr_offboarding_config"

DEFAULT_HR_CONFIG: Dict[str, Any] = {
    "auto_block_on_100_match": True,
    "scheduled_cutoff_time": "18:00",
    "circuit_breaker_min_count": 10,
    "circuit_breaker_max_ratio": 0.10,
    "notify_telegram": True,
    "notify_web_push": True,
    "saved_column_preset": {},
    "hrm_provider": "HUMANSOFT",
}

PROTECTED_ACCOUNT_EXCEPTIONS = {"LOCAL_ACCOUNT", "SERVICE_ACCOUNT", "SHARED_MAILBOX", "SYSTEM_ACCOUNT"}

THAI_PREFIXES = (
    "ว่าที่ร้อยตรีหญิง",
    "ว่าที่ร้อยตรี",
    "ว่าที่ ร.ต.หญิง",
    "ว่าที่ ร.ต.",
    "นางสาว",
    "น.ส.",
    "นาย",
    "นาง",
    "ดร.",
    "คุณ",
    "mr.",
    "mrs.",
    "ms.",
    "miss",
    "dr.",
)

THAI_MONTHS: Dict[str, int] = {
    "ม.ค.": 1, "มกราคม": 1, "มค": 1,
    "ก.พ.": 2, "กุมภาพันธ์": 2, "กพ": 2,
    "มี.ค.": 3, "มีนาคม": 3, "มีค": 3,
    "เม.ย.": 4, "เมษายน": 4, "เมย": 4,
    "พ.ค.": 5, "พฤษภาคม": 5, "พค": 5,
    "มิ.ย.": 6, "มิถุนายน": 6, "มิย": 6,
    "ก.ค.": 7, "กรกฎาคม": 7, "กค": 7,
    "ส.ค.": 8, "สิงหาคม": 8, "สค": 8,
    "ก.ย.": 9, "กันยายน": 9, "กย": 9,
    "ต.ค.": 10, "ตุลาคม": 10, "ตค": 10,
    "พ.ย.": 11, "พฤศจิกายน": 11, "พย": 11,
    "ธ.ค.": 12, "ธันวาคม": 12, "ธค": 12,
}

# Order-independent header matching aliases
HEADER_ALIASES: Dict[str, List[str]] = {
    "employee_id": [
        "รหัสพนักงาน", "รหัสประจำตัว", "รหัสพนง", "รหัส",
        "employee_id", "employee id", "employee code", "emp_id", "emp id", "emp_code", "emp code", "empcode", "empno",
    ],
    "full_name": [
        "ชื่อ-นามสกุล", "ชื่อ - นามสกุล", "ชื่อ-สกุล", "ชื่อ สกุล", "ชื่อนามสกุล",
        "ชื่อพนักงาน", "พนักงาน", "full_name_th", "fullname_th", "full_name", "fullname", "thai name", "ชื่อไทย",
    ],
    "first_name": [
        "ชื่อจริง", "ชื่อ", "first_name", "firstname", "first name", "fname",
    ],
    "last_name": [
        "นามสกุล", "สกุล", "last_name", "lastname", "last name", "surname", "lname",
    ],
    "department": [
        "ฝ่าย", "แผนก", "สังกัด", "หน่วยงาน", "ส่วนงาน", "department", "dept", "division", "section",
    ],
    "resignation_date": [
        "วันที่ลาออก", "วันลาออก", "วันที่มีผล", "วันที่พ้นสภาพ", "วันทำงานสุดท้าย", "วันที่สิ้นสุด",
        "resignation_date", "resign_date", "resign date", "termination_date", "effective_date", "last_working_day", "end_date",
    ],
    "username": [
        "username", "ad username", "ad_username", "account", "user", "ชื่อผู้ใช้",
    ],
    "email": [
        "email", "e-mail", "mail", "อีเมล",
    ],
    "full_name_en": [
        "full_name_en", "english name", "name en", "ชื่ออังกฤษ", "ชื่อ-สกุล อังกฤษ",
    ],
}

THAI_CONSONANT_LATIN: Dict[str, str] = {
    "ก": "k", "ข": "kh", "ฃ": "kh", "ค": "kh", "ฅ": "kh", "ฆ": "kh",
    "ง": "ng", "จ": "ch", "ฉ": "ch", "ช": "ch", "ซ": "s", "ฌ": "ch",
    "ญ": "y", "ฎ": "d", "ฏ": "t", "ฐ": "th", "ฑ": "th", "ฒ": "th",
    "ณ": "n", "ด": "d", "ต": "t", "ถ": "th", "ท": "th", "ธ": "th",
    "น": "n", "บ": "b", "ป": "p", "ผ": "ph", "ฝ": "f", "พ": "ph",
    "ฟ": "f", "ภ": "ph", "ม": "m", "ย": "y", "ร": "r", "ล": "l",
    "ว": "w", "ศ": "s", "ษ": "s", "ส": "s", "ห": "h", "ฬ": "l",
    "อ": "", "ฮ": "h",
}

THAI_VOWEL_LATIN: Dict[str, str] = {
    "ะ": "a", "า": "a", "ั": "a", "ำ": "am", "ิ": "i", "ี": "i",
    "ึ": "u", "ื": "u", "ุ": "u", "ู": "u", "เ": "e", "แ": "ae",
    "โ": "o", "ใ": "ai", "ไ": "ai", "็": "", "่": "", "้": "",
    "๊": "", "๋": "", "์": "", "ๆ": "",
}


def get_bangkok_now() -> datetime:
    return datetime.now(timezone.utc).astimezone(BANGKOK_TZ)


def get_hr_offboarding_config(db: Session) -> Dict[str, Any]:
    setting = db.query(SystemSetting).filter_by(setting_key=HR_OFFBOARDING_SETTING_KEY).first()
    if not setting or not isinstance(setting.setting_value, dict):
        return dict(DEFAULT_HR_CONFIG)
    return {**DEFAULT_HR_CONFIG, **setting.setting_value}


def save_hr_offboarding_config(db: Session, payload: Dict[str, Any]) -> Dict[str, Any]:
    setting = db.query(SystemSetting).filter_by(setting_key=HR_OFFBOARDING_SETTING_KEY).first()
    current = dict(setting.setting_value) if (setting and isinstance(setting.setting_value, dict)) else dict(DEFAULT_HR_CONFIG)

    if payload.get("auto_block_on_100_match") is not None:
        current["auto_block_on_100_match"] = bool(payload["auto_block_on_100_match"])
    if payload.get("scheduled_cutoff_time"):
        parts = str(payload["scheduled_cutoff_time"]).strip().split(":")
        if len(parts) >= 2:
            h, m = int(parts[0]), int(parts[1])
            if 0 <= h <= 23 and 0 <= m <= 59:
                current["scheduled_cutoff_time"] = f"{h:02d}:{m:02d}"
    if payload.get("circuit_breaker_min_count") is not None:
        current["circuit_breaker_min_count"] = max(2, min(500, int(payload["circuit_breaker_min_count"])))
    if payload.get("circuit_breaker_max_ratio") is not None:
        ratio_val = float(payload["circuit_breaker_max_ratio"])
        current["circuit_breaker_max_ratio"] = max(0.01, min(1.0, ratio_val))
    if payload.get("notify_telegram") is not None:
        current["notify_telegram"] = bool(payload["notify_telegram"])
    if payload.get("notify_web_push") is not None:
        current["notify_web_push"] = bool(payload["notify_web_push"])
    if payload.get("saved_column_preset") is not None and isinstance(payload["saved_column_preset"], dict):
        current["saved_column_preset"] = payload["saved_column_preset"]
    if payload.get("hrm_provider"):
        current["hrm_provider"] = str(payload["hrm_provider"]).strip().upper()[:40]

    if not setting:
        setting = SystemSetting(
            setting_key=HR_OFFBOARDING_SETTING_KEY,
            setting_value=dict(current),
            description="HR / Humansoft Offboarding Watchtower & Auto-Block policy configuration",
        )
        db.add(setting)
    else:
        setting.setting_value = dict(current)
        flag_modified(setting, "setting_value")

    db.commit()
    db.refresh(setting)
    return get_hr_offboarding_config(db)


def normalize_thai_name(raw: Optional[str]) -> str:
    """Strip Thai/English honorific prefixes and collapse whitespace for clean comparison."""
    if not raw:
        return ""
    text_val = str(raw).replace("\u200b", "").replace("\xa0", " ").strip()
    text_val = re.sub(r"\s+", " ", text_val)

    changed = True
    while changed and text_val:
        changed = False
        low = text_val.lower()
        for prefix in THAI_PREFIXES:
            p_low = prefix.lower()
            if low.startswith(p_low):
                rest = text_val[len(prefix):]
                # Require boundary for Latin prefixes or dot-less Thai prefixes like นาย/นาง
                if not rest or rest[0] in (" ", ".", "\t") or prefix.endswith(".") or prefix in ("นาย", "นาง", "นางสาว"):
                    text_val = rest.lstrip(" .")
                    changed = True
                    break

    return re.sub(r"\s+", " ", text_val).strip()


def _normalize_emp_id(raw: Optional[str]) -> str:
    if raw is None:
        return ""
    val = str(raw).strip()
    if val.endswith(".0") and val[:-2].isdigit():
        val = val[:-2]
    return val.strip().upper()


def _thai_to_latin_skeleton(text_val: str) -> str:
    """Produce simplified ASCII consonant-vowel skeleton for Tier-3 Thai->English suggestions."""
    clean = normalize_thai_name(text_val)
    if not clean:
        return ""
    out: List[str] = []
    for ch in clean:
        if ch in THAI_CONSONANT_LATIN:
            out.append(THAI_CONSONANT_LATIN[ch])
        elif ch in THAI_VOWEL_LATIN:
            out.append(THAI_VOWEL_LATIN[ch])
        elif ch == " ":
            out.append(" ")
        elif ch.isascii() and ch.isalnum():
            out.append(ch.lower())
    return re.sub(r"\s+", " ", "".join(out)).strip()


def parse_flexible_date(raw: Any) -> Optional[date]:
    """Parse Excel dates, ISO, DD/MM/YYYY, Thai month strings, and Buddhist Era (พ.ศ.) years."""
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    if isinstance(raw, (int, float)):
        num = float(raw)
        if 1000 < num < 100000:
            try:
                return (datetime(1899, 12, 30) + timedelta(days=int(num))).date()
            except Exception:
                return None
        return None

    text_val = str(raw).strip()
    if not text_val or text_val.lower() in {"-", "null", "none", "n/a", "nan"}:
        return None

    # Strip time component if present (e.g., 2026-12-05 00:00:00)
    text_val = re.sub(r"\s+\d{1,2}:\d{2}(:\d{2})?.*$", "", text_val).strip()

    def _fix_year(y: int) -> int:
        if y >= 2400:
            return y - 543
        if 0 <= y < 100:
            # 2-digit Thai year >= 50 (e.g. 69 -> 2569 -> 2026), otherwise 20xx
            return (2500 + y - 543) if y >= 50 else (2000 + y)
        return y

    # 1. ISO YYYY-MM-DD or YYYY/MM/DD
    m_iso = re.match(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})$", text_val)
    if m_iso:
        try:
            y = _fix_year(int(m_iso.group(1)))
            return date(y, int(m_iso.group(2)), int(m_iso.group(3)))
        except ValueError:
            return None

    # 2. DD/MM/YYYY or DD-MM-YYYY or DD.MM.YYYY
    m_dmy = re.match(r"^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2,4})$", text_val)
    if m_dmy:
        try:
            d = int(m_dmy.group(1))
            m = int(m_dmy.group(2))
            y = _fix_year(int(m_dmy.group(3)))
            return date(y, m, d)
        except ValueError:
            return None

    # 3. Thai text date e.g. "5 ธ.ค. 2569" or "05 ธันวาคม 69"
    parts = re.split(r"[\s,]+", text_val)
    if len(parts) >= 3 and parts[0].isdigit():
        day_val = int(parts[0])
        month_key = parts[1].strip()
        month_val = THAI_MONTHS.get(month_key) or THAI_MONTHS.get(month_key.rstrip("."))
        year_digits = re.sub(r"\D", "", parts[2])
        if month_val and year_digits:
            try:
                y = _fix_year(int(year_digits))
                return date(y, month_val, day_val)
            except ValueError:
                return None

    return None


def _score_header_cell(cell_text: str) -> Dict[str, int]:
    clean = re.sub(r"\s+", " ", str(cell_text or "").strip().lower())
    if not clean:
        return {}
    scores: Dict[str, int] = {}
    for field, aliases in HEADER_ALIASES.items():
        best = 0
        for idx, alias in enumerate(aliases):
            a_low = alias.lower()
            if clean == a_low:
                best = max(best, 100 - idx)
            elif a_low in clean:
                # Guard: 'ชื่อ-นามสกุล' must NOT score as first_name
                if field == "first_name" and any(k in clean for k in ("สกุล", "นามสกุล", "full", "อังกฤษ", "english")):
                    continue
                if field == "last_name" and "ชื่อ" in clean and "นามสกุล" in clean:
                    continue
                if field == "employee_id" and ("ชื่อ" in clean or "วัน" in clean):
                    continue
                best = max(best, 70 - idx)
        if best > 0:
            scores[field] = best
    return scores


def _read_tabular_rows(file_bytes: bytes, filename: str) -> List[List[Any]]:
    ext = (filename or "").rsplit(".", 1)[-1].lower() if "." in (filename or "") else ""
    if ext in {"xlsx", "xlsm"}:
        from openpyxl import load_workbook

        wb = load_workbook(io.BytesIO(file_bytes), data_only=True, read_only=True)
        try:
            ws = wb.active
            rows: List[List[Any]] = []
            for row in ws.iter_rows(values_only=True):
                row_list = list(row)
                if any(v is not None and str(v).strip() != "" for v in row_list):
                    rows.append(row_list)
            return rows
        finally:
            wb.close()

    if ext == "csv" or ext == "":
        decoded = None
        for enc in ("utf-8-sig", "utf-8", "cp874", "tis-620"):
            try:
                decoded = file_bytes.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        if decoded is None:
            decoded = file_bytes.decode("utf-8", errors="replace")
        reader = csv.reader(io.StringIO(decoded))
        return [r for r in reader if any(str(c).strip() != "" for c in r)]

    raise ValueError(f"ไม่รองรับนามสกุลไฟล์ '.{ext}' กรุณาอัปโหลดไฟล์ .xlsx หรือ .csv")


def parse_hr_upload(
    file_bytes: bytes,
    filename: str,
    column_overrides: Optional[Dict[str, Any]] = None,
    saved_preset: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Parse Humansoft Excel/CSV regardless of column order or leading report title rows.
    """
    raw_rows = _read_tabular_rows(file_bytes, filename)
    if not raw_rows:
        raise ValueError("ไฟล์ที่อัปโหลดไม่มีข้อมูล")

    # Detect header row within first 15 rows
    best_header_idx = 0
    best_header_score = -1
    scan_limit = min(len(raw_rows), 15)
    for r_idx in range(scan_limit):
        row_cells = raw_rows[r_idx]
        matched_fields: set = set()
        total_score = 0
        for cell in row_cells:
            if cell is None:
                continue
            cell_scores = _score_header_cell(str(cell))
            if cell_scores:
                top_field = max(cell_scores.items(), key=lambda kv: kv[1])[0]
                if top_field not in matched_fields:
                    matched_fields.add(top_field)
                    total_score += cell_scores[top_field]
        # Prefer row with >=2 recognized HR fields
        if len(matched_fields) >= 2 and total_score > best_header_score:
            best_header_score = total_score
            best_header_idx = r_idx

    header_row = raw_rows[best_header_idx]
    headers: List[str] = []
    for col_idx, cell in enumerate(header_row):
        h_text = re.sub(r"\s+", " ", str(cell).strip()) if cell is not None else ""
        headers.append(h_text or f"Column_{col_idx + 1}")

    # Auto-detect column mapping by scoring each header cell
    detected: Dict[str, Optional[int]] = {
        "employee_id": None,
        "first_name": None,
        "last_name": None,
        "full_name": None,
        "department": None,
        "resignation_date": None,
        "username": None,
        "email": None,
        "full_name_en": None,
    }
    used_cols: set = set()

    # Build candidate pairs (score, field, col_idx) and assign greedily highest-first
    candidates: List[Tuple[int, str, int]] = []
    for col_idx, h_text in enumerate(headers):
        scores = _score_header_cell(h_text)
        for field, sc in scores.items():
            candidates.append((sc, field, col_idx))
    candidates.sort(reverse=True, key=lambda x: x[0])

    for sc, field, col_idx in candidates:
        if detected[field] is None and col_idx not in used_cols:
            detected[field] = col_idx
            used_cols.add(col_idx)

    # Apply saved preset for fields that were not detected, if header name exists
    header_to_idx = {h.lower(): idx for idx, h in enumerate(headers)}
    if saved_preset and isinstance(saved_preset, dict):
        for field, preset_header in saved_preset.items():
            if field in detected and detected[field] is None and preset_header:
                idx = header_to_idx.get(str(preset_header).strip().lower())
                if idx is not None and idx not in used_cols:
                    detected[field] = idx
                    used_cols.add(idx)

    # Apply explicit user column overrides (accepts header name or 0-based index)
    if column_overrides and isinstance(column_overrides, dict):
        for field, override_val in column_overrides.items():
            if field not in detected:
                continue
            if override_val in (None, "", "__NONE__"):
                detected[field] = None
                continue
            if isinstance(override_val, int) or (isinstance(override_val, str) and override_val.isdigit()):
                idx = int(override_val)
                if 0 <= idx < len(headers):
                    detected[field] = idx
            else:
                idx = header_to_idx.get(str(override_val).strip().lower())
                if idx is not None:
                    detected[field] = idx

    # Convert index mapping to human-readable header mapping
    mapping_names: Dict[str, Optional[str]] = {
        k: (headers[v] if v is not None and 0 <= v < len(headers) else None)
        for k, v in detected.items()
    }

    parsed_rows: List[Dict[str, Any]] = []
    for offset, row in enumerate(raw_rows[best_header_idx + 1:], start=best_header_idx + 2):
        def _cell(field_key: str) -> Any:
            idx = detected.get(field_key)
            if idx is None or idx >= len(row):
                return None
            return row[idx]

        emp_raw = _cell("employee_id")
        emp_str = _normalize_emp_id(emp_raw) or None

        fn_raw = str(_cell("first_name") or "").strip() or None
        ln_raw = str(_cell("last_name") or "").strip() or None
        full_raw = str(_cell("full_name") or "").strip() or None

        if full_raw and not fn_raw and not ln_raw:
            full_combined = full_raw
        elif fn_raw or ln_raw:
            full_combined = " ".join(p for p in [fn_raw, ln_raw] if p).strip()
        else:
            full_combined = full_raw or ""

        # Skip summary / footer rows (e.g. "รวม", "Total", empty row)
        if not emp_str and not full_combined:
            continue
        low_full = (full_combined or "").strip().lower()
        if low_full.startswith("รวม") or low_full.startswith("total") or low_full.startswith("หมายเหตุ"):
            continue

        dept_raw = str(_cell("department") or "").strip() or None
        resign_raw = _cell("resignation_date")
        resign_date = parse_flexible_date(resign_raw)
        resign_raw_str = str(resign_raw).strip() if resign_raw is not None else None

        parsed_rows.append({
            "row_number": offset,
            "employee_id": emp_str,
            "first_name_th": fn_raw,
            "last_name_th": ln_raw,
            "full_name_th": normalize_thai_name(full_combined) or full_combined or None,
            "full_name_th_raw": full_combined or None,
            "department": dept_raw,
            "resignation_date": resign_date,
            "resignation_date_raw": resign_raw_str,
            "username": str(_cell("username") or "").strip() or None,
            "email": str(_cell("email") or "").strip() or None,
            "full_name_en": str(_cell("full_name_en") or "").strip() or None,
        })

    if not parsed_rows:
        raise ValueError("ไม่พบแถวข้อมูลพนักงานในไฟล์ กรุณาตรวจสอบหัวคอลัมน์ในแท็บตั้งค่าการจับคู่คอลัมน์")

    return {
        "headers": headers,
        "header_row_number": best_header_idx + 1,
        "detected_mapping": mapping_names,
        "rows": parsed_rows,
    }


def _build_identity_lookup_index(db: Session) -> Dict[str, Any]:
    all_identities = db.query(MasterIdentity).all()
    by_emp_id: Dict[str, List[MasterIdentity]] = {}
    by_emp_id_nolead: Dict[str, List[MasterIdentity]] = {}
    by_th_name: Dict[str, List[MasterIdentity]] = {}
    by_username: Dict[str, MasterIdentity] = {}
    by_email: Dict[str, MasterIdentity] = {}

    for ident in all_identities:
        if ident.username:
            by_username[ident.username.strip().lower()] = ident
        if ident.email:
            by_email[ident.email.strip().lower()] = ident
        emp_norm = _normalize_emp_id(ident.employee_id)
        if emp_norm:
            by_emp_id.setdefault(emp_norm, []).append(ident)
            stripped = emp_norm.lstrip("0") or emp_norm
            by_emp_id_nolead.setdefault(stripped, []).append(ident)
        th_norm = normalize_thai_name(ident.full_name_th)
        if th_norm:
            by_th_name.setdefault(th_norm, []).append(ident)

    return {
        "all": all_identities,
        "by_emp_id": by_emp_id,
        "by_emp_id_nolead": by_emp_id_nolead,
        "by_th_name": by_th_name,
        "by_username": by_username,
        "by_email": by_email,
    }


def _candidate_dict(ident: MasterIdentity, score: int, reason: str) -> Dict[str, Any]:
    return {
        "identity_id": ident.id,
        "username": ident.username,
        "full_name": ident.full_name,
        "full_name_th": ident.full_name_th,
        "employee_id": ident.employee_id,
        "department": ident.department,
        "is_active_in_ad": bool(ident.is_active_in_ad),
        "score": score,
        "reason": reason,
    }


def match_hr_row(row_data: Dict[str, Any], index: Dict[str, Any]) -> Tuple[int, str, Optional[MasterIdentity], List[Dict[str, Any]]]:
    """
    4-Tier Confidence Matcher:
      - 100% EMPLOYEE_ID (unique exact match)
      - 100% THAI_FULL_NAME (unique exact normalized Thai name match)
      - 70% SUGGESTED (fuzzy/phonetic/duplicate candidates - NEVER auto-blocked)
      - 0% UNMATCHED (no IT identity candidate found)
    """
    emp_norm = _normalize_emp_id(row_data.get("employee_id"))
    th_norm = normalize_thai_name(row_data.get("full_name_th"))

    # Tier 1: Exact Employee ID
    if emp_norm:
        matches = index["by_emp_id"].get(emp_norm, [])
        if not matches:
            stripped = emp_norm.lstrip("0") or emp_norm
            matches = index["by_emp_id_nolead"].get(stripped, [])
        if len(matches) == 1:
            return 100, "EMPLOYEE_ID", matches[0], []
        if len(matches) > 1:
            cands = [_candidate_dict(m, 75, "รหัสพนักงานซ้ำกันหลายบัญชี") for m in matches[:3]]
            return 70, "SUGGESTED", None, cands

    # Tier 2: Exact Normalized Thai Full Name
    if th_norm:
        th_matches = index["by_th_name"].get(th_norm, [])
        if len(th_matches) == 1:
            return 100, "THAI_FULL_NAME", th_matches[0], []
        if len(th_matches) > 1:
            cands = [_candidate_dict(m, 80, "ชื่อ-นามสกุลไทยซ้ำกันหลายบัญชี") for m in th_matches[:3]]
            return 70, "SUGGESTED", None, cands

    # Optional exact username/email match if provided in file (still 100%)
    if row_data.get("username"):
        u_match = index["by_username"].get(row_data["username"].strip().lower())
        if u_match:
            return 100, "USERNAME", u_match, []
    if row_data.get("email"):
        e_match = index["by_email"].get(row_data["email"].strip().lower())
        if e_match:
            return 100, "EMAIL", e_match, []

    # Tier 3: Phonetic & department suggestion (NEVER auto-blocked)
    skeleton = _thai_to_latin_skeleton(th_norm)
    skel_tokens = [t for t in skeleton.split() if len(t) >= 2]
    dept_low = (row_data.get("department") or "").strip().lower()

    scored: List[Tuple[int, MasterIdentity, str]] = []
    if skel_tokens:
        first_tok = skel_tokens[0]
        last_initial = skel_tokens[1][0] if len(skel_tokens) > 1 else ""
        for ident in index["all"]:
            if (ident.username or "").strip().lower() in {"admin", "superadmin"}:
                continue
            u_low = (ident.username or "").lower()
            en_low = (ident.full_name or "").lower()
            sc = 0
            reasons: List[str] = []

            # Compare first-name phonetic prefix (at least 3 chars overlap)
            u_first = u_low.split(".")[0] if "." in u_low else u_low
            if len(first_tok) >= 3 and len(u_first) >= 3:
                prefix_len = 0
                for a, b in zip(first_tok, u_first):
                    if a == b:
                        prefix_len += 1
                    else:
                        break
                if prefix_len >= 3 or first_tok[:3] in en_low:
                    sc += 40 + min(20, prefix_len * 3)
                    reasons.append("เสียงชื่อคล้ายกัน")

            if last_initial and "." in u_low and u_low.rsplit(".", 1)[1].startswith(last_initial):
                sc += 15
                reasons.append("อักษรย่อนามสกุลตรงกัน")

            if dept_low and ident.department and (dept_low in ident.department.lower() or ident.department.lower() in dept_low):
                sc += 15
                reasons.append("ฝ่าย/แผนกสอดคล้อง")

            if sc >= 45:
                scored.append((min(85, sc), ident, ", ".join(reasons)))

    if scored:
        scored.sort(reverse=True, key=lambda x: x[0])
        cands = [_candidate_dict(ident, sc, rsn) for sc, ident, rsn in scored[:3]]
        return 70, "SUGGESTED", None, cands

    return 0, "UNMATCHED", None, []


def _is_protected_identity(identity: MasterIdentity) -> bool:
    uname_low = (identity.username or "").strip().lower()
    if uname_low in {"admin", "superadmin"}:
        return True
    if identity.is_approved_exception and (identity.exception_type or "").upper() in PROTECTED_ACCOUNT_EXCEPTIONS:
        return True
    return False


def _determine_initial_preview_status(
    confidence: int,
    identity: Optional[MasterIdentity],
    resignation_date: Optional[date],
    cfg: Dict[str, Any],
    immediate_on_same_day: bool = True,
) -> str:
    if confidence < 100 or not identity:
        return "NEEDS_REVIEW" if confidence >= 50 else "UNMATCHED_NO_IT_ACCOUNT"
    if _is_protected_identity(identity):
        return "NEEDS_REVIEW"

    now_bkk = get_bangkok_now()
    today_bkk = now_bkk.date()
    cutoff = str(cfg.get("scheduled_cutoff_time") or "18:00")
    current_hm = now_bkk.strftime("%H:%M")

    if resignation_date:
        if resignation_date > today_bkk:
            return "READY_SCHEDULE"
        if resignation_date == today_bkk and (not immediate_on_same_day) and current_hm < cutoff:
            return "READY_SCHEDULE"

    return "READY_AUTO_BLOCK"


def _record_to_out(rec: HrResignationRecord, identity: Optional[MasterIdentity] = None) -> Dict[str, Any]:
    suggested = []
    if rec.suggested_candidates_json:
        try:
            suggested = json.loads(rec.suggested_candidates_json)
        except Exception:
            suggested = []

    details = None
    if rec.enforcement_details_json:
        try:
            details = json.loads(rec.enforcement_details_json)
        except Exception:
            details = None

    return {
        "id": rec.id,
        "batch_id": rec.batch_id,
        "row_number": rec.row_number,
        "employee_id_raw": rec.employee_id_raw,
        "first_name_th": rec.first_name_th,
        "last_name_th": rec.last_name_th,
        "full_name_th": rec.full_name_th,
        "department_raw": rec.department_raw,
        "resignation_date": rec.resignation_date,
        "resignation_date_raw": rec.resignation_date_raw,
        "match_confidence": rec.match_confidence,
        "match_method": rec.match_method,
        "matched_identity_id": rec.matched_identity_id,
        "matched_username": rec.matched_username,
        "matched_full_name": identity.full_name if identity else None,
        "matched_department": identity.department if identity else None,
        "matched_is_active_in_ad": bool(identity.is_active_in_ad) if identity else None,
        "matched_hr_status": getattr(identity, "hr_status", None) if identity else None,
        "suggested_candidates": suggested,
        "enforcement_status": rec.enforcement_status,
        "sso_blocked": bool(rec.sso_blocked),
        "spokes_disabled_count": rec.spokes_disabled_count or 0,
        "spokes_queued_count": rec.spokes_queued_count or 0,
        "spokes_failed_count": rec.spokes_failed_count or 0,
        "enforcement_details": details,
        "enforced_at": rec.enforced_at,
        "created_at": rec.created_at,
    }


def _batch_to_out(batch: HrResignationBatch) -> Dict[str, Any]:
    col_map = {}
    headers = []
    if batch.column_mapping_json:
        try:
            col_map = json.loads(batch.column_mapping_json)
        except Exception:
            col_map = {}
    if batch.available_headers_json:
        try:
            headers = json.loads(batch.available_headers_json)
        except Exception:
            headers = []
    return {
        "id": batch.id,
        "batch_code": batch.batch_code,
        "source_type": batch.source_type,
        "filename": batch.filename,
        "uploaded_by": batch.uploaded_by,
        "total_rows": batch.total_rows,
        "matched_exact_count": batch.matched_exact_count,
        "needs_review_count": batch.needs_review_count,
        "unmatched_count": batch.unmatched_count,
        "auto_blocked_count": batch.auto_blocked_count,
        "scheduled_count": batch.scheduled_count,
        "circuit_breaker_triggered": bool(batch.circuit_breaker_triggered),
        "status": batch.status,
        "column_mapping": col_map,
        "available_headers": headers,
        "created_at": batch.created_at,
        "committed_at": batch.committed_at,
    }


def _check_circuit_breaker(db: Session, to_block_count: int, cfg: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
    min_count = int(cfg.get("circuit_breaker_min_count") or 10)
    max_ratio = float(cfg.get("circuit_breaker_max_ratio") or 0.10)
    active_count = db.query(MasterIdentity).filter(MasterIdentity.is_active_in_ad == True).count()
    denom = max(active_count, 1)
    ratio = to_block_count / denom
    if to_block_count >= min_count and ratio >= max_ratio:
        pct = round(ratio * 100, 1)
        msg = (
            f"ระงับการ Block อัตโนมัติชั่วคราว (HR Mass-Block Safety Guard): "
            f"ไฟล์นี้จะระงับสิทธิ์พนักงานพร้อมกัน {to_block_count} จาก {active_count} บัญชี ({pct}%) "
            f"— กรุณาตรวจสอบว่าไม่ได้อัปโหลดไฟล์รายชื่อพนักงานทั้งบริษัทแทนไฟล์ลาออก"
        )
        return True, msg
    return False, None


def create_hr_resignation_preview(
    db: Session,
    file_bytes: bytes,
    filename: str,
    uploaded_by: str,
    column_overrides: Optional[Dict[str, Any]] = None,
    source_type: str = "HUMANSOFT_EXCEL",
) -> Dict[str, Any]:
    """Parse HR Excel/CSV and create a PREVIEW batch with 4-tier matching without touching live permissions."""
    cfg = get_hr_offboarding_config(db)
    parsed = parse_hr_upload(
        file_bytes=file_bytes,
        filename=filename,
        column_overrides=column_overrides,
        saved_preset=cfg.get("saved_column_preset"),
    )

    index = _build_identity_lookup_index(db)
    batch_code = f"HR-{get_bangkok_now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4].upper()}"

    batch = HrResignationBatch(
        batch_code=batch_code,
        source_type=source_type or "HUMANSOFT_EXCEL",
        filename=filename[:255],
        uploaded_by=uploaded_by,
        total_rows=len(parsed["rows"]),
        column_mapping_json=json.dumps(parsed["detected_mapping"], ensure_ascii=False),
        available_headers_json=json.dumps(parsed["headers"], ensure_ascii=False),
        status="PREVIEW",
    )
    db.add(batch)
    db.flush()

    exact_cnt = 0
    review_cnt = 0
    unmatched_cnt = 0
    ready_block_cnt = 0
    ident_map: Dict[int, MasterIdentity] = {i.id: i for i in index["all"]}
    created_records: List[HrResignationRecord] = []

    for row in parsed["rows"]:
        confidence, method, matched_ident, candidates = match_hr_row(row, index)
        status_str = _determine_initial_preview_status(
            confidence=confidence,
            identity=matched_ident,
            resignation_date=row.get("resignation_date"),
            cfg=cfg,
            immediate_on_same_day=True,
        )

        if confidence == 100 and matched_ident and not _is_protected_identity(matched_ident):
            exact_cnt += 1
            if status_str == "READY_AUTO_BLOCK":
                ready_block_cnt += 1
        elif status_str == "NEEDS_REVIEW":
            review_cnt += 1
        else:
            unmatched_cnt += 1

        rec = HrResignationRecord(
            batch_id=batch.id,
            row_number=row["row_number"],
            employee_id_raw=row.get("employee_id"),
            first_name_th=row.get("first_name_th"),
            last_name_th=row.get("last_name_th"),
            full_name_th=row.get("full_name_th_raw") or row.get("full_name_th"),
            department_raw=row.get("department"),
            resignation_date=row.get("resignation_date"),
            resignation_date_raw=row.get("resignation_date_raw"),
            match_confidence=confidence,
            match_method=method,
            matched_identity_id=matched_ident.id if matched_ident else None,
            matched_username=matched_ident.username if matched_ident else None,
            suggested_candidates_json=json.dumps(candidates, ensure_ascii=False) if candidates else None,
            enforcement_status=status_str,
        )
        db.add(rec)
        created_records.append(rec)

    cb_triggered, cb_msg = _check_circuit_breaker(db, ready_block_cnt, cfg)
    batch.matched_exact_count = exact_cnt
    batch.needs_review_count = review_cnt
    batch.unmatched_count = unmatched_cnt
    batch.circuit_breaker_triggered = cb_triggered

    db.commit()
    db.refresh(batch)

    return {
        "batch": _batch_to_out(batch),
        "records": [_record_to_out(r, ident_map.get(r.matched_identity_id)) for r in created_records],
        "circuit_breaker_warning": cb_msg if cb_triggered else None,
    }


async def enforce_hr_resignation_for_identity(
    db: Session,
    identity: MasterIdentity,
    resignation_date: Optional[date],
    actor_username: str,
    client_ip: str = "127.0.0.1 (SYSTEM)",
    source_type: str = "HUMANSOFT_EXCEL",
    employee_id_from_hr: Optional[str] = None,
    full_name_th_from_hr: Optional[str] = None,
    immediate_on_same_day: bool = True,
    force_immediate: bool = False,
) -> Dict[str, Any]:
    """
    Enforce HR resignation on a matched MasterIdentity:
    - If resignation_date is in the future (or before cutoff when not immediate), queue as RESIGNED_PENDING.
    - Otherwise immediately Block SSO (AdminUser + Push revoke + MasterIdentity.hr_status='RESIGNED'),
      force-disable all linked Spoke mappings with CIAM Authority Lock, and write Audit Logs.
    """
    if _is_protected_identity(identity):
        return {
            "status": "SKIPPED_PROTECTED",
            "sso_blocked": False,
            "spokes_disabled": 0,
            "spokes_queued": 0,
            "spokes_failed": 0,
            "spokes": [],
            "message": f"บัญชี '{identity.username}' เป็นบัญชีระบบที่ได้รับการยกเว้น",
        }

    cfg = get_hr_offboarding_config(db)
    now_utc = datetime.now(timezone.utc)
    now_bkk = now_utc.astimezone(BANGKOK_TZ)
    today_bkk = now_bkk.date()
    cutoff = str(cfg.get("scheduled_cutoff_time") or "18:00")

    # Persist HR Thai metadata on MasterIdentity to improve future matching
    if employee_id_from_hr and not identity.employee_id:
        identity.employee_id = _normalize_emp_id(employee_id_from_hr)
    if full_name_th_from_hr and not identity.full_name_th:
        identity.full_name_th = normalize_thai_name(full_name_th_from_hr) or full_name_th_from_hr

    effective_date = resignation_date or today_bkk
    is_future = False
    if not force_immediate and resignation_date:
        if resignation_date > today_bkk:
            is_future = True
        elif resignation_date == today_bkk and (not immediate_on_same_day) and now_bkk.strftime("%H:%M") < cutoff:
            is_future = True

    if is_future:
        identity.hr_status = "RESIGNED_PENDING"
        identity.resignation_date = effective_date
        identity.hr_source = source_type
        identity.hr_notes = f"รอระงับสิทธิ์อัตโนมัติตามวันที่มีผล {effective_date.isoformat()}"
        db.add(IamAuditLog(
            actor_username=actor_username,
            action_type="HR_RESIGNATION_SCHEDULED",
            target_username=identity.username,
            affected_app_code="SSO_ALL",
            previous_status="ACTIVE",
            new_status="RESIGNED_PENDING",
            execution_mode="HR_WATCHTOWER",
            ip_address=client_ip,
            reason=f"กำหนดระงับสิทธิ์ล่วงหน้าตามไฟล์ HR (วันที่มีผล: {effective_date.isoformat()})",
            status="SUCCESS",
        ))
        db.flush()
        return {
            "status": "SCHEDULED",
            "sso_blocked": False,
            "spokes_disabled": 0,
            "spokes_queued": 0,
            "spokes_failed": 0,
            "spokes": [],
            "effective_date": effective_date.isoformat(),
            "message": f"เข้าคิวรอระงับสิทธิ์วันที่ {effective_date.isoformat()}",
        }

    # Immediate Block SSO & Force Spoke Deprovisioning
    identity.hr_status = "RESIGNED"
    identity.resignation_date = effective_date
    identity.hr_blocked_at = now_utc
    identity.hr_source = source_type
    identity.hr_notes = f"ระงับสิทธิ์ SSO อัตโนมัติจากข้อมูลลาออก HR ({effective_date.isoformat()})"

    # Block AdminUser / Portal login immediately
    clean_uname = (identity.username or "").strip().lower()
    linked_admin = (
        db.query(AdminUser)
        .filter(func.lower(AdminUser.username) == clean_uname)
        .first()
    )
    if linked_admin and linked_admin.is_active:
        linked_admin.is_active = False

    try:
        from app.services.web_push_service import revoke_user_push_subscriptions
        revoke_user_push_subscriptions(db, identity.username)
    except Exception as wp_err:
        logger.debug("Revoke Web Push subscriptions skipped: %s", wp_err)
    try:
        from app.services.webauthn_service import revoke_user_passkeys
        revoke_user_passkeys(db, identity.username)
    except Exception as pk_err:
        logger.debug("Revoke Passkeys skipped: %s", pk_err)

    db.commit()

    # Force disable across all active linked Spoke applications
    mappings = (
        db.query(AppAccountMapping, ConnectedApplication)
        .join(ConnectedApplication, AppAccountMapping.application_id == ConnectedApplication.id)
        .filter(
            AppAccountMapping.identity_id == identity.id,
            ConnectedApplication.is_active == True,
        )
        .all()
    )

    spokes_disabled = 0
    spokes_queued = 0
    spokes_failed = 0
    spoke_results: List[Dict[str, Any]] = []
    reason_text = f"HR Resignation Auto-Block (Effective {effective_date.isoformat()})"

    for mapping, app in mappings:
        app_code_low = (app.app_code or "").strip().lower()
        prev_app_status = "ACTIVE" if mapping.is_active_in_app else "DISABLED"

        # Respect AD One-Way safety guardrail
        if app_code_low == "ad":
            if not getattr(app, "ad_allow_status_patch", False):
                if identity.is_active_in_ad:
                    spoke_results.append({
                        "app_code": app.app_code,
                        "app_name": app.app_name,
                        "action": "AD_MANUAL_REQUIRED",
                        "message": "AD Gateway ปิด PATCH สถานะอัตโนมัติ (แจ้งเตือน HR-Ghost ให้ IT ปิดใน AD)",
                    })
                continue

        # Skip already-disabled mappings unless not locked yet
        if not mapping.is_active_in_app:
            if not mapping.is_status_locked:
                mapping.is_status_locked = True
                mapping.status_origin = "HR_OFFBOARDING"
                mapping.status_updated_at = now_utc
                mapping.status_reason = f"ล็อคสิทธิ์ตามข้อมูลลาออก HR ({effective_date.isoformat()})"
                db.commit()
            spoke_results.append({
                "app_code": app.app_code,
                "app_name": app.app_name,
                "action": "ALREADY_DISABLED",
                "message": "ปิดใช้งานอยู่แล้ว (ล็อคสิทธิ์เพิ่มแล้ว)",
            })
            continue

        connector = get_connector_for_app(app)
        try:
            conn_res = await connector.deprovision(username=mapping.app_username, reason=reason_text)
            is_read_only = (
                conn_res.execution_mode == "READ_ONLY_AUDIT"
                or bool((conn_res.details or {}).get("read_only"))
            )
            if is_read_only:
                spoke_results.append({
                    "app_code": app.app_code,
                    "app_name": app.app_name,
                    "action": "MANUAL_REQUIRED",
                    "message": conn_res.message,
                })
                continue

            if conn_res.success:
                mapping.is_active_in_app = False
                mapping.is_status_locked = True
                mapping.status_origin = "HR_OFFBOARDING"
                mapping.status_updated_at = now_utc
                mapping.status_reason = f"ระงับสิทธิ์อัตโนมัติตามข้อมูลลาออก HR ({effective_date.isoformat()})"
                mapping.last_sync_status = "IN_SYNC"
                if app_code_low == "ad":
                    identity.is_active_in_ad = False

                is_queued = (conn_res.execution_mode == "SSO_CLIENT")
                if is_queued:
                    spokes_queued += 1
                    act_label = "QUEUED_MODE_C"
                else:
                    spokes_disabled += 1
                    act_label = "DISABLED"

                spoke_results.append({
                    "app_code": app.app_code,
                    "app_name": app.app_name,
                    "action": act_label,
                    "message": conn_res.message,
                })
                db.add(IamAuditLog(
                    actor_username=actor_username,
                    action_type="HR_AUTO_BLOCK_RESIGNED",
                    target_username=identity.username,
                    affected_app_code=app.app_code,
                    previous_status=prev_app_status,
                    new_status="DISABLED",
                    execution_mode=conn_res.execution_mode,
                    ip_address=client_ip,
                    reason=reason_text,
                    status="SUCCESS",
                    details=json.dumps({"app_username": mapping.app_username, "message": conn_res.message}, ensure_ascii=False),
                ))
                db.commit()
            else:
                spokes_failed += 1
                spoke_results.append({
                    "app_code": app.app_code,
                    "app_name": app.app_name,
                    "action": "FAILED",
                    "message": conn_res.message,
                })
                db.add(IamAuditLog(
                    actor_username=actor_username,
                    action_type="HR_AUTO_BLOCK_RESIGNED",
                    target_username=identity.username,
                    affected_app_code=app.app_code,
                    previous_status=prev_app_status,
                    new_status=prev_app_status,
                    execution_mode=conn_res.execution_mode,
                    ip_address=client_ip,
                    reason=f"{reason_text} — Failed: {conn_res.message}",
                    status="FAILED",
                ))
                db.commit()
        except Exception as exc:
            spokes_failed += 1
            logger.error("HR auto-block failed for %s on app %s: %s", identity.username, app.app_code, exc)
            spoke_results.append({
                "app_code": app.app_code,
                "app_name": app.app_name,
                "action": "FAILED",
                "message": str(exc)[:200],
            })

    # Always write top-level SSO Block audit log so Daily Digest & Audit Trail show it clearly
    db.add(IamAuditLog(
        actor_username=actor_username,
        action_type="HR_AUTO_BLOCK_RESIGNED",
        target_username=identity.username,
        affected_app_code="SSO_ALL",
        previous_status="ACTIVE",
        new_status="DISABLED",
        execution_mode="HR_WATCHTOWER",
        ip_address=client_ip,
        reason=f"ระงับสิทธิ์ SSO ทันทีตามข้อมูลลาออก HR (วันที่มีผล: {effective_date.isoformat()}) | AD ยังเปิด={bool(identity.is_active_in_ad)}",
        status="SUCCESS" if spokes_failed == 0 else "WARNING",
        details=json.dumps({
            "effective_date": effective_date.isoformat(),
            "spokes_disabled": spokes_disabled,
            "spokes_queued": spokes_queued,
            "spokes_failed": spokes_failed,
            "ad_still_active": bool(identity.is_active_in_ad),
        }, ensure_ascii=False),
    ))
    db.flush()

    return {
        "status": "AUTO_BLOCKED",
        "sso_blocked": True,
        "spokes_disabled": spokes_disabled,
        "spokes_queued": spokes_queued,
        "spokes_failed": spokes_failed,
        "ad_still_active": bool(identity.is_active_in_ad),
        "spokes": spoke_results,
        "effective_date": effective_date.isoformat(),
        "message": f"Block SSO แล้ว (ปิด Spoke {spokes_disabled}, คิว Mode C {spokes_queued}, ล้มเหลว {spokes_failed})",
    }


async def send_hr_offboarding_notifications(
    db: Session,
    batch_code: str,
    enforced_items: List[Dict[str, Any]],
    scheduled_items: List[Dict[str, Any]],
    circuit_breaker_msg: Optional[str] = None,
) -> Dict[str, Any]:
    """Dispatch real-time Telegram & PWA Web Push notifications for HR Watchtower actions."""
    cfg = get_hr_offboarding_config(db)
    tg_result: Dict[str, Any] = {"sent": 0, "skipped": True}
    wp_result: Dict[str, Any] = {"sent_count": 0, "skipped": True}

    if not enforced_items and not scheduled_items and not circuit_breaker_msg:
        return {"telegram": tg_result, "web_push": wp_result}

    if cfg.get("notify_telegram", True):
        try:
            from app.services.telegram_service import (
                _get_active_admin_telegram_ids,
                get_health_monitor_config,
                send_telegram_message,
            )

            hm_cfg = get_health_monitor_config(db)
            bot_token = (hm_cfg.get("bot_token") or "").strip()
            recipients: List[str] = []
            if hm_cfg.get("chat_id"):
                recipients.append(str(hm_cfg["chat_id"]).strip())
            for tid in _get_active_admin_telegram_ids(db):
                if tid not in recipients:
                    recipients.append(tid)

            if bot_token and recipients:
                if circuit_breaker_msg:
                    tg_text = (
                        f"🛑 <b>[CIAM HR Watchtower] Circuit Breaker Triggered</b>\n"
                        f"<b>Batch:</b> <code>{html.escape(batch_code)}</code>\n"
                        f"{html.escape(circuit_breaker_msg)}"
                    )
                else:
                    lines = [
                        f"🚨 <b>[CIAM HR Watchtower] ระงับสิทธิ์พนักงานลาออกอัตโนมัติ</b>",
                        f"<b>Batch:</b> <code>{html.escape(batch_code)}</code>",
                        f"<b>Block SSO + Force Spoke ทันที:</b> {len(enforced_items)} ราย",
                    ]
                    if scheduled_items:
                        lines.append(f"<b>เข้าคิวรอวันที่มีผล:</b> {len(scheduled_items)} ราย")
                    for item in enforced_items[:8]:
                        ad_warn = " ⚠️AD ยังเปิด (HR-Ghost)" if item.get("ad_still_active") else ""
                        lines.append(
                            f"• <code>{html.escape(str(item.get('username')))}</code> "
                            f"({html.escape(str(item.get('full_name_th') or '-'))}) — "
                            f"ปิด Spoke {item.get('spokes_disabled', 0)}, คิว Mode C {item.get('spokes_queued', 0)}{ad_warn}"
                        )
                    if len(enforced_items) > 8:
                        lines.append(f"…และอีก {len(enforced_items) - 8} ราย")
                    tg_text = "\n".join(lines)

                sent_ok = 0
                for chat_id in recipients:
                    ok, _ = await send_telegram_message(bot_token, chat_id, tg_text, parse_mode="HTML")
                    if ok:
                        sent_ok += 1
                tg_result = {"sent": sent_ok, "recipients": len(recipients), "skipped": False}
        except Exception as tg_err:
            logger.warning("HR Watchtower Telegram notification failed: %s", tg_err)
            tg_result = {"sent": 0, "error": str(tg_err)[:150], "skipped": False}

    if cfg.get("notify_web_push", True):
        try:
            from app.services.web_push_service import dispatch_admin_web_push

            if circuit_breaker_msg:
                title = "🛑 HR Watchtower: ระงับการ Block หมู่ (Safety Guard)"
                body = circuit_breaker_msg[:240]
            else:
                ad_ghost_cnt = sum(1 for x in enforced_items if x.get("ad_still_active"))
                title = f"🚨 HR Watchtower: Block SSO ทันที {len(enforced_items)} ราย"
                body = (
                    f"Force ปิดสิทธิ์ Spoke ที่เกี่ยวข้องและล็อคสิทธิ์แล้ว"
                    + (f" • พบ {ad_ghost_cnt} รายที่ AD ยังเปิด (HR-Ghost)" if ad_ghost_cnt else "")
                    + (f" • รอวันมีผล {len(scheduled_items)} ราย" if scheduled_items else "")
                )

            wp_result = await dispatch_admin_web_push(
                db=db,
                title=title,
                body=body,
                url="/offboarding?tab=hr",
                category="HR_OFFBOARDING",
                severity="critical",
                urgency="high",
            )
        except Exception as wp_err:
            logger.warning("HR Watchtower Web Push failed: %s", wp_err)
            wp_result = {"sent_count": 0, "error": str(wp_err)[:150], "skipped": False}

    return {"telegram": tg_result, "web_push": wp_result}


async def commit_hr_resignation_batch(
    db: Session,
    batch_id: int,
    actor_username: str,
    client_ip: str = "127.0.0.1 (SYSTEM)",
    auto_enforce_exact: bool = True,
    force_override_circuit_breaker: bool = False,
    save_column_preset: bool = True,
    immediate_on_same_day: bool = True,
) -> Dict[str, Any]:
    """Commit a PREVIEW batch, enforcing 100% matched rows with Circuit Breaker protection."""
    batch = db.query(HrResignationBatch).filter(HrResignationBatch.id == batch_id).first()
    if not batch:
        raise ValueError(f"ไม่พบ Batch ID {batch_id}")

    cfg = get_hr_offboarding_config(db)
    if save_column_preset and batch.column_mapping_json:
        try:
            col_map = json.loads(batch.column_mapping_json)
            save_hr_offboarding_config(db, {"saved_column_preset": col_map})
        except Exception:
            pass

    records = (
        db.query(HrResignationRecord)
        .filter(HrResignationRecord.batch_id == batch.id)
        .order_by(HrResignationRecord.row_number.asc())
        .all()
    )

    ident_ids = [r.matched_identity_id for r in records if r.matched_identity_id]
    ident_map: Dict[int, MasterIdentity] = {}
    if ident_ids:
        for ident in db.query(MasterIdentity).filter(MasterIdentity.id.in_(ident_ids)).all():
            ident_map[ident.id] = ident

    # Evaluate circuit breaker before executing
    due_exact_records = []
    for rec in records:
        if rec.match_confidence == 100 and rec.matched_identity_id and rec.matched_identity_id in ident_map:
            ident = ident_map[rec.matched_identity_id]
            if not _is_protected_identity(ident):
                preview_st = _determine_initial_preview_status(
                    100, ident, rec.resignation_date, cfg, immediate_on_same_day=immediate_on_same_day
                )
                if preview_st == "READY_AUTO_BLOCK":
                    due_exact_records.append(rec)

    cb_triggered, cb_msg = _check_circuit_breaker(db, len(due_exact_records), cfg)
    if auto_enforce_exact and cb_triggered and not force_override_circuit_breaker:
        batch.circuit_breaker_triggered = True
        batch.status = "BLOCKED_BY_GUARD"
        for rec in due_exact_records:
            rec.enforcement_status = "GUARD_BLOCKED"
        db.add(IamAuditLog(
            actor_username=actor_username,
            action_type="HR_MASS_BLOCK_GUARD_TRIGGERED",
            target_username=batch.batch_code,
            affected_app_code="HR_WATCHTOWER",
            execution_mode="SAFETY_GUARD",
            ip_address=client_ip,
            reason=cb_msg,
            status="FAILED",
        ))
        db.commit()
        notif = await send_hr_offboarding_notifications(
            db, batch.batch_code, [], [], circuit_breaker_msg=cb_msg
        )
        return {
            "batch": _batch_to_out(batch),
            "enforced_count": 0,
            "scheduled_count": 0,
            "already_inactive_count": 0,
            "needs_review_count": batch.needs_review_count,
            "unmatched_count": batch.unmatched_count,
            "failed_count": 0,
            "circuit_breaker_blocked": True,
            "circuit_breaker_message": cb_msg,
            "notifications_sent": notif,
            "records": [_record_to_out(r, ident_map.get(r.matched_identity_id)) for r in records],
        }

    enforced_items: List[Dict[str, Any]] = []
    scheduled_items: List[Dict[str, Any]] = []
    enforced_cnt = 0
    scheduled_cnt = 0
    already_cnt = 0
    failed_cnt = 0
    now_utc = datetime.now(timezone.utc)

    for rec in records:
        ident = ident_map.get(rec.matched_identity_id) if rec.matched_identity_id else None
        if rec.match_confidence == 100 and ident and not _is_protected_identity(ident) and auto_enforce_exact:
            res = await enforce_hr_resignation_for_identity(
                db=db,
                identity=ident,
                resignation_date=rec.resignation_date,
                actor_username=actor_username,
                client_ip=client_ip,
                source_type=batch.source_type,
                employee_id_from_hr=rec.employee_id_raw,
                full_name_th_from_hr=rec.full_name_th,
                immediate_on_same_day=immediate_on_same_day,
            )
            rec.sso_blocked = bool(res.get("sso_blocked"))
            rec.spokes_disabled_count = int(res.get("spokes_disabled") or 0)
            rec.spokes_queued_count = int(res.get("spokes_queued") or 0)
            rec.spokes_failed_count = int(res.get("spokes_failed") or 0)
            rec.enforcement_details_json = json.dumps(res, ensure_ascii=False)
            rec.enforced_at = now_utc

            if res["status"] == "SCHEDULED":
                rec.enforcement_status = "SCHEDULED"
                scheduled_cnt += 1
                scheduled_items.append({"username": ident.username, "full_name_th": rec.full_name_th})
            elif res["status"] == "AUTO_BLOCKED":
                rec.enforcement_status = "AUTO_BLOCKED" if rec.spokes_failed_count == 0 else "FAILED"
                if rec.spokes_failed_count > 0:
                    failed_cnt += 1
                enforced_cnt += 1
                enforced_items.append({
                    "username": ident.username,
                    "full_name_th": rec.full_name_th or ident.full_name_th,
                    "spokes_disabled": rec.spokes_disabled_count,
                    "spokes_queued": rec.spokes_queued_count,
                    "ad_still_active": bool(res.get("ad_still_active")),
                })
        elif rec.enforcement_status in ("READY_AUTO_BLOCK", "READY_SCHEDULE") and not auto_enforce_exact:
            rec.enforcement_status = "PENDING_PREVIEW"

    batch.auto_blocked_count = enforced_cnt
    batch.scheduled_count = scheduled_cnt
    batch.circuit_breaker_triggered = False
    batch.status = "COMMITTED"
    batch.committed_at = now_utc
    db.commit()
    db.refresh(batch)

    notif = await send_hr_offboarding_notifications(
        db=db,
        batch_code=batch.batch_code,
        enforced_items=enforced_items,
        scheduled_items=scheduled_items,
    )

    return {
        "batch": _batch_to_out(batch),
        "enforced_count": enforced_cnt,
        "scheduled_count": scheduled_cnt,
        "already_inactive_count": already_cnt,
        "needs_review_count": batch.needs_review_count,
        "unmatched_count": batch.unmatched_count,
        "failed_count": failed_cnt,
        "circuit_breaker_blocked": False,
        "circuit_breaker_message": None,
        "notifications_sent": notif,
        "records": [_record_to_out(r, ident_map.get(r.matched_identity_id)) for r in records],
    }


async def link_hr_record_to_identity(
    db: Session,
    record_id: int,
    identity_id: int,
    actor_username: str,
    client_ip: str = "127.0.0.1 (SYSTEM)",
    enforce_now: bool = True,
) -> Dict[str, Any]:
    """Manually link an uncertain HR record to a MasterIdentity, learning its Thai name & employee_id permanently."""
    rec = db.query(HrResignationRecord).filter(HrResignationRecord.id == record_id).first()
    if not rec:
        raise ValueError(f"ไม่พบรายการ HR Record ID {record_id}")
    ident = db.query(MasterIdentity).filter(MasterIdentity.id == identity_id).first()
    if not ident:
        raise ValueError(f"ไม่พบตัวตนพนักงาน ID {identity_id}")
    if _is_protected_identity(ident):
        raise ValueError("ไม่สามารถผูกกับบัญชีระบบที่ได้รับการยกเว้นได้")

    batch = db.query(HrResignationBatch).filter(HrResignationBatch.id == rec.batch_id).first()

    # Persist Thai name & employee_id onto MasterIdentity so future uploads match 100% automatically
    if rec.full_name_th:
        ident.full_name_th = normalize_thai_name(rec.full_name_th) or rec.full_name_th
    if rec.employee_id_raw and not ident.employee_id:
        ident.employee_id = _normalize_emp_id(rec.employee_id_raw)

    was_unmatched_or_review = rec.match_confidence < 100
    rec.matched_identity_id = ident.id
    rec.matched_username = ident.username
    rec.match_confidence = 100
    rec.match_method = "MANUAL_LINK"

    db.add(IamAuditLog(
        actor_username=actor_username,
        action_type="HR_IDENTITY_LINKED",
        target_username=ident.username,
        affected_app_code="HR_WATCHTOWER",
        execution_mode="MANUAL_LINK",
        ip_address=client_ip,
        reason=f"ผูกชื่อไทย '{rec.full_name_th or '-'}' (รหัส {rec.employee_id_raw or '-'}) เข้ากับบัญชี '{ident.username}'",
        status="SUCCESS",
    ))

    if enforce_now:
        res = await enforce_hr_resignation_for_identity(
            db=db,
            identity=ident,
            resignation_date=rec.resignation_date,
            actor_username=actor_username,
            client_ip=client_ip,
            source_type=batch.source_type if batch else "HUMANSOFT_MANUAL",
            employee_id_from_hr=rec.employee_id_raw,
            full_name_th_from_hr=rec.full_name_th,
            immediate_on_same_day=True,
        )
        rec.sso_blocked = bool(res.get("sso_blocked"))
        rec.spokes_disabled_count = int(res.get("spokes_disabled") or 0)
        rec.spokes_queued_count = int(res.get("spokes_queued") or 0)
        rec.spokes_failed_count = int(res.get("spokes_failed") or 0)
        rec.enforcement_details_json = json.dumps(res, ensure_ascii=False)
        rec.enforced_at = datetime.now(timezone.utc)
        rec.enforcement_status = "SCHEDULED" if res["status"] == "SCHEDULED" else "AUTO_BLOCKED"

        if batch:
            if was_unmatched_or_review:
                batch.matched_exact_count += 1
                if batch.needs_review_count > 0:
                    batch.needs_review_count -= 1
            if res["status"] == "AUTO_BLOCKED":
                batch.auto_blocked_count += 1
                await send_hr_offboarding_notifications(
                    db=db,
                    batch_code=batch.batch_code,
                    enforced_items=[{
                        "username": ident.username,
                        "full_name_th": rec.full_name_th or ident.full_name_th,
                        "spokes_disabled": rec.spokes_disabled_count,
                        "spokes_queued": rec.spokes_queued_count,
                        "ad_still_active": bool(res.get("ad_still_active")),
                    }],
                    scheduled_items=[],
                )
            elif res["status"] == "SCHEDULED":
                batch.scheduled_count += 1
    else:
        cfg = get_hr_offboarding_config(db)
        rec.enforcement_status = _determine_initial_preview_status(100, ident, rec.resignation_date, cfg)

    db.commit()
    db.refresh(rec)
    return _record_to_out(rec, ident)


def dismiss_hr_record(
    db: Session,
    record_id: int,
    actor_username: str,
    client_ip: str = "127.0.0.1 (SYSTEM)",
) -> Dict[str, Any]:
    rec = db.query(HrResignationRecord).filter(HrResignationRecord.id == record_id).first()
    if not rec:
        raise ValueError(f"ไม่พบรายการ HR Record ID {record_id}")
    rec.enforcement_status = "DISMISSED"
    db.add(IamAuditLog(
        actor_username=actor_username,
        action_type="HR_RECORD_DISMISSED",
        target_username=rec.matched_username or rec.full_name_th or f"ROW_{rec.row_number}",
        affected_app_code="HR_WATCHTOWER",
        execution_mode="MANUAL_ACTION",
        ip_address=client_ip,
        reason="ทำเครื่องหมายว่าไม่เกี่ยวข้อง / ไม่มีบัญชี IT",
        status="SUCCESS",
    ))
    db.commit()
    db.refresh(rec)
    ident = db.query(MasterIdentity).filter(MasterIdentity.id == rec.matched_identity_id).first() if rec.matched_identity_id else None
    return _record_to_out(rec, ident)


def import_hr_master_seed(
    db: Session,
    file_bytes: bytes,
    filename: str,
    actor_username: str,
    client_ip: str = "127.0.0.1 (SYSTEM)",
    column_overrides: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    One-Time / Periodic Master Roster Seed from Humansoft:
    Enriches MasterIdentity.full_name_th and MasterIdentity.employee_id without disabling anyone.
    """
    cfg = get_hr_offboarding_config(db)
    parsed = parse_hr_upload(
        file_bytes=file_bytes,
        filename=filename,
        column_overrides=column_overrides,
        saved_preset=cfg.get("saved_column_preset"),
    )
    index = _build_identity_lookup_index(db)

    matched_cnt = 0
    updated_cnt = 0
    unmatched_cnt = 0
    samples: List[Dict[str, Any]] = []

    for row in parsed["rows"]:
        ident: Optional[MasterIdentity] = None
        if row.get("username"):
            ident = index["by_username"].get(row["username"].strip().lower())
        if not ident and row.get("email"):
            ident = index["by_email"].get(row["email"].strip().lower())
        if not ident and row.get("employee_id"):
            emp_matches = index["by_emp_id"].get(_normalize_emp_id(row["employee_id"]), [])
            if len(emp_matches) == 1:
                ident = emp_matches[0]
        if not ident and row.get("full_name_en"):
            en_low = row["full_name_en"].strip().lower()
            en_matches = [i for i in index["all"] if (i.full_name or "").strip().lower() == en_low]
            if len(en_matches) == 1:
                ident = en_matches[0]
        if not ident and row.get("full_name_th"):
            th_matches = index["by_th_name"].get(normalize_thai_name(row["full_name_th"]), [])
            if len(th_matches) == 1:
                ident = th_matches[0]

        if not ident:
            unmatched_cnt += 1
            continue

        matched_cnt += 1
        changed = False
        new_th = normalize_thai_name(row.get("full_name_th")) or row.get("full_name_th")
        if new_th and ident.full_name_th != new_th:
            ident.full_name_th = new_th
            changed = True
        new_emp = _normalize_emp_id(row.get("employee_id"))
        if new_emp and ident.employee_id != new_emp:
            ident.employee_id = new_emp
            changed = True
        if changed:
            updated_cnt += 1
            if len(samples) < 15:
                samples.append({
                    "username": ident.username,
                    "employee_id": ident.employee_id,
                    "full_name_th": ident.full_name_th,
                })

    db.add(IamAuditLog(
        actor_username=actor_username,
        action_type="HR_MASTER_SEED_IMPORT",
        target_username="MASTER_IDENTITIES",
        affected_app_code="HR_WATCHTOWER",
        execution_mode="EXCEL_IMPORT",
        ip_address=client_ip,
        reason=f"นำเข้าข้อมูลพนักงานจาก Humansoft ({filename}): จับคู่ได้ {matched_cnt}/{len(parsed['rows'])}, อัปเดต {updated_cnt} ราย",
        status="SUCCESS",
    ))
    db.commit()

    return {
        "total_rows": len(parsed["rows"]),
        "matched_count": matched_cnt,
        "updated_count": updated_cnt,
        "unmatched_count": unmatched_cnt,
        "detected_mapping": parsed["detected_mapping"],
        "available_headers": parsed["headers"],
        "sample_updated": samples,
    }


async def process_due_hr_resignations(db: Session) -> int:
    """
    Scheduled worker job: enforce any MasterIdentity with hr_status='RESIGNED_PENDING'
    whose resignation_date has arrived (and cutoff time passed if today).
    """
    cfg = get_hr_offboarding_config(db)
    now_bkk = get_bangkok_now()
    today_bkk = now_bkk.date()
    cutoff = str(cfg.get("scheduled_cutoff_time") or "18:00")
    current_hm = now_bkk.strftime("%H:%M")

    pending_identities = (
        db.query(MasterIdentity)
        .filter(
            MasterIdentity.hr_status == "RESIGNED_PENDING",
            MasterIdentity.resignation_date != None,
            MasterIdentity.resignation_date <= today_bkk,
        )
        .all()
    )

    due_identities: List[MasterIdentity] = []
    for ident in pending_identities:
        if ident.resignation_date < today_bkk or current_hm >= cutoff:
            due_identities.append(ident)

    if not due_identities:
        return 0

    enforced_items: List[Dict[str, Any]] = []
    for ident in due_identities:
        res = await enforce_hr_resignation_for_identity(
            db=db,
            identity=ident,
            resignation_date=ident.resignation_date,
            actor_username="HR-Scheduler",
            client_ip="127.0.0.1 (SYSTEM)",
            source_type=ident.hr_source or "HR_SCHEDULED",
            force_immediate=True,
        )
        if res["status"] == "AUTO_BLOCKED":
            # Update any linked HrResignationRecord waiting on this identity
            linked_recs = (
                db.query(HrResignationRecord)
                .filter(
                    HrResignationRecord.matched_identity_id == ident.id,
                    HrResignationRecord.enforcement_status == "SCHEDULED",
                )
                .all()
            )
            for rec in linked_recs:
                rec.enforcement_status = "AUTO_BLOCKED"
                rec.sso_blocked = True
                rec.spokes_disabled_count = int(res.get("spokes_disabled") or 0)
                rec.spokes_queued_count = int(res.get("spokes_queued") or 0)
                rec.spokes_failed_count = int(res.get("spokes_failed") or 0)
                rec.enforcement_details_json = json.dumps(res, ensure_ascii=False)
                rec.enforced_at = datetime.now(timezone.utc)

            enforced_items.append({
                "username": ident.username,
                "full_name_th": ident.full_name_th or ident.full_name,
                "spokes_disabled": res.get("spokes_disabled", 0),
                "spokes_queued": res.get("spokes_queued", 0),
                "ad_still_active": bool(res.get("ad_still_active")),
            })

    db.commit()
    if enforced_items:
        await send_hr_offboarding_notifications(
            db=db,
            batch_code=f"HR-SCHED-{today_bkk.strftime('%Y%m%d')}",
            enforced_items=enforced_items,
            scheduled_items=[],
        )
    return len(enforced_items)


def clear_hr_resignation_block(
    db: Session,
    identity_id: int,
    actor_username: str,
    reason: str = "HR ปลดสถานะลาออก / กลับเข้าทำงาน",
    client_ip: str = "127.0.0.1 (SYSTEM)",
) -> Dict[str, Any]:
    """Reset HR resignation status back to ACTIVE (Admin/HR manual override)."""
    ident = db.query(MasterIdentity).filter(MasterIdentity.id == identity_id).first()
    if not ident:
        raise ValueError(f"ไม่พบตัวตนพนักงาน ID {identity_id}")

    prev_hr = ident.hr_status
    ident.hr_status = "ACTIVE"
    ident.resignation_date = None
    ident.hr_blocked_at = None
    ident.hr_notes = reason[:255]

    linked_admin = (
        db.query(AdminUser)
        .filter(func.lower(AdminUser.username) == (ident.username or "").strip().lower())
        .first()
    )
    if linked_admin and ident.is_active_in_ad:
        linked_admin.is_active = True

    db.add(IamAuditLog(
        actor_username=actor_username,
        action_type="HR_BLOCK_CLEARED",
        target_username=ident.username,
        affected_app_code="SSO_ALL",
        previous_status=prev_hr,
        new_status="ACTIVE",
        execution_mode="MANUAL_ACTION",
        ip_address=client_ip,
        reason=reason,
        status="SUCCESS",
    ))
    db.commit()
    return {
        "identity_id": ident.id,
        "username": ident.username,
        "hr_status": ident.hr_status,
        "message": f"ปลดสถานะ HR ลาออกของ '{ident.username}' เรียบร้อยแล้ว",
    }


def get_hr_watch_list(db: Session) -> List[Dict[str, Any]]:
    """Return all identities flagged by HR Watchtower (RESIGNED or RESIGNED_PENDING) with live AD/Spoke state."""
    identities = (
        db.query(MasterIdentity)
        .filter(MasterIdentity.hr_status.in_(["RESIGNED", "RESIGNED_PENDING"]))
        .order_by(MasterIdentity.resignation_date.asc().nullslast(), MasterIdentity.updated_at.desc())
        .all()
    )
    if not identities:
        return []

    ident_ids = [i.id for i in identities]
    mappings = (
        db.query(AppAccountMapping, ConnectedApplication)
        .join(ConnectedApplication, AppAccountMapping.application_id == ConnectedApplication.id)
        .filter(
            AppAccountMapping.identity_id.in_(ident_ids),
            AppAccountMapping.is_active_in_app == True,
            ConnectedApplication.is_active == True,
        )
        .all()
    )
    active_spokes_by_ident: Dict[int, List[str]] = {}
    for m, app in mappings:
        if (app.app_code or "").lower() == "ad":
            continue
        active_spokes_by_ident.setdefault(m.identity_id, []).append(app.app_name)

    items: List[Dict[str, Any]] = []
    for ident in identities:
        spokes = active_spokes_by_ident.get(ident.id, [])
        is_hr_ghost = bool(
            ident.hr_status == "RESIGNED" and (ident.is_active_in_ad or len(spokes) > 0)
        )
        items.append({
            "identity_id": ident.id,
            "username": ident.username,
            "full_name": ident.full_name,
            "full_name_th": ident.full_name_th,
            "employee_id": ident.employee_id,
            "department": ident.department,
            "hr_status": ident.hr_status,
            "resignation_date": ident.resignation_date,
            "hr_blocked_at": ident.hr_blocked_at,
            "hr_source": ident.hr_source,
            "is_active_in_ad": bool(ident.is_active_in_ad),
            "active_spokes_count": len(spokes),
            "active_spokes": spokes,
            "is_hr_ghost": is_hr_ghost,
        })
    return items
