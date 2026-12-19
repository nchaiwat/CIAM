from urllib.parse import urlparse
from typing import Optional
from sqlalchemy.orm import object_session
from app.models.application import ConnectedApplication
from app.connectors.base import BaseConnector
from app.connectors.rest_api import RestApiConnector
from app.connectors.sap_b1 import SapB1Connector
from app.connectors.ad_proxy import AdProxyConnector, build_ad_proxy_connector, get_ad_gateway_candidates
from app.connectors.rpa.mock_legacy import MockLegacyErpRpaAdapter
from app.connectors.m365_graph import M365GraphConnector
from app.connectors.sso_only import SsoOnlyConnector
import ipaddress

from app.core.config import settings


def _resolve_origin_ip(candidate: str | None) -> str:
    """Return candidate only if it is a valid IPv4/IPv6 address, otherwise CIAM's server origin IP."""
    default_ip = getattr(settings, "AD_ORIGIN_IP", "157.173.219.153") or "157.173.219.153"
    cleaned = (candidate or "").strip()
    if not cleaned:
        return default_ip
    try:
        ipaddress.ip_address(cleaned)
        return cleaned
    except ValueError:
        return default_ip

def get_connector_for_app(app: ConnectedApplication) -> BaseConnector:
    """Instantiate appropriate connector based on application connector_type and code."""
    c_type = (app.connector_type or "").upper()
    
    if c_type in ["M365", "MICROSOFT_365", "GRAPH_API"] or app.app_code.lower() in ["m365", "o365", "microsoft_365"]:
        return M365GraphConnector(
            tenant_id=app.sap_company_db,
            client_id=app.client_id,
            client_secret=app.client_secret or app.api_key,
            app_code=app.app_code,
            base_url=app.base_url or "https://graph.microsoft.com"
        )
    elif c_type in ["SAP_B1", "SAP_SERVICE_LAYER"] or app.app_code.lower() in ["sap_b1", "sap"]:
        return SapB1Connector(
            base_url=app.base_url or "",
            api_key=app.api_key or "",
            company_db=app.sap_company_db or "",
            sap_username=app.sap_username or "",
            sap_password=app.sap_password or "",
            app_code=app.app_code
        )
    elif c_type in ["AD_PROXY", "AD_GATEWAY"] or app.app_code.lower() == "ad":
        db_session = object_session(app)
        if db_session:
            return build_ad_proxy_connector(db_session, primary_override=app.base_url)
        return AdProxyConnector(
            base_url=app.base_url,
            api_key=app.api_key or "mgmt_ciam_key_9a88b1c0d2e3f4a5",
            secret_key=app.client_secret or "aa0a27f191208cbe6543c88636d18ff40b9bea422dfc51d426bf920ca54c1823",
            allow_status_patch=bool(getattr(app, "ad_allow_status_patch", False)),
            origin_ip=app.sap_company_db or getattr(settings, "AD_ORIGIN_IP", "157.173.219.153"),
        )
    elif c_type in ["SSO_ONLY", "SSO_CLIENT", "CLIENT_MODE", "ON_PREM_SSO"]:
        return SsoOnlyConnector(
            app_code=app.app_code,
            app_name=app.app_name,
            base_url=app.base_url
        )
    elif c_type in ["PFSENSE", "PFSENSE_REST", "FIREWALL"] or "pfsense" in app.app_code.lower():
        from app.connectors.pfsense import PfSenseConnector
        default_url = "http://172.18.0.1:3100/api/v1/pfsense/ho" if "ho" in app.app_code.lower() else "http://172.18.0.1:3100/api/v1/pfsense/fac"
        resolved_base = (app.base_url or default_url).rstrip("/")
        fallback_base_urls: list[str] = []
        db_session = object_session(app)
        if db_session and "/api/v1/pfsense" in resolved_base.lower():
            parsed = urlparse(resolved_base)
            path_part = parsed.path or ""
            for gw_url in get_ad_gateway_candidates(db_session):
                gw_clean = gw_url.rstrip("/")
                candidate_url = f"{gw_clean}{path_part}".rstrip("/")
                if candidate_url != resolved_base and candidate_url not in fallback_base_urls:
                    fallback_base_urls.append(candidate_url)
        return PfSenseConnector(
            app_code=app.app_code,
            base_url=resolved_base,
            api_key=app.api_key or "mgmt_ciam_key_9a88b1c0d2e3f4a5",
            origin_ip=app.sap_company_db or getattr(settings, "AD_ORIGIN_IP", "157.173.219.153"),
            fallback_base_urls=fallback_base_urls,
        )
    elif c_type == "RPA_WORKER":
        if app.rpa_adapter_name == "mock_legacy_erp":
            return MockLegacyErpRpaAdapter()
        return MockLegacyErpRpaAdapter()
    else:
        # Default is standard Spec-compliant REST API
        return RestApiConnector(
            app_code=app.app_code,
            base_url=app.base_url or "",
            api_key=app.api_key or "",
            origin_ip=_resolve_origin_ip(app.sap_company_db)
        )

