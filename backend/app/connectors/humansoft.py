"""
HumanSoft Open API Read-Only Connector (Shadow HR Governance).

Uses ONLY the 2 read-only GET endpoints requiring `employee:read:basic` scope:
- GET /api/v1/open-apis/employee/get-employee-list
- GET /api/v1/open-apis/employee/get-employee-info

Security & API Peculiarities:
- Strict domain allowlist: PROD (https://openapi.humansoft.co.th) and UAT (https://openapi.humansoft.co.th/uat)
- `company_id` in HumanSoft responses is RAW and MUST be Base64-encoded for `get-employee-list` requests.
- `employee_code` in `get-employee-info` requests is RAW (NOT Base64).
- NEVER reads or relies on `employee_status` (marital status in HumanSoft docs).
- Fail-closed pagination: raises HumanSoftIncompleteDataError if any page fails or count < _TOTAL_RECORDS.
- Honors HTTP 429 + Retry-After header (capped retry wait, max 2 retries).
"""
import asyncio
import base64
import logging
import time
from typing import Any, Awaitable, Callable, Dict, List, Mapping, Optional

import httpx

logger = logging.getLogger("ciam.humansoft")

HUMANSOFT_ENV_URLS: Dict[str, str] = {
    "PROD": "https://openapi.humansoft.co.th",
    "UAT": "https://openapi.humansoft.co.th/uat",
}

EMPLOYEE_LIST_PATH = "/api/v1/open-apis/employee/get-employee-list"
EMPLOYEE_INFO_PATH = "/api/v1/open-apis/employee/get-employee-info"

MAX_RATE_LIMIT_RETRIES = 2
MAX_RETRY_AFTER_SECONDS = 30.0
DEFAULT_PAGE_SIZE = 100
DEFAULT_TIMEOUT_SECONDS = 15.0
DEFAULT_PAGE_DELAY_SECONDS = 0.15


