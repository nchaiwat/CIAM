from unittest.mock import AsyncMock, patch
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func

from app.connectors.ad_proxy import AdProxyConnector
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.main import app
from app.models.application import ConnectedApplication, SpokePendingCommand
from app.models.audit import IamAuditLog
from app.models.identity import MasterIdentity
from app.models.mapping import AppAccountMapping
from app.models.user import AdminUser
from app.services.scheduler import (
    AdMassDisableBlockedError,
    execute_sync_all,
    persist_spoke_inventory,
    sync_single_application,
)

client = TestClient(app)


def _get_admin_headers() -> dict:
    res = client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_ad_proxy_normalize_handles_null_and_uac_correctly():
    """Enabled=None / is_active=None must NOT coerce to False; userAccountControl bit 2 works as fallback."""
    connector = AdProxyConnector()
    res = connector._normalize_ad_users([
        {"sAMAccountName": "null_user.a", "DisplayName": "Null User", "Enabled": None},
        {"sAMAccountName": "uac_active.b", "DisplayName": "UAC Active", "Enabled": None, "userAccountControl": 512},
        {"sAMAccountName": "uac_disabled.c", "DisplayName": "UAC Disabled", "Enabled": None, "userAccountControl": 514},
        {"sAMAccountName": "str_false.d", "DisplayName": "Str False", "is_active": "false"},
        {"sAMAccountName": "str_true.e", "DisplayName": "Str True", "Enabled": "true"},
    ])
    by_user = {acc["username"]: acc for acc in res["accounts"]}

    assert by_user["null_user.a"]["is_active"] is True
    assert by_user["null_user.a"]["status_unknown"] is True

    assert by_user["uac_active.b"]["is_active"] is True
    assert by_user["uac_active.b"]["status_unknown"] is False

    assert by_user["uac_disabled.c"]["is_active"] is False
    assert by_user["uac_disabled.c"]["status_unknown"] is False

    assert by_user["str_false.d"]["is_active"] is False
    assert by_user["str_true.e"]["is_active"] is True


