"""Sprint 7: client workspace / console separation, checked on every route of the API.

The lists of routes come from the application itself, so a route added later is checked too:
an unknown path parameter or an unexpected answer makes these tests fail until it is reviewed."""

import hashlib
import re
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import text

from tests.conftest import drain, join
from tests.test_billing import seller  # noqa: F401
from tests.test_intelligence import hooks  # noqa: F401
from tests.test_ui import _world

V = "/api/v1"
# Reachable without an account: signing in and up, links received by e-mail, Scanner health.
PUBLIC = {f"POST {V}{p}" for p in (
    "/auth/register", "/auth/login", "/auth/login/mfa", "/auth/refresh", "/auth/logout",
    "/auth/email/verify", "/auth/password/forgot", "/auth/password/reset",
    "/scanner/auth/register", "/scanner/auth/login", "/scanner/auth/refresh",
    "/scanner/auth/logout")} | {f"GET {V}/scanner/health"}
# Everyone may accept an invitation addressed to them and leave an organization.
SELF = {f"POST {V}/invitations/accept", f"DELETE {V}/members/{{membership_id}}"}


def _routes() -> list[tuple[str, str]]:
    from app.main import app
    return [(m.upper(), p) for p, ops in app.openapi()["paths"].items() for m in ops]


def _client_routes() -> list[tuple[str, str]]:
    return [(m, p) for m, p in _routes()
            if p.startswith(V) and not re.match(rf"{V}/(auth|admin|scanner)(/|$)", p)]


def _call(api, method: str, path: str, ids: dict | None = None, **kw):
    url = re.sub(r"\{(\w+)\}", lambda m: str((ids or {}).get(m[1], uuid.uuid4())), path)
    return api.c.request(method, url, headers=api._h(), **kw)


def test_no_route_without_an_account(client):
    open_ = set()
    for method, path in _routes():
        r = client.request(method, re.sub(r"\{\w+\}", str(uuid.uuid4()), path))
        if r.status_code != 401:
            open_.add(f"{method} {path}")
    assert open_ <= PUBLIC, sorted(open_ - PUBLIC)


def test_what_each_role_is_refused(make_user):
    """Rights come from the API, not from the menus: every route, every role."""
    owner = make_user(org="Organisation")
    refused = {}
    for role in ("owner", "admin", "analyst", "viewer", "billing"):
        api = owner if role == "owner" else join(owner, make_user(), role)
        refused[role] = {f"{m} {p.removeprefix(V)}" for m, p in _client_routes()
                         if _call(api, m, p).status_code == 403}
    every = {f"{m} {p.removeprefix(V)}" for m, p in _client_routes()}
    allowed = {r: every - x for r, x in refused.items()}
    unsafe = {x for x in every if not x.startswith("GET ")}
    own = {x.replace(V, "") for x in SELF}

    # Internal tools stay closed, even to the owner; nothing else is.
    internal = {x for x in every if re.search(
        r" /(browser/|ai/agents|nlp/(validation|expressions|corpus|benchmark)|connectors$)"
        r"|/browser-check$|/tags(/\{tag_id\})?$|/mentions/analyze$", x)}
    assert refused["owner"] == internal, sorted(refused["owner"] ^ internal)
    # A reader changes nothing.
    assert allowed["viewer"] & unsafe == own, sorted((allowed["viewer"] & unsafe) ^ own)
    # Billing: read by the administrator, managed by owner and billing manager only.
    billing_writes = {x for x in unsafe if " /billing" in x}
    assert len(billing_writes) >= 4
    assert billing_writes <= refused["admin"] and "GET /billing" in allowed["admin"]
    for role in ("analyst", "viewer"):
        assert {x for x in every if " /billing" in x} <= refused[role], role
    # Settings of the organization, members and invitations.
    settings = {"PATCH /organization", "PATCH /members/{membership_id}",
                "PUT /members/{membership_id}/permissions", "POST /invitations",
                "DELETE /invitations/{invitation_id}"}
    assert settings <= every
    for role in ("analyst", "viewer", "billing"):
        assert settings <= refused[role], role
    # The billing manager sees no monitoring data.
    data = r" /(brands|mentions|alerts|alert-rules|analytics|reports|sources|webhooks|" \
           r"monitoring-projects|dashboard|ai|tags|members)(/|$|\.)"
    seen = {x for x in allowed["billing"] if re.search(data, x)} - own
    assert not seen, sorted(seen)


