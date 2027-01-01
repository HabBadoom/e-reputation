"""Sprint 4: internal roles of the AynPulse team, client roles, permissions of one member."""

import re
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.modules.admin.roles import CAPABILITIES, ROLE_CAPABILITIES
from tests.conftest import audit_rows, join
from tests.test_intelligence import _seed

A = "/api/v1/admin"


def _capability(method: str, path: str) -> str:
    """What each console route is expected to ask for, written independently of the code."""
    p = path.removeprefix(A)
    for prefix, cap in {"/stats": "overview:read", "/plans": "plans:manage",
                        "/connectors": "connectors:manage", "/scanner": "scanner:manage",
                        "/sector-catalog": "sectors:manage", "/social": "social:manage",
                        "/staff": "staff:manage", "/audit-logs": "audit:read",
                        "/jobs": "queues:read"}.items():
        if p.startswith(prefix):
            return cap
    if p in ("/tenants", "/tenants/{tenant_id}"):
        return "customers:read" if method == "get" else "customers:write"
    if p.endswith("/ai-requeue"):
        return "agents:manage"
    if p.endswith("/pdf"):
        return "subscriptions:read"
    if re.search(r"^/tenants/\{tenant_id\}/(mentions|tags)(/|$)", p):
        return "nlp:manage"
    if re.search(r"/(subscription|requests|billing-account|limits|invoices)(/|$)", p):
        return "subscriptions:write"
    return "social:manage"


@pytest.mark.parametrize("role", list(ROLE_CAPABILITIES))
def test_console_matrix(make_user, staff, role):
    """Every console route, for every role: 403 exactly when the capability is missing."""
    from app.main import app
    api = staff(make_user(), role)
    checked = 0
    for path, operations in app.openapi()["paths"].items():
        if not path.startswith(A):
            continue
        for method in operations:
            url = re.sub(r"\{[^}]+\}", str(uuid.uuid4()), path)
            r = api.c.request(method.upper(), url, headers=api._h())
            allowed = _capability(method, path) in ROLE_CAPABILITIES[role]
            assert (r.status_code != 403) == allowed, f"{role} {method} {path}: {r.status_code}"
            checked += 1
    assert checked >= 45


def test_role_definitions():
    r = ROLE_CAPABILITIES
    assert r["super_admin"] == CAPABILITIES
    technical = {"connectors:manage", "collectors:manage", "agents:manage", "nlp:manage",
                 "scanner:manage", "social:manage", "queues:read"}
    assert not r["platform_manager"] & technical
    assert not {c for c in r["technical_admin"] if c.startswith(("subscriptions", "plans"))}
    assert r["support"] == {"overview:read", "customers:read"}
    for role in ("platform_manager", "technical_admin", "support"):
        assert not r[role] & {"staff:manage", "audit:read"}


def test_support_sees_the_client_without_commercial_or_ai_figures(make_user, staff,
                                                                  owner_engine):
    client = make_user(org="Client SPA")
    client.post("/api/v1/brands", json={"name": "Ifri"})
    support = staff(make_user(), "support")
    d = support.get(f"{A}/tenants/{client.tenant_id}").json()
    assert d["name"] == "Client SPA" and [b["name"] for b in d["brands"]] == ["Ifri"]
    assert d["invoices"] == [] and d["limits"] == [] and d["billing_account"] == {}
    assert d["ai_budget"] is None and d["usage_month"] == {}
    row = next(t for t in support.get(f"{A}/tenants").json()
               if t["tenant_id"] == client.tenant_id)
    assert row["open_invoices"] is None and row["ai_calls_month"] is None
    s = support.get(f"{A}/stats").json()
    assert s["outstanding"] is None and s["paid_last_30d"] is None and s["tenants"] >= 1

    manager = staff(make_user(), "platform_manager")
    assert manager.get(f"{A}/tenants/{client.tenant_id}").json()["limits"]
    # Opening a client's sheet is written down, once per half hour and person.
    support.get(f"{A}/tenants/{client.tenant_id}")
    seen = [r["actor_email"] for r in audit_rows(owner_engine, client.tenant_id)
            if r["action"] == "platform.client_viewed"]
    assert sorted(seen) == sorted([support.email, manager.email])


