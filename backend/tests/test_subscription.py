"""Sprint 5: what a client sees of its subscription, invoices and sources."""

import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from app.modules.billing.router import client_invoice_status
from tests.conftest import join
from tests.test_billing import ACCOUNT, LINES, _admin_and_customer, seller  # noqa: F401

INTERNAL = ("ai_call", "ai_task", "token", "search_quer", "browser", "facebook", "tiktok",
            "youtube", "instagram", "linkedin", "reddit", "assistant", "webhook", "cost",
            "provider", "notes")


def test_client_never_receives_internal_counters(make_user, platform_admin, custom_plan):
    admin, customer = _admin_and_customer(make_user, platform_admin)
    key = custom_plan(customer, max_ai_calls_per_month=5, max_brands=1)
    admin.patch(f"/api/v1/admin/plans/{key}", json={"is_public": True})
    admin.patch(f"/api/v1/admin/tenants/{customer.tenant_id}/subscription",
                json={"notes": "marge faible"})
    for url in ("/api/v1/billing", "/api/v1/organization/plan"):
        raw = json.dumps(customer.get(url).json()).lower()
        assert not [w for w in INTERNAL if w in raw], url
        assert "marge faible" not in raw
    b = customer.get("/api/v1/billing").json()
    assert set(b["usage"]) == {"max_brands", "max_members", "max_monitoring_projects",
                               "max_mentions_per_month", "max_reports_per_month"}
    customer.post("/api/v1/brands", json={"name": "Une"})
    r = customer.post("/api/v1/brands", json={"name": "Deux"})
    assert r.json()["error"]["message"] == "Your plan allows 1 brands. Choose a higher plan."


def test_contract_shown_to_the_client(make_user, platform_admin, custom_plan):
    admin, customer = _admin_and_customer(make_user, platform_admin)
    key = custom_plan(customer, status="active")
    url = f"/api/v1/admin/tenants/{customer.tenant_id}/subscription"
    s = customer.get("/api/v1/billing").json()["subscription"]
    assert s["amount_minor"] is None and s["amount_source"] is None      # nothing invented
    assert s["renews_at"] is None

    admin.post(f"/api/v1/admin/plans/{key}/prices",
               json={"currency": "DZD", "billing_interval": "month", "amount_minor": 2_000_000})
    end = datetime(2027, 1, 31, tzinfo=UTC).isoformat()
    admin.patch(url, json={"billing_interval": "month", "currency": "DZD",
                           "current_period_end": end})
    s = customer.get("/api/v1/billing").json()["subscription"]
    assert (s["amount_minor"], s["amount_source"]) == (2_000_000, "plan")
    assert s["renews_at"].startswith("2027-01-31")

    r = admin.patch(url, json={"contract_amount_minor": 1_500_000, "terms": "Préavis : 30 jours"})
    assert r.status_code == 200, r.text
    s = customer.get("/api/v1/billing").json()["subscription"]
    assert (s["amount_minor"], s["amount_source"]) == (1_500_000, "contract")
    assert s["terms"] == "Préavis : 30 jours"
    # The invoice prepared from the subscription uses the agreed amount.
    inv = admin.post(f"/api/v1/admin/tenants/{customer.tenant_id}/invoices",
                     json={"from_subscription": True}).json()
    assert inv["subtotal_minor"] == 1_500_000
    assert admin.patch(url, json={"contract_amount_minor": -1}).status_code == 422

    admin.patch(url, json={"status": "canceled"})
    s = customer.get("/api/v1/billing").json()["subscription"]
    assert s["renews_at"] is None and s["period_end"].startswith("2027-01-31")
    # The amount was agreed for that plan.
    other = custom_plan(make_user(org="Placeholder"))
    assert admin.patch(url, json={"plan_key": other}).json()["contract_amount_minor"] is None


@pytest.mark.parametrize("status,due,expected", [
    ("issued", 1, "pending"), ("issued", 0, "pending"), ("issued", -2, "overdue"),
    ("paid", -30, "paid"), ("void", -30, "cancelled"), ("issued", None, "pending")])
def test_invoice_status_for_clients(status, due, expected):
    today = datetime.now(ZoneInfo("Africa/Algiers")).date()
    d = None if due is None else today + timedelta(days=due)
    assert client_invoice_status(SimpleNamespace(status=status, due_date=d)) == expected


def test_invoices_and_payments(make_user, platform_admin, seller):  # noqa: F811
    admin, customer = _admin_and_customer(make_user, platform_admin)
    base = f"/api/v1/admin/tenants/{customer.tenant_id}/invoices"
    customer.put("/api/v1/billing/account", json=ACCOUNT)
    i = admin.post(base, json={"lines": LINES}).json()["id"]
    admin.post(f"{base}/{i}/issue")
    row = customer.get("/api/v1/billing").json()["invoices"][0]
    assert row["status"] == "pending" and row["paid_at"] is None
    admin.post(f"{base}/{i}/paid", json={"method": "ccp", "reference": "V-1"})
    row = customer.get("/api/v1/billing").json()["invoices"][0]
    assert row["status"] == "paid" and row["payment_method"] == "ccp"
    assert row["payment_reference"] == "V-1" and row["paid_at"]
    # Another client sees neither the list nor the file; a manager of billing here does.
    other = make_user(org="Autre")
    assert other.get("/api/v1/billing").json()["invoices"] == []
    assert other.get(f"/api/v1/billing/invoices/{i}/pdf").status_code == 404
    comptable = join(customer, make_user(), "billing")
    assert len(comptable.get("/api/v1/billing").json()["invoices"]) == 1
    analyst = join(customer, make_user(), "analyst")
    assert analyst.get(f"/api/v1/billing/invoices/{i}/pdf").status_code == 403


def test_sources_hide_how_we_collect(make_user, staff, owner_engine):
    from sqlalchemy import text
    owner = make_user()
    r = owner.post("/api/v1/sources", json={"kind": "website", "url": "http://10.0.0.1/x"})
    assert r.json()["ok"] is False and r.json()["detail"] == "blocked_address"
    sid = r.json()["source"]["id"]
    with owner_engine.begin() as c:
        c.execute(text("UPDATE sources SET last_error = 'HTTP 503 at edge', challenge_count = 2, "
                       "last_challenge_kind = 'turnstile', restrictions = 'not bypassed' "
                       "WHERE id = :i"), {"i": sid})
    s = owner.get("/api/v1/sources").json()["items"][0]
    assert s["last_error"] is None and s["last_challenge_kind"] is None
    assert s["restrictions"] == "" and s["challenge_count"] == 0 and s["connector"] == ""
    assert owner.patch(f"/api/v1/sources/{sid}", json={"render_mode": "browser"}
                       ).status_code == 403
    assert owner.post(f"/api/v1/sources/{sid}/browser-check").status_code == 403
    assert owner.patch(f"/api/v1/sources/{sid}", json={"name": "Site"}).json()["name"] == "Site"
    staff(owner, "technical_admin")
    assert owner.get("/api/v1/sources").json()["items"][0]["last_error"] == "HTTP 503 at edge"