def test_ad_mass_disable_circuit_breaker_blocks_wipe_and_logs_audit():
    """If an AD payload tries to disable >=30% (>=15) of active AD users, CIAM blocks DB overwrite."""
    db = SessionLocal()
    seeded_usernames = [f"guardtest{i}.x" for i in range(16)]
    spoke_code = "guard_test_spoke"
    try:
        ad_app = db.query(ConnectedApplication).filter(ConnectedApplication.app_code == "ad").first()
        assert ad_app is not None

        spoke = db.query(ConnectedApplication).filter(ConnectedApplication.app_code == spoke_code).first()
        if not spoke:
            spoke = ConnectedApplication(
                app_code=spoke_code,
                app_name="Guard Test Spoke",
                connector_type="REST_API",
                base_url="https://guard-spoke.example.local",
                is_active=True,
            )
            db.add(spoke)
            db.flush()

        for uname in seeded_usernames:
            ident = db.query(MasterIdentity).filter(MasterIdentity.username == uname).first()
            if not ident:
                ident = MasterIdentity(
                    username=uname,
                    full_name=f"Guard Test {uname}",
                    department="IT",
                    is_active_in_ad=True,
                )
                db.add(ident)
                db.flush()
            else:
                ident.is_active_in_ad = True

            if not db.query(AppAccountMapping).filter(
                AppAccountMapping.application_id == spoke.id,
                AppAccountMapping.identity_id == ident.id,
            ).first():
                db.add(AppAccountMapping(
                    identity_id=ident.id,
                    application_id=spoke.id,
                    app_username=uname,
                    is_active_in_app=True,
                    last_sync_status="IN_SYNC",
                ))

        linked_admin = db.query(AdminUser).filter(AdminUser.username == seeded_usernames[0]).first()
        if not linked_admin:
            linked_admin = AdminUser(
                username=seeded_usernames[0],
                hashed_password=hash_password("TestPass!2026"),
                full_name="Guard Admin",
                role="PORTAL_USER",
                is_active=True,
            )
            db.add(linked_admin)
        else:
            linked_admin.is_active = True
        db.commit()

        # Build payload marking all currently active AD identities as disabled
        all_active = [
            u for (u,) in db.query(MasterIdentity.username).filter(MasterIdentity.is_active_in_ad == True).all()
        ]
        bad_payload = [
            {"username": u, "full_name": u, "department": "IT", "is_active": False}
            for u in all_active
        ]

        with pytest.raises(AdMassDisableBlockedError):
            persist_spoke_inventory(
                ad_app,
                bad_payload,
                db,
                actor_username="Auto-Scheduler-04:00",
                client_ip="127.0.0.1 (SYSTEM)",
            )

        db.expire_all()
        # All 12 seeded identities, linked AdminUser, and Spoke mappings must remain intact
        for uname in seeded_usernames:
            row = db.query(MasterIdentity).filter(MasterIdentity.username == uname).first()
            assert row is not None and row.is_active_in_ad is True
        admin_after = db.query(AdminUser).filter(AdminUser.username == seeded_usernames[0]).first()
        assert admin_after is not None and admin_after.is_active is True
        for m in db.query(AppAccountMapping).filter(AppAccountMapping.application_id == spoke.id).all():
            assert m.last_sync_status == "IN_SYNC"

        guard_log = (
            db.query(IamAuditLog)
            .filter(IamAuditLog.action_type == "AD_SYNC_MASS_DISABLE_BLOCKED")
            .order_by(IamAuditLog.id.desc())
            .first()
        )
        assert guard_log is not None
        assert guard_log.status == "FAILED"

        # Also verify manual POST /api/v1/applications/{ad_id}/sync returns HTTP 409 when triggered
        headers = _get_admin_headers()
        with patch("app.connectors.ad_proxy.AdProxyConnector.sync_inventory", new_callable=AsyncMock) as mock_ad:
            mock_ad.return_value = {"accounts": bad_payload, "total_accounts": len(bad_payload)}
            sync_res = client.post(f"/api/v1/applications/{ad_app.id}/sync", headers=headers)
            assert sync_res.status_code == 409
            assert "Safety Guard" in sync_res.json()["detail"]
    finally:
        for uname in seeded_usernames:
            adm = db.query(AdminUser).filter(AdminUser.username == uname).first()
            if adm:
                db.delete(adm)
            ident = db.query(MasterIdentity).filter(MasterIdentity.username == uname).first()
            if ident:
                db.delete(ident)
        sp = db.query(ConnectedApplication).filter(ConnectedApplication.app_code == spoke_code).first()
        if sp:
            db.delete(sp)
        db.commit()
        db.close()