def test_super_admin_manages_the_team(make_user, staff, owner_engine):
    boss, person = staff(make_user(), "super_admin"), make_user()
    r = boss.post(f"{A}/staff", json={"email": person.email.upper(), "role": "support"})
    assert r.status_code == 200, r.text
    me = person.get("/api/v1/auth/me").json()
    assert me["platform_role"] == "support" and me["is_platform_admin"] is True
    assert me["platform_capabilities"] == ["customers:read", "overview:read"]
    assert person.get(f"{A}/stats").status_code == 200
    assert person.post(f"{A}/staff", json={"email": person.email, "role": "platform_manager"}
                       ).status_code == 403

    # super_admin is never given, changed or removed from the console
    assert boss.post(f"{A}/staff", json={"email": person.email, "role": "super_admin"}
                     ).status_code == 422
    other = staff(make_user(), "super_admin")
    for email in (boss.email, other.email):
        r = boss.post(f"{A}/staff", json={"email": email, "role": None})
        assert r.status_code == 403 and r.json()["error"]["code"] == "super_admin_protected"
    assert boss.post(f"{A}/staff", json={"email": "nobody@example.dz", "role": "support"}
                     ).status_code == 404

    assert boss.post(f"{A}/staff", json={"email": person.email, "role": None}).status_code == 200
    assert person.get(f"{A}/stats").status_code == 403
    assert person.get("/api/v1/auth/me").json()["is_platform_admin"] is False
    changes = [r["metadata"] for r in audit_rows(owner_engine, boss.tenant_id)
               if r["action"] == "platform.staff_role_changed"]
    assert [(c["from"], c["to"]) for c in changes] == [("support", None), (None, "support")]


def test_team_member_needs_two_step_verification(make_user, staff, monkeypatch):
    from app.core.config import get_settings
    api = staff(make_user(), "technical_admin")
    monkeypatch.setattr(get_settings(), "admin_require_mfa", True)
    for url in (f"{A}/jobs", "/api/v1/browser/missions", "/api/v1/ai/agents",
                "/api/v1/nlp/validation"):
        r = api.get(url)
        assert r.status_code == 403 and r.json()["error"]["code"] == "mfa_required", url


def test_database_refuses_the_api_role(make_user, staff):
    """Even code that forgot the check cannot change a role or read across organizations."""
    from app.db.session import session_scope, set_context
    api = staff(make_user(), "support")
    me = api.get("/api/v1/auth/me").json()
    for sql in ("UPDATE users SET platform_role = 'super_admin' WHERE id = app_current_user()",
                "SELECT * FROM admin_staff()", "SELECT admin_jobs()",
                "SELECT * FROM admin_audit_logs(NULL, NULL, 10, 0)",
                "SELECT * FROM admin_set_staff_role('x@example.dz', 'support')"):
        with pytest.raises(DBAPIError) as e, session_scope() as db:
            set_context(db, tenant_id=uuid.UUID(api.tenant_id), user_id=uuid.UUID(me["user_id"]))
            db.execute(text(sql))
        assert e.value.orig.sqlstate == "42501", sql


def test_audit_log_and_queues_cover_the_platform(make_user, staff):
    a, b = make_user(org="Org A"), make_user(org="Org B")
    a.post("/api/v1/brands", json={"name": "Un"})
    b.post("/api/v1/brands", json={"name": "Deux"})
    boss = staff(make_user(), "super_admin")
    page = boss.get(f"{A}/audit-logs", params={"action": "brand.", "limit": 200}).json()
    assert {a.tenant_id, b.tenant_id} <= {e["tenant_id"] for e in page["items"]}
    one = boss.get(f"{A}/audit-logs", params={"tenant_id": a.tenant_id}).json()
    assert one["items"] and {e["tenant_id"] for e in one["items"]} == {a.tenant_id}
    jobs = boss.get(f"{A}/jobs").json()
    assert jobs["kinds"] and "payload" not in str(jobs)


def test_technical_apis_are_closed_to_clients(make_user):
    owner = make_user()
    mid = str(uuid.uuid4())
    for url in ("/browser/missions", f"/browser/missions/{mid}", "/browser/challenges",
                "/browser/fleet", "/ai/agents", "/nlp/validation", "/nlp/expressions",
                "/nlp/corpus/stats"):
        assert owner.get(f"/api/v1{url}").status_code == 403, url
    assert owner.post(f"/api/v1/browser/missions/{mid}/cancel").status_code == 403
    assert owner.get("/api/v1/audit-logs").status_code == 404
    assert "recent_activity" not in owner.get("/api/v1/dashboard/summary").json()
    for kind in ("brand_health", "crisis_response", "competitor_review", "source_discovery",
                 "report"):
        assert owner.post("/api/v1/ai/tasks", json={"kind": kind}).status_code == 403, kind


def test_clients_keep_their_replies_without_the_internals(make_user, owner_engine):
    owner = make_user()
    b = owner.post("/api/v1/brands", json={"name": "Djezzy"}).json()["id"]
    _seed(owner, b, 1, sentiment="negative", domains=("a.dz",))
    m = owner.get("/api/v1/mentions").json()["items"][0]["id"]
    r = owner.post("/api/v1/ai/tasks", json={"kind": "respond_to_mention", "mention_id": m})
    assert r.status_code == 202, r.text
    tid = r.json()["id"]
    from tests.conftest import drain
    drain()
    d = owner.get(f"/api/v1/ai/tasks/{tid}").json()
    assert d["runs"] == [] and d["plan"] == [] and d["result"] == {}
    assert [t["id"] for t in owner.get("/api/v1/ai/tasks").json()["items"]] == [tid]
    with owner_engine.begin() as c:       # an internal task of the same organisation
        c.execute(text("UPDATE ai_tasks SET kind = 'source_discovery', resolved_kind = NULL "
                       "WHERE id = :i"), {"i": tid})
    assert owner.get("/api/v1/ai/tasks").json()["total"] == 0
    assert owner.get(f"/api/v1/ai/tasks/{tid}").status_code == 404


