import pytest
from app.connectors.base import ConnectorHealth, ConnectorResult
from app.connectors.rest_api import RestApiConnector
from app.connectors.sap_b1 import SapB1Connector
from app.initial_data import init_db


@pytest.fixture(scope="session", autouse=True)
def setup_test_database():
    """Ensure database schema and initial seed data are populated before tests run."""
    init_db()


@pytest.fixture(autouse=True)
def _block_external_spoke_network_calls(monkeypatch):
    """Prevent local pytest runs from sending real HTTP requests to production Spoke apps."""
    orig_set_account_status = RestApiConnector.set_account_status
    orig_provision_account = RestApiConnector.provision_account
    orig_sync_inventory = RestApiConnector.sync_inventory
    orig_health_check = RestApiConnector.health_check
    orig_sap_health_check = SapB1Connector.health_check

    def _is_external_http(connector: RestApiConnector) -> bool:
        base_url = (getattr(connector, "base_url", "") or "").strip().lower()
        return base_url.startswith("http://") or base_url.startswith("https://")

    async def _mock_set_account_status(
        self: RestApiConnector,
        username: str,
        is_active: bool,
        reason: str,
        updated_by: str = "Central-IAM-Service",
    ) -> ConnectorResult:
        if not _is_external_http(self):
            return await orig_set_account_status(self, username, is_active, reason, updated_by)
        return ConnectorResult(
            success=True,
            status_code=200,
            execution_mode="TEST_MOCK",
            message=f"Simulated HTTP status update for {username} in {self.app_code}",
            execution_time_ms=1,
            details={"mocked": True, "username": username, "is_active": is_active, "reason": reason},
        )

    async def _mock_provision_account(self: RestApiConnector, account_data: dict) -> ConnectorResult:
        if not _is_external_http(self):
            return await orig_provision_account(self, account_data)
        return ConnectorResult(
            success=True,
            status_code=200,
            execution_mode="TEST_MOCK",
            message=f"Simulated HTTP provision for {account_data.get('username')} in {self.app_code}",
            execution_time_ms=1,
            details={"mocked": True, "username": account_data.get("username")},
        )

    async def _mock_sync_inventory(
        self: RestApiConnector,
        status: str = "all",
        department: str | None = None,
        search: str | None = None,
    ) -> dict:
        if not _is_external_http(self):
            return await orig_sync_inventory(self, status=status, department=department, search=search)
        return {"app_code": self.app_code, "total": 0, "accounts": [], "mocked": True}

    async def _mock_health_check(self: RestApiConnector) -> ConnectorHealth:
        if not _is_external_http(self):
            return await orig_health_check(self)
        return ConnectorHealth(
            is_online=True,
            latency_ms=1,
            message=f"Simulated online ({self.app_code})",
            spoke_sso_active=True,
        )

    async def _mock_sap_health_check(self: SapB1Connector) -> ConnectorHealth:
        base_url = (getattr(self, "base_url", "") or "").strip().lower()
        if not (base_url.startswith("http://") or base_url.startswith("https://")):
            return await orig_sap_health_check(self)
        return ConnectorHealth(
            is_online=True,
            latency_ms=1,
            message=f"Simulated SAP B1 online ({self.app_code})",
        )

    monkeypatch.setattr(RestApiConnector, "set_account_status", _mock_set_account_status)
    monkeypatch.setattr(RestApiConnector, "provision_account", _mock_provision_account)
    monkeypatch.setattr(RestApiConnector, "sync_inventory", _mock_sync_inventory)
    monkeypatch.setattr(RestApiConnector, "health_check", _mock_health_check)
    monkeypatch.setattr(SapB1Connector, "health_check", _mock_sap_health_check)

    async def _mock_post_web_push_http(endpoint: str, body: bytes, headers: dict):
        return 201, "Simulated Web Push Created"

    monkeypatch.setattr(
        "app.services.web_push_service._post_web_push_http",
        _mock_post_web_push_http,
    )