def test_ad_sync_recalculates_discrepancies_and_recovers_admin_user():
    """Single AD disable updates Discrepancy & AdminUser; AD re-enable immediately restores both."""
    db = SessionLocal()
    uname = "adrecover.t"
    spoke_code = "recover_test_spoke"
    try:
        ad_app = db.query(ConnectedApplication).filter(ConnectedApplication.app_code == "ad").first()
        assert ad_app is not None

        spoke = ConnectedApplication(
            app_code=spoke_code,
            app_name="Recover Test Spoke",
            connector_type="REST_API",
            base_url="https://recover-spoke.example.local",
            is_active=True,
        )
        db.add(spoke)
        db.flush()

        ident = MasterIdentity(
            username=uname,
            full_name="Recover Test",
            department="IT",
            is_active_in_ad=True,
        )
        db.add(ident)
        db.flush()

        mapping = AppAccountMapping(
            identity_id=ident.id,
            application_id=spoke.id,
            app_username=uname,
            is_active_in_app=True,
            last_sync_status="IN_SYNC",
        )
        db.add(mapping)

        adm = AdminUser(
            username=uname,
            hashed_password=hash_password("TestPass!2026"),
            full_name="Recover Admin",
            role="PORTAL_USER",
            is_active=True,
        )
        db.add(adm)
        db.commit()

        # Keep existing active AD users active, disable only 1 user (below mass-disable threshold)
        other_active = [
            u for (u,) in db.query(MasterIdentity.username).filter(MasterIdentity.is_active_in_ad == True).all()
            if u and u.lower() != uname
        ]
        disable_one_payload = [
            {"username": u, "full_name": u, "department": "IT", "is_active": True}
            for u in other_active
        ] + [{"username": uname, "full_name": "Recover Test", "department": "IT", "is_active": False}]

        persist_spoke_inventory(ad_app, disable_one_payload, db, actor_username="Test-Runner")
        db.expire_all()

        ident_after_off = db.query(MasterIdentity).filter(MasterIdentity.username == uname).first()
        adm_after_off = db.query(AdminUser).filter(AdminUser.username == uname).first()
        map_after_off = db.query(AppAccountMapping).filter(AppAccountMapping.application_id == spoke.id).first()
        assert ident_after_off.is_active_in_ad is False
        assert adm_after_off.is_active is False
        assert map_after_off.last_sync_status == "DISCREPANCY"

        # Now AD reports user active again -> both AdminUser and Spoke mapping recover immediately
        enable_payload = [
            {"username": u, "full_name": u, "department": "IT", "is_active": True}
            for u in other_active
        ] + [{"username": uname, "full_name": "Recover Test", "department": "IT", "is_active": True}]

        persist_spoke_inventory(ad_app, enable_payload, db, actor_username="Test-Runner")
        db.expire_all()

        ident_after_on = db.query(MasterIdentity).filter(MasterIdentity.username == uname).first()
        adm_after_on = db.query(AdminUser).filter(AdminUser.username == uname).first()
        map_after_on = db.query(AppAccountMapping).filter(AppAccountMapping.application_id == spoke.id).first()
        assert ident_after_on.is_active_in_ad is True
        assert adm_after_on.is_active is True
        assert map_after_on.last_sync_status == "IN_SYNC"
    finally:
        adm = db.query(AdminUser).filter(AdminUser.username == uname).first()
        if adm:
            db.delete(adm)
        ident = db.query(MasterIdentity).filter(MasterIdentity.username == uname).first()
        if ident:
            db.delete(ident)
        sp = db.query(ConnectedApplication).filter(ConnectedApplication.app_code == spoke_code).first()
        if sp:
            db.delete(sp)
        db.commit()
        db.close()


@pytest.mark.anyio
async def test_execute_sync_all_orders_ad_first_and_unifies_mode_c():
    """04:00 execute_sync_all runs AD first, M365 second, and uses sync_single_application for Mode C."""
    db = SessionLocal()
    mode_c_code = "unified_mode_c_test"
    call_order = []
    try:
        mode_c = ConnectedApplication(
            app_code=mode_c_code,
            app_name="Unified Mode C Test",
            connector_type="SSO_ONLY",
            is_active=True,
        )
        db.add(mode_c)
        db.commit()

        real_sync = sync_single_application

        async def _fake_sync(app, session, actor_username="System-Scheduler", client_ip="127.0.0.1 (SYSTEM)", allow_mass_disable=False):
            call_order.append(app.app_code.lower())
            if app.app_code == mode_c_code:
                return await real_sync(app, session, actor_username=actor_username, client_ip=client_ip)
            return {"success": True, "accounts_synced": 0, "spoke_framework_version": None}

        with patch("app.services.scheduler.sync_single_application", side_effect=_fake_sync):
            res = await execute_sync_all(db, actor_username="Auto-Scheduler-04:00")
            assert res["success"] is True

        assert call_order[0] == "ad"
        if "m365" in call_order:
            assert call_order.index("m365") == 1
        assert mode_c_code in call_order

        pending = (
            db.query(SpokePendingCommand)
            .filter(
                SpokePendingCommand.app_code == mode_c_code,
                SpokePendingCommand.action == "REQUEST_FULL_SYNC",
                SpokePendingCommand.status == "PENDING",
            )
            .first()
        )
        assert pending is not None
    finally:
        for cmd in db.query(SpokePendingCommand).filter(SpokePendingCommand.app_code == mode_c_code).all():
            db.delete(cmd)
        mc = db.query(ConnectedApplication).filter(ConnectedApplication.app_code == mode_c_code).first()
        if mc:
            db.delete(mc)
        db.commit()
        db.close()