TABLES = {
    "brand_id": "brands", "alias_id": "brand_aliases", "sector_id": "sectors",
    "product_id": "products", "competitor_id": "competitors", "keyword_id": "brand_keywords",
    "mention_id": "mentions", "project_id": "monitoring_projects", "report_id": "reports",
    "source_id": "sources", "alert_id": "alerts", "rule_id": "alert_rules",
    "hook_id": "webhooks", "tag_id": "mention_tags", "event_id": "analytics_events",
    "view_id": "analytics_views", "membership_id": "memberships",
    "invitation_id": "invitations", "task_id": "ai_tasks", "action_id": "ai_actions",
    "invoice_id": "invoices", "draft_id": "catalog_drafts",
}
# Valid bodies, so that a refusal comes from the owner of the data and not from a missing field.
BODIES = {
    "aliases": {"alias": "x"}, "sectors": {"catalog_id": str(uuid.uuid4())},
    "products": {"name": "Intrus"}, "competitors": {"name": "Intrus"},
    "drafts": {"parent": {"name": "Intrus"}},
    "keywords": {"expression": "intrus"}, "views": {"name": "Intrus"},
    "members": {"role": "viewer"}, "permissions": {"permissions": {"reports:create": False}},
}


def _body(path: str) -> dict:
    words = [w for w in path.split("/") if not w.startswith("{")]
    return BODIES.get(words[-1], {"name": "Intrus"} if words[-1] != "analysis"
                      else {"sentiment": "positive"})


@pytest.fixture
def two_clients(make_user, owner_engine, monkeypatch, seller, hooks):  # noqa: F811
    """Client A with at least one row of everything, client B, and the ids of A."""
    from app.reports import analytics_pdf
    monkeypatch.setattr(analytics_pdf, "render", lambda report: b"%PDF-1.7")
    w = _world(make_user, owner_engine, monkeypatch)
    a, b = w["people"]["owner"], make_user(org="Voisin SARL")
    brand = f"{V}/brands/{w['brand']}"
    catalog = a.get(f"{V}/sector-catalog").json()
    entry = re.search(r'"id": ?"([0-9a-f-]{36})"[^{}]*"name_ar"', str(catalog).replace("'", '"'))
    for url, body in (
            (f"{brand}/aliases", {"alias": "djezi"}),
            (f"{brand}/keywords", {"expression": "forfait"}),
            (f"{V}/webhooks", {"name": "Suivi", "url": "https://hooks.example.dz/in"}),
            (f"{V}/analytics/events", {"label": "Lancement",
                                       "occurred_at": datetime.now(UTC).isoformat()}),
            (f"{V}/analytics/views", {"name": "Vue", "query": "period=7d"}),
            (f"{V}/invitations", {"email": "invite@example.dz", "role": "viewer"})):
        r = a.post(url, json=body)
        assert r.status_code in (200, 201), f"{url}: {r.text}"
    with owner_engine.begin() as c:
        # Tags are written by the AynPulse team only.
        c.execute(text("INSERT INTO mention_tags (id, tenant_id, name, color) "
                       "VALUES (gen_random_uuid(), :t, 'Prioritaire', 'blue')"),
                  {"t": a.tenant_id})
        if entry is None or a.post(f"{brand}/sectors",
                                   json={"catalog_id": entry[1]}).status_code >= 400:
            sid = c.execute(text("SELECT id FROM sector_catalog LIMIT 1")).scalar_one()
            r = a.post(f"{brand}/sectors", json={"catalog_id": str(sid)})
            assert r.status_code in (200, 201), r.text
    drain()
    with owner_engine.begin() as c:
        ids = {k: c.execute(text(f"SELECT id FROM {t} WHERE tenant_id = :t LIMIT 1"),  # noqa: S608
                            {"t": a.tenant_id}).scalar_one_or_none() for k, t in TABLES.items()}
    assert all(ids.values()), {k for k, v in ids.items() if not v}
    return a, b, {k: str(v) for k, v in ids.items()}