# ------------------------------------------------------------------ client roles
def _mid(owner, member) -> str:
    return next(m["membership_id"] for m in owner.get("/api/v1/members").json()
                if m["email"] == member.email)


def test_billing_manager_sees_billing_only(make_user):
    owner = make_user()
    b = join(owner, make_user(), "billing")
    assert b.get("/api/v1/billing").status_code == 200
    for url in ("/brands", "/mentions", "/members", "/dashboard/summary", "/reports", "/alerts",
                "/sources", "/ai/tasks"):
        assert b.get(f"/api/v1{url}").status_code == 403, url
    assert b.patch("/api/v1/organization", json={"name": "Autre"}).status_code == 403
    # An administrator reads billing but cannot hand over its management.
    admin = join(owner, make_user(), "admin")
    assert admin.get("/api/v1/billing").status_code == 200
    assert admin.post("/api/v1/invitations", json={"email": "f@example.dz", "role": "billing"}
                      ).status_code == 403


def test_permissions_of_one_member(make_user, owner_engine):
    owner = make_user()
    analyst, admin = join(owner, make_user(), "analyst"), join(owner, make_user(), "admin")
    url = f"/api/v1/members/{_mid(owner, analyst)}/permissions"
    assert analyst.get("/api/v1/billing").status_code == 403
    assert owner.put(url, json={"permissions": {"billing:read": True, "sources:write": False}}
                     ).status_code == 200
    assert analyst.get("/api/v1/billing").status_code == 200          # at once, same token
    assert "sources:write" not in analyst.get("/api/v1/auth/me").json()["permissions"]
    items = {i["key"]: i for i in owner.get(url).json()["items"]}
    assert items["billing:read"] == {"key": "billing:read", "from_role": False, "granted": True,
                                     "editable": True}

    # Nobody gives what they do not hold, changes themselves, an equal or an owner.
    assert admin.put(url, json={"permissions": {"billing:manage": True}}).status_code == 403
    assert {i["key"] for i in admin.get(url).json()["items"] if not i["editable"]} == {
        "billing:manage"}
    for who, target in ((admin, admin), (admin, owner), (owner, owner)):
        assert who.put(f"/api/v1/members/{_mid(owner, target)}/permissions",
                       json={"permissions": {"ai:run": False}}).status_code == 403
    assert analyst.put(url, json={"permissions": {"ai:run": True}}).status_code == 403
    for key in ("members:manage", "tenant:delete", "brands:delete", "nope"):
        assert owner.put(url, json={"permissions": {key: True}}).status_code == 422, key
    # Managing the billing needs to see it.
    r = owner.put(url, json={"permissions": {"billing:read": False, "billing:manage": True}})
    assert r.status_code == 422 and r.json()["error"]["code"] == "permission_dependency"
    # Another organisation cannot reach this member.
    assert make_user().put(url, json={"permissions": {"ai:run": False}}).status_code == 404

    changed = next(r["metadata"] for r in audit_rows(owner_engine, owner.tenant_id)
                   if r["action"] == "member.permissions_changed")
    assert changed == {"given": ["billing:read"], "withdrawn": ["sources:write"]}
    # A new role starts from its own permissions.
    owner.patch(f"/api/v1/members/{_mid(owner, analyst)}", json={"role": "viewer"})
    assert analyst.get("/api/v1/billing").status_code == 403


def test_owner_withdraws_billing_from_an_administrator(make_user):
    owner = make_user()
    admin = join(owner, make_user(), "admin")
    url = f"/api/v1/members/{_mid(owner, admin)}/permissions"
    assert owner.put(url, json={"permissions": {"billing:read": False}}).status_code == 200
    assert admin.get("/api/v1/billing").status_code == 403
    # ... and that administrator cannot get it back through a new account
    assert admin.post("/api/v1/invitations", json={"email": "x@example.dz", "role": "admin"}
                      ).status_code == 403
    assert admin.post("/api/v1/invitations", json={"email": "x@example.dz", "role": "analyst"}
                      ).status_code == 201


def test_permissions_are_isolated_between_organizations(make_user):
    from app.db.session import session_scope, set_context
    owner, other = make_user(), make_user()
    member = join(owner, make_user(), "viewer")
    owner.put(f"/api/v1/members/{_mid(owner, member)}/permissions",
              json={"permissions": {"billing:read": True}})
    uid = uuid.UUID(other.get("/api/v1/auth/me").json()["user_id"])
    with session_scope() as db:
        set_context(db, tenant_id=uuid.UUID(other.tenant_id), user_id=uid)
        assert db.execute(text("SELECT count(*) FROM membership_permissions")).scalar_one() == 0