def test_multi_account_same_identity_in_same_spoke_does_not_flap():
    """
    Two accounts in the same Spoke (e.g. Tanasit.C disabled + Tanasit.Ch active in SAP B1)
    sharing email/full_name under the same MasterIdentity must remain separate rows and
    never overwrite each other's status across repeated sync runs.
    """
    from sqlalchemy import func
    from app.models.audit import IamAuditLog

    db = SessionLocal()
    uname_main = "tanasit.ch"
    uname_old = "tanasit.c"
    app_code = "sap_b1_flap_test"
    try:
        db.query(IamAuditLog).filter(IamAuditLog.affected_app_code == app_code).delete(synchronize_session=False)
        old_app = db.query(ConnectedApplication).filter(ConnectedApplication.app_code == app_code).first()
        if old_app:
            db.query(AppAccountMapping).filter(AppAccountMapping.application_id == old_app.id).delete(synchronize_session=False)
            db.delete(old_app)
        old_ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == uname_main).first()
        if old_ident:
            db.delete(old_ident)
        db.commit()

        ident = MasterIdentity(
            username="Tanasit.Ch",
            full_name="Tanasit Chai",
            email="tanasit.flap.test@windowasia.com",
            department="Sales",
            is_active_in_ad=True,
        )
        sap_app = ConnectedApplication(
            app_code=app_code,
            app_name="SAP B1 Flap Test",
            connector_type="SAP_B1",
            is_active=True,
            sso_enabled=False,
        )
        db.add_all([ident, sap_app])
        db.commit()
        db.refresh(ident)
        db.refresh(sap_app)

        sap_payload = [
            {
                "username": "Tanasit.C",
                "full_name": "Tanasit Chai",
                "email": "tanasit.flap.test@windowasia.com",
                "is_active": False,
            },
            {
                "username": "Tanasit.Ch",
                "full_name": "Tanasit Chai",
                "email": "tanasit.flap.test@windowasia.com",
                "is_active": True,
            },
        ]

        # Run inventory sync twice (simulating 2 consecutive 04:00 runs)
        persist_spoke_inventory(sap_app, sap_payload, db, actor_username="Test-Sync-1")
        db.commit()
        persist_spoke_inventory(sap_app, sap_payload, db, actor_username="Test-Sync-2")
        db.commit()
        db.expire_all()

        mappings = (
            db.query(AppAccountMapping)
            .filter(AppAccountMapping.application_id == sap_app.id)
            .order_by(AppAccountMapping.app_username.asc())
            .all()
        )
        assert len(mappings) == 2
        by_uname = {m.app_username.lower(): m for m in mappings}
        assert by_uname[uname_old].is_active_in_app is False
        assert by_uname[uname_main].is_active_in_app is True

        flap_logs = (
            db.query(IamAuditLog)
            .filter(
                IamAuditLog.affected_app_code == app_code,
                IamAuditLog.action_type == "SPOKE_STATUS_CHANGED",
            )
            .all()
        )
        assert len(flap_logs) == 0
    finally:
        db.rollback()
        db.query(IamAuditLog).filter(IamAuditLog.affected_app_code == app_code).delete(synchronize_session=False)
        old_app = db.query(ConnectedApplication).filter(ConnectedApplication.app_code == app_code).first()
        if old_app:
            db.query(AppAccountMapping).filter(AppAccountMapping.application_id == old_app.id).delete(synchronize_session=False)
            db.delete(old_app)
        old_ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == uname_main).first()
        if old_ident:
            db.delete(old_ident)
        db.commit()
        db.close()


@pytest.mark.anyio
async def test_execute_sync_all_creates_and_persists_last_run_date():
    """Verify execute_sync_all creates sync_schedule if missing and persists last_run_date so 04:00 runs once."""
    from app.models.setting import SystemSetting
    from app.services.scheduler import get_current_bangkok_time
    from sqlalchemy.orm.attributes import flag_modified

    db = SessionLocal()
    prev_val = None
    try:
        existing = db.query(SystemSetting).filter_by(setting_key="sync_schedule").first()
        if existing:
            prev_val = dict(existing.setting_value) if isinstance(existing.setting_value, dict) else None
            db.delete(existing)
            db.commit()

        async def _noop_sync(app, session, actor_username="System-Scheduler", client_ip="127.0.0.1 (SYSTEM)", allow_mass_disable=False):
            return {"success": True, "accounts_synced": 0, "spoke_framework_version": None}

        with patch("app.services.scheduler.sync_single_application", side_effect=_noop_sync):
            res = await execute_sync_all(db, actor_username="Auto-Scheduler-04:00")
            assert res["success"] is True

        db.expire_all()
        saved = db.query(SystemSetting).filter_by(setting_key="sync_schedule").first()
        assert saved is not None
        assert saved.setting_value.get("last_run_date") == get_current_bangkok_time().strftime("%Y-%m-%d")
    finally:
        db.rollback()
        cur = db.query(SystemSetting).filter_by(setting_key="sync_schedule").first()
        if prev_val is not None:
            if cur:
                cur.setting_value = prev_val
                flag_modified(cur, "setting_value")
            else:
                db.add(SystemSetting(setting_key="sync_schedule", setting_value=prev_val))
        elif cur:
            db.delete(cur)
        db.commit()
        db.close()


