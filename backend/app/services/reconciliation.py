from typing import List
from sqlalchemy.orm import Session
from app.models.identity import MasterIdentity
from app.models.mapping import AppAccountMapping
from app.models.application import ConnectedApplication
from app.schemas.dashboard import DiscrepancyItem

def find_account_discrepancies(db: Session) -> List[DiscrepancyItem]:
    """
    Detect ghost accounts across connected child applications:
    Identifies accounts where the employee is disabled/offboarded in Active Directory,
    yet their account remains ACTIVE in one or more spoke applications.
    """
    results: List[DiscrepancyItem] = []

    # Query all mappings where app account is ACTIVE and Spoke application is ACTIVE
    active_app_accounts = (
        db.query(AppAccountMapping, MasterIdentity, ConnectedApplication)
        .join(MasterIdentity, AppAccountMapping.identity_id == MasterIdentity.id)
        .join(ConnectedApplication, AppAccountMapping.application_id == ConnectedApplication.id)
        .filter(
            AppAccountMapping.is_active_in_app == True,
            ConnectedApplication.is_active == True
        )
        .all()
    )

    for mapping, identity, app in active_app_accounts:
        # Exception Rule: Accounts approved as exceptions by Admin are legitimately allowed
        if getattr(mapping, "is_approved_exception", False) or getattr(identity, "is_approved_exception", False):
            continue

        u_clean = (identity.username or "").strip().lower()
        is_shop_acc = (
            u_clean.startswith("wa-shop")
            or u_clean.startswith("ws-")
            or "wa_shop" in u_clean
            or "shop_" in u_clean
            or (len(u_clean) > 2 and u_clean[:2].isdigit() and "-ws" in u_clean)
        )
        if is_shop_acc or getattr(identity, "exception_type", None) == "LOCAL_ACCOUNT" or u_clean in ("pinyada.s", "winmonpan.p", "hermes.n", "test.1"):
            continue

        dept_low = (identity.department or "").strip().lower()
        corporate_keywords = ("it", "pu", "purchasing", "admin", "accounting", "hr", "executive", "management", "general", "qa", "sale", "warehouse", "m365")
        is_corp_dept = any(kw in dept_low for kw in corporate_keywords) if dept_low else False
        is_ad_format = len(u_clean.split(".")) == 2 and len(u_clean.split(".")[1]) <= 2 and not u_clean.startswith("test.")
        has_corp_email = bool(identity.email and "@windowasia.com" in identity.email.lower())
        is_ad_account = bool(identity.ad_guid or identity.employee_id or identity.last_login_ad_at or is_corp_dept or is_ad_format or has_corp_email)

        if not is_ad_account:
            continue

        # Ghost Account Rule: Employee is inactive/disabled in Active Directory
        # OR flagged RESIGNED by HR Watchtower while still active in Spoke
        is_hr_resigned = getattr(identity, "hr_status", "ACTIVE") == "RESIGNED"
        if not identity.is_active_in_ad or is_hr_resigned:
            g_type = "HR_GHOST" if (is_hr_resigned and identity.is_active_in_ad) else "AD_GHOST"
            ad_stat = "ACTIVE (HR RESIGNED)" if (is_hr_resigned and identity.is_active_in_ad) else "DISABLED"
            rsn = (
                f"HR แจ้งลาออกแล้ว ({identity.resignation_date}) แต่บัญชี {app.app_name} ยังเปิดใช้งานอยู่"
                if g_type == "HR_GHOST"
                else f"Account still active in {app.app_name} but employee is disabled in AD"
            )
            results.append(
                DiscrepancyItem(
                    identity_id=identity.id,
                    username=identity.username,
                    full_name=identity.full_name,
                    department=identity.department,
                    app_code=app.app_code,
                    app_name=app.app_name,
                    ad_status=ad_stat,
                    app_status="ACTIVE",
                    reason=rsn,
                    ghost_type=g_type,
                )
            )

    # Also detect HR-Ghost where employee is RESIGNED in HR and still ACTIVE in Active Directory
    # (even if all Spoke apps are already disabled)
    already_hr_ad_ids = {
        r.identity_id for r in results if r.ghost_type == "HR_GHOST" and (r.app_code or "").lower() == "ad"
    }
    hr_resigned_active_ad = (
        db.query(MasterIdentity)
        .filter(
            MasterIdentity.hr_status == "RESIGNED",
            MasterIdentity.is_active_in_ad == True,
        )
        .all()
    )
    for ident in hr_resigned_active_ad:
        if ident.id in already_hr_ad_ids:
            continue
        if getattr(ident, "is_approved_exception", False):
            continue
        results.append(
            DiscrepancyItem(
                identity_id=ident.id,
                username=ident.username,
                full_name=ident.full_name,
                department=ident.department,
                app_code="ad",
                app_name="Active Directory (HR-Ghost)",
                ad_status="ACTIVE (HR RESIGNED)",
                app_status="ACTIVE",
                reason=f"HR แจ้งลาออกแล้ว ({ident.resignation_date}) แต่บัญชียังเปิดใช้งานใน Active Directory",
                ghost_type="HR_GHOST",
            )
        )

    return results