class HumanSoftApiError(RuntimeError):
    """Raised when HumanSoft Open API returns an HTTP error, invalid payload, or network failure."""

    def __init__(self, message: str, status_code: Optional[int] = None, rate_limits: Optional[Dict[str, str]] = None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.rate_limits = rate_limits or {}


class HumanSoftRateLimitError(HumanSoftApiError):
    """Raised when HTTP 429 persists after retries are exhausted."""


class HumanSoftIncompleteDataError(HumanSoftApiError):
    """Raised when paginated fetch does not match _TOTAL_RECORDS or fails mid-way."""


def resolve_humansoft_base_url(environment: str) -> str:
    """Strictly resolve PROD/UAT base URL from allowlist (prevents SSRF)."""
    env_key = (environment or "PROD").strip().upper()
    if env_key not in HUMANSOFT_ENV_URLS:
        raise ValueError(f"สภาพแวดล้อม HumanSoft ไม่ถูกต้อง: '{environment}' (รองรับเฉพาะ PROD หรือ UAT)")
    return HUMANSOFT_ENV_URLS[env_key]


def encode_company_id_base64(raw_company_id: str) -> str:
    """Base64-encode a raw HumanSoft company_id for use in get-employee-list query params."""
    clean = (raw_company_id or "").strip()
    if not clean:
        return ""
    return base64.b64encode(clean.encode("utf-8")).decode("ascii")


def encode_optional_base64(raw_value: str) -> str:
    clean = (raw_value or "").strip()
    if not clean:
        return ""
    return base64.b64encode(clean.encode("utf-8")).decode("ascii")


def extract_rate_limit_headers(headers: Mapping[str, str]) -> Dict[str, str]:
    """Extract rate limit and retry headers from HumanSoft responses."""
    out: Dict[str, str] = {}
    for k, v in headers.items():
        low = k.lower()
        if (
            low.startswith("x-ratelimit")
            or low.startswith("ratelimit")
            or low == "retry-after"
            or low == "x-rate-limit-remaining"
            or low == "x-rate-limit-limit"
            or low == "x-rate-limit-reset"
        ):
            out[low] = str(v)
    return out


def _parse_retry_after(headers: Mapping[str, str], default_seconds: float = 2.0) -> float:
    raw = headers.get("retry-after") or headers.get("Retry-After")
    if not raw:
        return default_seconds
    try:
        val = float(str(raw).strip())
        if val < 0:
            return default_seconds
        return min(val, MAX_RETRY_AFTER_SECONDS)
    except ValueError:
        return default_seconds


def _extract_records_list(payload: Any) -> List[Dict[str, Any]]:
    if isinstance(payload, list):
        return [r for r in payload if isinstance(r, dict)]
    if isinstance(payload, dict):
        for key in ("employees", "items", "list", "data", "records"):
            val = payload.get(key)
            if isinstance(val, list):
                return [r for r in val if isinstance(r, dict)]
    return []


def _extract_total_records(pagination: Any) -> Optional[int]:
    if not isinstance(pagination, dict):
        return None
    for key in ("_TOTAL_RECORDS", "total_records", "total"):
        val = pagination.get(key)
        if val is not None and str(val).strip() != "":
            try:
                return int(val)
            except (TypeError, ValueError):
                continue
    return None


def _sanitize_basic_record(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Keep only basic employee fields needed by CIAM; never store employee_status or salary/PII."""
    emp_id = str(raw.get("employee_id") or "").strip()
    emp_code = str(raw.get("employee_code") or "").strip()
    company_id = str(raw.get("company_id") or "").strip()
    first_name = str(raw.get("employee_name") or raw.get("first_name") or "").strip()
    last_name = str(raw.get("employee_last_name") or raw.get("last_name") or "").strip()
    full_name = str(raw.get("full_name") or "").strip() or " ".join(p for p in (first_name, last_name) if p).strip()
    return {
        "employee_id": emp_id,
        "employee_code": emp_code,
        "company_id": company_id,
        "first_name_th": first_name or None,
        "last_name_th": last_name or None,
        "full_name_th": full_name or None,
        "begin_dt": raw.get("begin_dt"),
        "effective_dt": raw.get("effective_dt"),
        "signout_dt": raw.get("signout_dt"),
    }


class HumanSoftConnector:
    """Read-Only async HTTP client for HumanSoft Open API."""

    def __init__(
        self,
        api_key: str,
        environment: str = "PROD",
        company_id: str = "",
        identify_user_id: str = "",
        language_code: str = "TH",
        page_size: int = DEFAULT_PAGE_SIZE,
        page_delay_seconds: float = DEFAULT_PAGE_DELAY_SECONDS,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        client: Optional[httpx.AsyncClient] = None,
        sleep_fn: Optional[Callable[[float], Awaitable[Any]]] = None,
    ):
        self.api_key = (api_key or "").strip()
        if not self.api_key:
            raise ValueError("กรุณาระบุ HumanSoft API Key (Ocp-Apim-Subscription-Key)")
        self.environment = (environment or "PROD").strip().upper()
        self.base_url = resolve_humansoft_base_url(self.environment)
        self.company_id = (company_id or "").strip()
        self.identify_user_id = (identify_user_id or "").strip()
        self.language_code = "EN" if (language_code or "TH").strip().upper() == "EN" else "TH"
        self.page_size = max(10, min(200, int(page_size or DEFAULT_PAGE_SIZE)))
        self.page_delay_seconds = max(0.0, float(page_delay_seconds))
        self.timeout_seconds = max(3.0, min(60.0, float(timeout_seconds or DEFAULT_TIMEOUT_SECONDS)))
        self._external_client = client
        self._sleep_fn = sleep_fn or asyncio.sleep

    def _headers(self) -> Dict[str, str]:
        return {
            "Ocp-Apim-Subscription-Key": self.api_key,
            "Accept": "application/json",
        }

    async def _request_json(self, path: str, params: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url}{path}"
        last_rate_limits: Dict[str, str] = {}

        async def _send_with(client: httpx.AsyncClient) -> Dict[str, Any]:
            nonlocal last_rate_limits
            for attempt in range(MAX_RATE_LIMIT_RETRIES + 1):
                try:
                    resp = await client.get(url, params=params, headers=self._headers())
                except httpx.TimeoutException as exc:
                    raise HumanSoftApiError(f"HumanSoft API หมดเวลาการเชื่อมต่อ ({self.timeout_seconds}s): {exc}") from exc
                except httpx.HTTPError as exc:
                    raise HumanSoftApiError(f"ไม่สามารถเชื่อมต่อ HumanSoft API ได้: {exc}") from exc

                last_rate_limits = extract_rate_limit_headers(resp.headers)

                if resp.status_code == 429:
                    wait_sec = _parse_retry_after(resp.headers)
                    if attempt < MAX_RATE_LIMIT_RETRIES:
                        logger.warning(
                            "HumanSoft HTTP 429 on %s (attempt %d/%d) — waiting %.1fs",
                            path, attempt + 1, MAX_RATE_LIMIT_RETRIES + 1, wait_sec,
                        )
                        await self._sleep_fn(wait_sec)
                        continue
                    raise HumanSoftRateLimitError(
                        f"HumanSoft API จำกัดอัตราการเรียก (HTTP 429) เกินขีดจำกัดหลังลองใหม่ {MAX_RATE_LIMIT_RETRIES} ครั้ง",
                        status_code=429,
                        rate_limits=last_rate_limits,
                    )

                if resp.status_code in (401, 403):
                    raise HumanSoftApiError(
                        f"HumanSoft ปฏิเสธการเข้าถึง (HTTP {resp.status_code}) — ตรวจสอบ API Key และสิทธิ์ employee:read:basic",
                        status_code=resp.status_code,
                        rate_limits=last_rate_limits,
                    )

                if resp.status_code != 200:
                    snippet = (resp.text or "")[:200]
                    raise HumanSoftApiError(
                        f"HumanSoft API ตอบกลับ HTTP {resp.status_code}: {snippet}",
                        status_code=resp.status_code,
                        rate_limits=last_rate_limits,
                    )

                try:
                    data = resp.json()
                except ValueError as exc:
                    raise HumanSoftApiError(
                        "HumanSoft API ส่งข้อมูลไม่ใช่ JSON ที่ถูกต้อง",
                        status_code=resp.status_code,
                        rate_limits=last_rate_limits,
                    ) from exc

                if not isinstance(data, dict):
                    raise HumanSoftApiError(
                        "โครงสร้างข้อมูล HumanSoft API ไม่ตรงตามมาตรฐาน (expected JSON object)",
                        status_code=resp.status_code,
                        rate_limits=last_rate_limits,
                    )

                api_code = data.get("code")
                if api_code is not None:
                    try:
                        api_code_int = int(api_code)
                    except (TypeError, ValueError):
                        api_code_int = 200
                    if api_code_int != 200:
                        msg = str(data.get("message") or data.get("msg") or f"code={api_code}")
                        raise HumanSoftApiError(
                            f"HumanSoft API ส่งสถานะผิดพลาด ({api_code_int}): {msg}",
                            status_code=api_code_int,
                            rate_limits=last_rate_limits,
                        )

                return {"data": data, "rate_limits": last_rate_limits}

            raise HumanSoftRateLimitError("HumanSoft API HTTP 429", status_code=429, rate_limits=last_rate_limits)

        if self._external_client is not None:
            return await _send_with(self._external_client)

        async with httpx.AsyncClient(timeout=self.timeout_seconds, follow_redirects=False) as client:
            return await _send_with(client)

    async def get_employee_list(
        self,
        sys_del_flag: str,
        page: int = 1,
        number_per_page: Optional[int] = None,
        keyword: Optional[str] = None,
        include_company_id: bool = True,
    ) -> Dict[str, Any]:
        flag = (sys_del_flag or "N").strip().upper()
        if flag not in {"N", "Y", "A"}:
            raise ValueError(f"sys_del_flag ต้องเป็น N, Y หรือ A เท่านั้น (ได้รับ '{sys_del_flag}')")

        per_page = max(1, min(200, int(number_per_page or self.page_size)))
        params: Dict[str, Any] = {
            "sys_del_flag": flag,
            "_PAGE": max(1, int(page)),
            "_NUMBER_PER_PAGE": per_page,
            "sort_by": "employee_code",
            "sort_order": "ASC",
        }
        if include_company_id and self.company_id:
            params["company_id"] = encode_company_id_base64(self.company_id)
        if keyword and keyword.strip():
            params["keyword"] = keyword.strip()

        res = await self._request_json(EMPLOYEE_LIST_PATH, params)
        data = res["data"]
        raw_records = _extract_records_list(data.get("payload"))
        pagination = data.get("_PAGINATION") if isinstance(data.get("_PAGINATION"), dict) else {}
        return {
            "records": [_sanitize_basic_record(r) for r in raw_records],
            "pagination": pagination,
            "rate_limits": res["rate_limits"],
        }

    async def fetch_all_employees(self, sys_del_flag: str) -> Dict[str, Any]:
        """
        Fetch ALL pages for sys_del_flag ('N' or 'Y').
        Fail-closed: raises HumanSoftIncompleteDataError if pagination fails or collected < _TOTAL_RECORDS.
        """
        flag = (sys_del_flag or "N").strip().upper()
        if flag not in {"N", "Y"}:
            raise ValueError("fetch_all_employees รองรับเฉพาะ sys_del_flag='N' หรือ 'Y'")

        all_records: List[Dict[str, Any]] = []
        seen_record_keys = set()
        page = 1
        expected_total: Optional[int] = None
        last_rate_limits: Dict[str, str] = {}
        max_pages = 500

        while page <= max_pages:
            try:
                page_res = await self.get_employee_list(
                    sys_del_flag=flag,
                    page=page,
                    number_per_page=self.page_size,
                    include_company_id=bool(self.company_id),
                )
            except (HumanSoftRateLimitError, HumanSoftApiError):
                raise
            except Exception as exc:
                raise HumanSoftIncompleteDataError(
                    f"ดึงข้อมูล sys_del_flag={flag} หน้าที่ {page} ล้มเหลว: {exc}"
                ) from exc

            last_rate_limits = page_res.get("rate_limits") or last_rate_limits
            batch = page_res.get("records") or []
            pagination = page_res.get("pagination") or {}
            page_total = _extract_total_records(pagination)
            if page_total is not None and expected_total is None:
                expected_total = page_total

            added_in_page = 0
            for rec in batch:
                rkey = (
                    (rec.get("company_id") or "").strip().upper(),
                    (rec.get("employee_id") or "").strip().upper(),
                    (rec.get("employee_code") or "").strip().upper(),
                )
                if any(rkey) and rkey in seen_record_keys:
                    continue
                if any(rkey):
                    seen_record_keys.add(rkey)
                all_records.append(rec)
                added_in_page += 1

            if expected_total is not None:
                if len(all_records) >= expected_total:
                    break
                if not batch or added_in_page == 0:
                    raise HumanSoftIncompleteDataError(
                        f"ข้อมูล sys_del_flag={flag} ไม่ครบตาม _TOTAL_RECORDS "
                        f"(ได้รับ {len(all_records)} จาก {expected_total} รายการ ที่หน้า {page})"
                    )
            else:
                if len(batch) < self.page_size or added_in_page == 0:
                    break

            page += 1
            if self.page_delay_seconds > 0:
                await self._sleep_fn(self.page_delay_seconds)

        if expected_total is not None and len(all_records) < expected_total:
            raise HumanSoftIncompleteDataError(
                f"ข้อมูล sys_del_flag={flag} ไม่ครบถ้วน (ได้รับ {len(all_records)} จาก {expected_total} รายการ)"
            )

        return {
            "records": all_records,
            "total_records": expected_total if expected_total is not None else len(all_records),
            "pages_fetched": page,
            "rate_limits": last_rate_limits,
        }

    async def get_employee_info(self, employee_code: str) -> Dict[str, Any]:
        """
        Fetch individual employee dates (`effective_dt`, `begin_dt`, `signout_dt`).
        NOTE: `employee_code` is RAW (NOT Base64). `employee_status` is intentionally ignored.
        """
        code = (employee_code or "").strip()
        if not code:
            raise ValueError("employee_code ต้องไม่ว่างเปล่า")

        params: Dict[str, Any] = {
            "employee_code": code,
            "language_code": self.language_code,
        }
        if self.identify_user_id:
            params["identify_user_id"] = encode_optional_base64(self.identify_user_id)

        res = await self._request_json(EMPLOYEE_INFO_PATH, params)
        payload = res["data"].get("payload")
        profile: Dict[str, Any] = {}
        if isinstance(payload, dict):
            if isinstance(payload.get("profile"), dict):
                profile = payload["profile"]
            else:
                profile = payload

        return {
            "employee_id": str(profile.get("employee_id") or "").strip(),
            "employee_code": str(profile.get("employee_code") or code).strip(),
            "company_id": str(profile.get("company_id") or "").strip(),
            "effective_dt": profile.get("effective_dt"),
            "begin_dt": profile.get("begin_dt"),
            "signout_dt": profile.get("signout_dt"),
            "rate_limits": res["rate_limits"],
        }

    async def test_connection(self, keyword: Optional[str] = None) -> Dict[str, Any]:
        """Lightweight read-only connectivity check and raw Company ID discovery."""
        started = time.perf_counter()
        res = await self.get_employee_list(
            sys_del_flag="N",
            page=1,
            number_per_page=10,
            keyword=keyword,
            include_company_id=bool(self.company_id),
        )
        latency_ms = int((time.perf_counter() - started) * 1000)
        records = res.get("records") or []
        pagination = res.get("pagination") or {}
        total_records = _extract_total_records(pagination)

        seen_companies: Dict[str, str] = {}
        samples: List[Dict[str, Any]] = []
        for rec in records:
            cid = (rec.get("company_id") or "").strip()
            if cid and cid not in seen_companies:
                seen_companies[cid] = encode_company_id_base64(cid)
            if len(samples) < 5:
                samples.append({
                    "employee_id": rec.get("employee_id"),
                    "employee_code": rec.get("employee_code"),
                    "full_name_th": rec.get("full_name_th"),
                    "company_id": cid or None,
                    "begin_dt": rec.get("begin_dt"),
                })

        return {
            "success": True,
            "environment": self.environment,
            "base_url": self.base_url,
            "latency_ms": latency_ms,
            "total_records": total_records if total_records is not None else len(records),
            "sample_count": len(records),
            "discovered_companies": [
                {"company_id": cid, "company_id_base64": b64}
                for cid, b64 in seen_companies.items()
            ],
            "samples": samples,
            "rate_limits": res.get("rate_limits") or {},
            "message": f"เชื่อมต่อ HumanSoft Open API ({self.environment}) สำเร็จ ({latency_ms} ms)",
        }