def test_disabled_spoke_discovery_no_audit_log_and_detail_shows_all_multi_accounts():
    """
    1. persist_spoke_inventory skips SPOKE_ACCOUNT_DISCOVERED for disabled accounts.
    2. GET /api/v1/directory/users/{id} returns all multi-account mappings while /users deduplicates.
    """
    db = SessionLocal()
    app_code = "sap_b1_disc_test"
    uname_main = "ois.test"
    uname_old = "oisa.test"
    # Pre-clean any leftover state from interrupted test runs
    old_app = db.query(ConnectedApplication).filter(ConnectedApplication.app_code == app_code).first()
    if old_app:
        db.query(AppAccountMapping).filter(AppAccountMapping.application_id == old_app.id).delete(synchronize_session=False)
        db.delete(old_app)
    for u in (uname_main, uname_old, "existing_seed_u"):
        old_ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == u).first()
        if old_ident:
            db.query(AppAccountMapping).filter(AppAccountMapping.identity_id == old_ident.id).delete(synchronize_session=False)
            db.delete(old_ident)
    db.query(IamAuditLog).filter(IamAuditLog.affected_app_code == app_code).delete(synchronize_session=False)
    db.commit()

    try:
        sap_app = ConnectedApplication(
            app_code=app_code,
            app_name="SAP B1 Disc Test",
            connector_type="SAP_B1",
            base_url="https://sapb1-disc.example.local",
            is_active=True,
            sso_enabled=False,
        )
        db.add(sap_app)
        db.flush()

        ident = MasterIdentity(
            username=uname_main,
            full_name="Oi Disc Test",
            email="ois.test@windowasia.com",
            is_active_in_ad=False,
        )
        seed_ident = MasterIdentity(
            username="existing_seed_u",
            full_name="Existing Seed",
            is_active_in_ad=False,
        )
        db.add_all([ident, seed_ident])
        db.flush()

        # Seed one existing mapping on seed_ident so had_existing_app_mappings == True
        db.add(AppAccountMapping(
            identity_id=seed_ident.id,
            application_id=sap_app.id,
            app_username="existing_seed_u",
            is_active_in_app=True,
            status_origin="SPOKE_APP",
            last_sync_status="IN_SYNC",
        ))
        db.commit()

        payload = [
            {
                "username": "existing_seed_u",
                "full_name": "Existing Seed",
                "is_active": True,
            },
            {
                "username": uname_old,
                "full_name": "Oi Disc Test",
                "email": "ois.test@windowasia.com",
                "is_active": False,
            },
            {
                "username": uname_main,
                "full_name": "Oi Disc Test",
                "email": "ois.test@windowasia.com",
                "is_active": True,
            },
        ]
        persist_spoke_inventory(sap_app, payload, db, actor_username="Test-Disc")
        db.commit()

        disc_logs = (
            db.query(IamAuditLog)
            .filter(
                IamAuditLog.affected_app_code == app_code,
                IamAuditLog.action_type == "SPOKE_ACCOUNT_DISCOVERED",
            )
            .all()
        )
        disc_targets = {l.target_username.lower() for l in disc_logs}
        assert uname_main in disc_targets
        assert uname_old not in disc_targets

        headers = _get_admin_headers()
        list_res = client.get(f"/api/v1/directory/users?search={uname_main}", headers=headers)
        assert list_res.status_code == 200
        list_items = [u for u in list_res.json() if u["id"] == ident.id]
        assert len(list_items) == 1
        list_sap_apps = [a for a in list_items[0]["connected_apps"] if a["app_code"] == app_code]
        assert len(list_sap_apps) == 1

        detail_res = client.get(f"/api/v1/directory/users/{ident.id}", headers=headers)
        assert detail_res.status_code == 200
        detail_data = detail_res.json()
        detail_sap_apps = [a for a in detail_data["accounts"] if a["app_code"] == app_code]
        assert len(detail_sap_apps) == 2
        assert {a["app_username"].lower() for a in detail_sap_apps} == {uname_main, uname_old}
    finally:
        db.rollback()
        db.query(IamAuditLog).filter(IamAuditLog.affected_app_code == app_code).delete(synchronize_session=False)
        old_app = db.query(ConnectedApplication).filter(ConnectedApplication.app_code == app_code).first()
        if old_app:
            db.query(AppAccountMapping).filter(AppAccountMapping.application_id == old_app.id).delete(synchronize_session=False)
            db.delete(old_app)
        for u in (uname_main, "existing_seed_u"):
            old_ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == u).first()
            if old_ident:
                db.delete(old_ident)
        db.commit()
        db.close()