def _fingerprint(engine, tenant: str) -> dict[str, str]:
    """Every row of a client, table by table."""
    out = {}
    with engine.begin() as c:
        tables = c.execute(text(
            "SELECT c.table_name FROM information_schema.columns c "
            "JOIN information_schema.tables t USING (table_schema, table_name) "
            "WHERE c.table_schema = 'public' AND c.column_name = 'tenant_id' "
            "AND t.table_type = 'BASE TABLE'")).scalars().all()
        for t in tables:
            rows = c.execute(text(f"SELECT x::text FROM {t} x WHERE tenant_id = :t"),  # noqa: S608
                             {"t": tenant}).scalars().all()
            out[t] = hashlib.sha256("|".join(sorted(rows)).encode()).hexdigest()
    return out


def test_another_clients_data_is_out_of_reach(two_clients, owner_engine):
    """The owner of B, who may do everything at home, tries every route with the ids of A."""
    a, b, ids = two_clients
    mine = b.post(f"{V}/brands", json={"name": "Marque voisine"}).json()["id"]
    before = _fingerprint(owner_engine, a.tenant_id)
    assert len(before) > 30
    tried, wrong = 0, []
    for method, path in _client_routes():
        params = re.findall(r"\{(\w+)\}", path)
        if not params:
            continue
        internal = _call(b, method, path).status_code == 403
        unknown = [p for p in params if p not in ids]
        assert internal or not unknown, f"add {unknown} to TABLES ({method} {path})"
        kw = {} if method in ("GET", "DELETE") else {"json": _body(path)}
        # Everything from A, then B's own brand with a child of A.
        for use in [ids] + ([{**ids, "brand_id": mine}] if len(params) > 1 else []):
            r = _call(b, method, path, use, **kw)
            tried += 1
            if r.status_code not in (403, 404):
                wrong.append(f"{method} {path}: {r.status_code} {r.text[:120]}")
    assert not wrong, "\n".join(wrong)
    assert tried >= 50
    after = _fingerprint(owner_engine, a.tenant_id)
    assert {t for t in before if before[t] != after[t]} == set()


def test_lists_and_analytics_never_mix_clients(two_clients, owner_engine):
    a, b, ids = two_clients
    with owner_engine.begin() as c:
        secret = {str(x) for t in TABLES.values() for x in c.execute(
            text(f"SELECT id FROM {t} WHERE tenant_id = :t"), {"t": a.tenant_id}).scalars()}  # noqa: S608
    given = {ids["brand_id"], ids["project_id"]}
    words = ("Client Démonstration", "Djezzy", "Ooredoo", a.email, "V-2026-118")
    control = 0
    for method, path in _client_routes():
        if method != "GET" or "{" in path or "sector-catalog" in path:
            continue
        for params in ({"period": "30d"},
                       {"period": "30d", "brand": ids["brand_id"], "brand_id": ids["brand_id"],
                        "project_id": ids["project_id"], "tab": "executive"}):
            r = _call(b, "GET", path, params=params)
            assert r.status_code < 500, f"{path}: {r.text[:200]}"
            leak = [x for x in secret - given if x in r.text] + [x for x in words if x in r.text]
            assert not leak, f"{path} {params}: {leak[:3]}"
            seen = _call(a, "GET", path, params=params).text
            control += any(x in seen for x in secret) or any(x in seen for x in words)
    assert control >= 20, control        # the same calls do show A its own data


def test_invoices_of_another_client(two_clients):
    a, b, ids = two_clients
    pdf = f"{V}/billing/invoices/{ids['invoice_id']}/pdf"
    assert b.get(pdf).status_code == 404 and b.get(f"{V}/billing").json()["invoices"] == []
    mine = a.get(f"{V}/billing").json()["invoices"]
    assert mine and a.get(f"{V}/billing/invoices/{mine[0]['id']}/pdf").status_code == 200