def test_startup_init_db_and_canonical_reconcile_preserve_multi_account_mappings():
    """
    Ensure init_db() startup deduplication and _reconcile_canonical_ad_identities()
    preserve distinct app_username mappings under the same (identity_id, application_id)
    while still pruning genuine case-insensitive duplicate (application_id, lower(app_username)) rows.
    """
    from app.initial_data import init_db
    from app.services.scheduler import _reconcile_canonical_ad_identities

    db = SessionLocal()
    app_code = "sap_b1_restart_test"
    ident_uname = "restart.multi.test"
    created_canon = False
    canon_uname = "duanghathai.p"
    dup_uname = "duanghatai.p"
    try:
        # Pre-clean any leftover state from interrupted runs
        old_app = db.query(ConnectedApplication).filter(ConnectedApplication.app_code == app_code).first()
        if old_app:
            db.query(AppAccountMapping).filter(AppAccountMapping.application_id == old_app.id).delete(synchronize_session=False)
            db.delete(old_app)
        old_ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == ident_uname).first()
        if old_ident:
            db.query(AppAccountMapping).filter(AppAccountMapping.identity_id == old_ident.id).delete(synchronize_session=False)
            db.delete(old_ident)
        db.query(IamAuditLog).filter(IamAuditLog.affected_app_code == app_code).delete(synchronize_session=False)
        db.commit()

        sap_app = ConnectedApplication(
            app_code=app_code,
            app_name="SAP B1 Restart Test",
            connector_type="SAP_B1",
            base_url="https://sapb1-restart.example.local",
            is_active=True,
            sso_enabled=False,
        )
        ident = MasterIdentity(
            username=ident_uname,
            full_name="Restart Multi Test",
            is_active_in_ad=True,
        )
        db.add_all([sap_app, ident])
        db.flush()

        # Two distinct active accounts under same (identity_id, application_id)
        db.add(AppAccountMapping(
            identity_id=ident.id,
            application_id=sap_app.id,
            app_username="restart.a",
            is_active_in_app=True,
            status_origin="SPOKE_APP",
            last_sync_status="IN_SYNC",
        ))
        db.add(AppAccountMapping(
            identity_id=ident.id,
            application_id=sap_app.id,
            app_username="restart.b",
            is_active_in_app=True,
            status_origin="SPOKE_APP",
            last_sync_status="IN_SYNC",
        ))
        # Genuine case-insensitive duplicate pair on the same app
        db.add(AppAccountMapping(
            identity_id=ident.id,
            application_id=sap_app.id,
            app_username="restart.dup",
            is_active_in_app=False,
            status_origin="SPOKE_APP",
            last_sync_status="IN_SYNC",
        ))
        db.add(AppAccountMapping(
            identity_id=ident.id,
            application_id=sap_app.id,
            app_username="Restart.Dup",
            is_active_in_app=True,
            status_origin="SPOKE_APP",
            last_sync_status="IN_SYNC",
        ))
        db.commit()

        # Simulate api container restart
        init_db()
        db.expire_all()

        after_init = (
            db.query(AppAccountMapping)
            .filter(AppAccountMapping.application_id == sap_app.id)
            .all()
        )
        after_init_names = [m.app_username for m in after_init]
        assert "restart.a" in after_init_names
        assert "restart.b" in after_init_names
        dup_rows = [m for m in after_init if m.app_username.lower() == "restart.dup"]
        assert len(dup_rows) == 1
        assert dup_rows[0].is_active_in_app is True

        # Subsequent sync must NOT emit false-positive SPOKE_ACCOUNT_DISCOVERED
        persist_spoke_inventory(
            sap_app,
            [
                {"username": "restart.a", "full_name": "Restart Multi Test", "is_active": True},
                {"username": "restart.b", "full_name": "Restart Multi Test", "is_active": True},
                {"username": "Restart.Dup", "full_name": "Restart Multi Test", "is_active": True},
            ],
            db,
            actor_username="Test-Restart-Sync",
        )
        db.commit()

        disc_logs = (
            db.query(IamAuditLog)
            .filter(
                IamAuditLog.affected_app_code == app_code,
                IamAuditLog.action_type == "SPOKE_ACCOUNT_DISCOVERED",
            )
            .all()
        )
        assert len(disc_logs) == 0

        # Test _reconcile_canonical_ad_identities preserves distinct app_usernames
        canon_ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == canon_uname).first()
        if not canon_ident:
            canon_ident = MasterIdentity(
                username="Duanghathai.P",
                full_name="Duanghathai P",
                is_active_in_ad=True,
            )
            db.add(canon_ident)
            db.flush()
            created_canon = True

        dup_ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == dup_uname).first()
        if not dup_ident:
            dup_ident = MasterIdentity(
                username="Duanghatai.P",
                full_name="Duanghatai P",
                is_active_in_ad=False,
            )
            db.add(dup_ident)
            db.flush()

        db.add(AppAccountMapping(
            identity_id=canon_ident.id,
            application_id=sap_app.id,
            app_username="Duanghathai.P",
            is_active_in_app=True,
            status_origin="SPOKE_APP",
            last_sync_status="IN_SYNC",
        ))
        db.add(AppAccountMapping(
            identity_id=dup_ident.id,
            application_id=sap_app.id,
            app_username="Duanghatai.P",
            is_active_in_app=False,
            status_origin="SPOKE_APP",
            last_sync_status="IN_SYNC",
        ))
        db.commit()

        _reconcile_canonical_ad_identities(db)
        db.commit()
        db.expire_all()

        assert db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == dup_uname).first() is None
        canon_maps = (
            db.query(AppAccountMapping)
            .filter(
                AppAccountMapping.application_id == sap_app.id,
                AppAccountMapping.identity_id == canon_ident.id,
            )
            .all()
        )
        assert {m.app_username.lower() for m in canon_maps} == {"duanghathai.p", "duanghatai.p"}
    finally:
        db.rollback()
        db.query(IamAuditLog).filter(IamAuditLog.affected_app_code == app_code).delete(synchronize_session=False)
        old_app = db.query(ConnectedApplication).filter(ConnectedApplication.app_code == app_code).first()
        if old_app:
            db.query(AppAccountMapping).filter(AppAccountMapping.application_id == old_app.id).delete(synchronize_session=False)
            db.delete(old_app)
        old_ident = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == ident_uname).first()
        if old_ident:
            db.query(AppAccountMapping).filter(AppAccountMapping.identity_id == old_ident.id).delete(synchronize_session=False)
            db.delete(old_ident)
        leftover_dup = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == dup_uname).first()
        if leftover_dup:
            db.query(AppAccountMapping).filter(AppAccountMapping.identity_id == leftover_dup.id).delete(synchronize_session=False)
            db.delete(leftover_dup)
        if created_canon:
            leftover_canon = db.query(MasterIdentity).filter(func.lower(MasterIdentity.username) == canon_uname).first()
            if leftover_canon:
                db.query(AppAccountMapping).filter(AppAccountMapping.identity_id == leftover_canon.id).delete(synchronize_session=False)
                db.delete(leftover_canon)
        db.commit()
        db.close()
