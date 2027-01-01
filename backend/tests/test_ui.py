"""The real application in a real browser (CI job "interface"): sign-in and access per role,
then every page in French, Arabic and English, light and dark, phone and desktop.

Runs only when UI_BASE_URL points at a running front end on the same database. The page checks
look for what a person would see: a page wider than the screen, controls on top of each other,
cut text, unreadable contrast, controls without a name, text left in another language, failed
requests and browser errors. Findings go to UI_OUT/report.json with one screenshot per case."""

import contextlib
import json
import os
import re
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import text

from app.db.models import AiAction, AiTask, ApprovalRequest, CatalogDraft, Mention
from app.db.session import session_scope, set_context
from app.reports import analytics_pdf
from tests.conftest import PASSWORD, drain, join
from tests.test_account_security import _enable_mfa
from tests.test_analytics_filters import _seed as seed_channels
from tests.test_billing import ACCOUNT, LINES, seller  # noqa: F401
from tests.test_intelligence import _evaluate
from tests.test_intelligence import _seed as seed_mentions

BASE = os.environ.get("UI_BASE_URL", "")
SCANNER = os.environ.get("UI_SCANNER_URL", "")
OUT = Path(os.environ.get("UI_OUT", "/tmp/ui"))  # noqa: S108
pytestmark = pytest.mark.skipif(not BASE, reason="UI_BASE_URL not set")

SIZES = {"desktop": (1280, 860), "laptop": (1040, 760), "phone": (390, 844)}
TABS = ("executive", "sentiment", "competition", "crisis", "audience", "press", "insights")
CLIENT = ["/start", "/dashboard", "/brands", "/brands/{brand}", "/brands/assistant",
          "/brands/assistant/{draft}",
          "/monitoring", "/mentions", "/mentions?view=replies", "/alerts",
          *[f"/analytics?tab={t}&period=7d" for t in TABS],
          "/reports", "/reports/{report}", "/sources", "/team", "/settings", "/subscription",
          "/account", "/print/analytics?brand={brand}&period=7d",
          "/print/one-page?report={onepage}"]
CONSOLE = ["/admin", "/admin/organizations", "/admin/organizations/{client}",
           "/admin/mentions?tenant={client}",
           "/admin/subscriptions", "/admin/connectors", "/admin/social", "/admin/collectors",
           "/admin/scanner", "/admin/agents", "/admin/queues", "/admin/nlp", "/admin/plans",
           "/admin/sectors", "/admin/team", "/admin/audit"]
PUBLIC = ["/login", "/register", "/forgot-password", "/reset-password?token=x",
          "/verify-email?token=x", "/invite?token=x", "/bot"]
SCANNER_PAGES = ["/collect", "/collect/{collection}", "/history"]
SCANNER_PUBLIC = ["/login", "/register"]

DRAFT = {
    "parent": {"name": "Djezzy", "aliases": [
        {"alias": "جازي", "script": "arabic", "kind": "transliteration"},
        {"alias": "djezy", "script": "latin", "kind": "misspelling"}]},
    "products": [{"name": "Djezzy Max", "confidence": "high", "aliases": [
        {"alias": "djezzi max", "script": "latin", "kind": "misspelling"}]}],
    "competitors": [{"name": "Ooredoo", "confidence": "low", "verify": True}],
    "context": [{"word": "forfait"}], "exclude": [{"word": "jazz"}]}

CHECK = (Path(__file__).parent / "ui_check.js").read_text()

TEXTS = [
    ("negative", "Panne de réseau depuis ce matin à Oran, aucun message officiel sur la page"),
    ("negative", "الشبكة مقطوعة منذ الصباح في وهران ولا أحد يجيب على خدمة الزبائن"),
    ("positive", "Très bon accueil en agence à Alger, problème réglé en dix minutes"),
    ("neutral", "L'opérateur annonce une nouvelle offre internet pour les étudiants"),
    ("positive", "العرض الجديد ممتاز والسعر مناسب جدا مقارنة بالمنافسين"),
]


def _story(tenant: uuid.UUID, brand: uuid.UUID, now: datetime) -> None:
    """One story relayed by sites and accounts over four days (chain of the Crisis tab)."""
    title = "Djezzy annonce une hausse des tarifs internet à partir de février"
    relays = [(96, "tsa-algerie.com", None, {}), (94, "algerie360.com", None, {}),
              (93, "Infos Oran", "facebook", {"reactions": 840, "comments": 312, "shares": 95}),
              (80, "echoroukonline.com", None, {}), (76, "elwatan.dz", None, {}),
              (50, "Tech DZ", "youtube", {"likes": 120, "comments": 46}),
              (40, "ennaharonline.com", None, {}),
              (4, "Consommateurs d'Algérie", "facebook", {"reactions": 61, "comments": 18})]
    with session_scope() as db:
        set_context(db, tenant_id=tenant, user_id=None)
        first = None
        for hours, who, network, engagement in relays:
            url = f"https://{'facebook.com' if network else who}/hausse-{hours}"
            m = Mention(id=uuid.uuid4(), tenant_id=tenant, brand_id=brand, entity_type="brand",
                        entity_name="Djezzy", url=url, canonical_url=url, title=title,
                        domain=f"{network}.com" if network else who, original_text=title
                        + (" https://tsa-algerie.com/hausse-96" if hours == 93 else ""),
                        snippet="", published_at=now - timedelta(hours=hours),
                        published_at_source="page_metadata", connector_version="1",
                        collection_method="third_party_provider" if network else "search_api",
                        connector="apify" if network else "serper", geo="dz",
                        verification_status="provider_record" if network else "feed_item",
                        platform=network, content_type="post" if network else None,
                        publisher=who if network else None, engagement=engagement or None,
                        duplicate_of=first if hours in (94, 76) else None,
                        content_hash=f"{hours:064d}")
            db.add(m)
            db.flush()
            first = first or m.id


def _world(make_user, owner_engine, monkeypatch) -> dict:
    """One client organisation with a bit of everything, and the AynPulse team."""
    owner = make_user(org="Client Démonstration SPA")
    b = owner.post("/api/v1/brands", json={"name": "Djezzy"}).json()["id"]
    owner.post(f"/api/v1/brands/{b}/products", json={"name": "Djezzy Max"})
    owner.post(f"/api/v1/brands/{b}/competitors", json={"name": "Ooredoo"})
    owner.post("/api/v1/monitoring-projects", json={
        "name": "Veille nationale", "brand_id": b, "languages": ["fr", "ar"],
        "status": "paused"})
    owner.post("/api/v1/sources", json={"kind": "website", "url": "http://10.0.0.1/actualites"})
    r = owner.post("/api/v1/alert-rules", json={"name": "Mentions négatives",
                                                "kind": "negative_mention"})
    assert r.status_code == 201, r.text
    now = datetime.now(UTC)
    ids = []
    for day in range(14):
        ids += seed_mentions(owner, b, 3, sentiment=TEXTS[day % 5][0],
                             published=now - timedelta(days=day, hours=3),
                             domains=("tsa-algerie.com", "echoroukonline.com", "elwatan.dz"),
                             topics=("réseau", "service client"))
    ids += seed_mentions(owner, b, 14, sentiment="negative", published=now - timedelta(hours=2),
                         domains=("a.dz", "b.dz", "c.dz", "d.dz"), escalation=6,
                         topics=("panne",))
    seed_mentions(owner, b, 5, sentiment="positive", entity="Ooredoo", etype="competitor",
                  published=now - timedelta(days=1), topics=("prix",))
    seed_channels(owner, b)
    tenant = uuid.UUID(owner.tenant_id)
    with session_scope() as db:
        set_context(db, tenant_id=tenant, user_id=None)
        for i, mid in enumerate(ids):
            m = db.get(Mention, uuid.UUID(mid))
            m.title, m.original_text = TEXTS[i % 5][1][:60], TEXTS[i % 5][1]
        task = AiTask(id=uuid.uuid4(), tenant_id=tenant, kind="respond_to_mention",
                      resolved_kind="respond_to_mention", status="waiting_approval",
                      params={"mention_id": ids[0]}, brand_id=uuid.UUID(b))
        db.add(task)
        db.flush()
        action = AiAction(id=uuid.uuid4(), tenant_id=tenant, task_id=task.id,
                          kind="use_response", status="pending_approval", risk="high",
                          requires_approval=True,
                          params={"mention_id": ids[0], "language": "fr",
                                  "reply": "Bonjour, nous sommes désolés pour cette panne."},
                          rationale={"mention_title": TEXTS[0][1]})
        db.add(action)
        db.flush()
        db.add(ApprovalRequest(id=uuid.uuid4(), tenant_id=tenant, action_id=action.id,
                               expires_at=now + timedelta(days=2)))
        draft = CatalogDraft(id=uuid.uuid4(), tenant_id=tenant, name="Djezzy", status="ready",
                             proposal=DRAFT)
        db.add(draft)
        draft_id = str(draft.id)
        db.commit()
    _story(tenant, uuid.UUID(b), now)
    _evaluate(owner)
    r = owner.post("/api/v1/reports", json={"kind": "weekly", "format": "html", "brand_id": b})
    monkeypatch.setattr(analytics_pdf, "render", lambda report: b"%PDF-1.7")
    one = owner.post("/api/v1/reports", json={
        "kind": "analytics", "format": "pdf", "template": "marketing",
        "query": f"period=30d&brand={b}"})
    assert one.status_code == 202, one.text
    drain()

    people = {"owner": owner, "analyst": join(owner, make_user(), "analyst"),
              "viewer": join(owner, make_user(), "viewer"),
              "billing": join(owner, make_user(), "billing"),
              "boss": make_user(org="AynPulse"), "support": make_user(org="AynPulse Support"),
              "newcomer": make_user(org="AynPulse Nouveau")}
    with owner_engine.begin() as c:
        for who, role in (("boss", "super_admin"), ("support", "support"),
                          ("newcomer", "technical_admin")):
            c.execute(text("UPDATE users SET platform_role = :r WHERE email = :e"),
                      {"r": role, "e": people[who].email})
        # Members of the client organisation only: the one created at sign-up goes.
        for who in ("analyst", "viewer", "billing"):
            c.execute(text("DELETE FROM memberships m USING users u WHERE u.id = m.user_id "
                           "AND u.email = :e AND m.tenant_id <> :t"),
                      {"e": people[who].email, "t": owner.tenant_id})
    codes = {w: _enable_mfa(people[w])[1][0] for w in ("boss", "support")}
    boss = people["boss"]
    owner.put("/api/v1/billing/account", json=ACCOUNT)
    sub = f"/api/v1/admin/tenants/{owner.tenant_id}/subscription"
    r2 = boss.patch(sub, json={"status": "active", "billing_interval": "month",
                               "currency": "DZD", "contract_amount_minor": 10_000_000,
                               "current_period_start": (now - timedelta(days=20)).isoformat(),
                               "current_period_end": (now + timedelta(days=10)).isoformat(),
                               "terms": "Engagement de douze mois. Préavis : 30 jours."})
    assert r2.status_code == 200, r2.text
    base = f"/api/v1/admin/tenants/{owner.tenant_id}/invoices"
    inv = [boss.post(base, json={"lines": LINES}).json()["id"] for _ in range(3)]
    for i in inv:
        assert boss.post(f"{base}/{i}/issue").status_code == 200
    boss.post(f"{base}/{inv[0]}/paid", json={"method": "ccp", "reference": "V-2026-118"})
    boss.post(f"{base}/{inv[1]}/void", json={"reason": "Erreur"})
    return {"people": people, "codes": codes, "brand": b, "report": r.json()["id"],
            "onepage": one.json()["id"], "draft": draft_id,
            "client": owner.tenant_id}


def _sign_in(browser, email: str, code: str | None = None, start: str = "/login"):
    ctx = browser.new_context(viewport={"width": 1280, "height": 860}, locale="fr-FR",
                              timezone_id="Africa/Algiers")
    ctx.add_cookies([{"name": "ri_locale", "value": "fr", "url": BASE}])
    p = ctx.new_page()
    p.goto(BASE + start)
    p.fill("input[type=email]", email)
    p.fill("input[type=password]", PASSWORD)
    p.click("button[type=submit]")
    if code:
        p.fill("input[autocomplete=one-time-code]", code)
        p.click("button[type=submit]")
    p.wait_for_url(lambda u: "/login" not in u, timeout=30_000)
    p.wait_for_selector("main h1", timeout=30_000)
    return p


def _scanner_agent(browser):
    """A collection agent who signs up on the Scanner and opens a collection."""
    ctx = browser.new_context(viewport={"width": 1280, "height": 860}, locale="fr-FR",
                              timezone_id="Africa/Algiers")
    ctx.add_cookies([{"name": "sc_locale", "value": "fr", "url": SCANNER}])
    p = ctx.new_page()
    p.goto(SCANNER + "/register")
    p.fill("input[autocomplete=name]", "Agent de collecte")
    p.fill("input[type=email]", f"agent{uuid.uuid4().hex[:8]}@example.dz")
    p.fill("input[type=password]", PASSWORD)
    p.click("button[type=submit]")
    p.wait_for_url("**/collect", timeout=30_000)
    p.click("main button")
    p.wait_for_url("**/collect/*", timeout=30_000)
    return p, p.url.rstrip("/").rsplit("/", 1)[1]


def _path(p) -> str:
    return p.url.removeprefix(BASE).split("?")[0]


def _open(p, path: str) -> str:
    p.goto(BASE + path)
    p.wait_for_load_state("networkidle")
    return p.inner_text("body")


@pytest.fixture
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        yield b
        b.close()


def test_interface(make_user, owner_engine, monkeypatch, seller, browser):  # noqa: F811
    from playwright.sync_api import TimeoutError as PlaywrightTimeout
    w = _world(make_user, owner_engine, monkeypatch)
    people = w["people"]
    OUT.mkdir(parents=True, exist_ok=True)

    # ---- access, through the real sign-in page
    owner = _sign_in(browser, people["owner"].email)
    assert _path(owner) == "/dashboard"
    assert "Administration" not in owner.inner_text("aside")
    for path in ("/admin", "/admin/audit", "/admin/queues", "/browser", "/audit"):
        assert "Accès réservé" in _open(owner, path), path
    _open(owner, "/billing")
    assert _path(owner) == "/subscription"

    billing = _sign_in(browser, people["billing"].email)
    assert _path(billing) == "/subscription"
    assert "Non inclus dans vos droits" in _open(billing, "/mentions")
    analyst = _sign_in(browser, people["analyst"].email)
    assert _path(analyst) == "/dashboard"
    assert "Non inclus dans vos droits" in _open(analyst, "/subscription")
    viewer = _sign_in(browser, people["viewer"].email)
    assert "Accès réservé" in _open(viewer, "/admin")

    newcomer = _sign_in(browser, people["newcomer"].email, start="/login?next=/account")
    assert _path(newcomer) == "/account"
    assert "deux étapes" in _open(newcomer, "/admin")          # no console without it
    support = _sign_in(browser, people["support"].email, w["codes"]["support"])
    assert _path(support) == "/admin"
    assert "Files d'attente" not in support.inner_text("aside")
    assert "Non inclus dans vos droits" in _open(support, "/admin/queues")
    boss = _sign_in(browser, people["boss"].email, w["codes"]["boss"])
    assert _path(boss) == "/admin"
    assert "Équipe interne" in boss.inner_text("aside")
    assert "Administration" in (_open(boss, "/dashboard"), boss.inner_text("aside"))[1]
    print("ACCESS OK")

    # ---- every page
    visitor = browser.new_context(viewport={"width": 1280, "height": 860}).new_page()
    spaces = [("client", owner, CLIENT, BASE), ("console", boss, CONSOLE, BASE),
              ("public", visitor, PUBLIC, BASE)]
    if SCANNER:
        agent, w["collection"] = _scanner_agent(browser)
        guest = browser.new_context(viewport={"width": 1280, "height": 860}).new_page()
        spaces += [("scanner", agent, SCANNER_PAGES, SCANNER),
                   ("scanner-public", guest, SCANNER_PUBLIC, SCANNER)]
    found, cases = [], 0
    for who, page, paths, base in spaces:
        now: list[dict] = []
        page.on("console", lambda m, now=now: now.append({"kind": "console", "note": m.text[:200]})
                if m.type == "error" else None)
        page.on("pageerror", lambda e, now=now: now.append({"kind": "crash", "note": str(e)[:200]}))
        page.on("response", lambda r, now=now: now.append(
            {"kind": "request", "note": f"{r.status} {r.url.removeprefix(BASE)}"[:200]})
            if r.status >= 400 else None)
        page.goto(base + "/login")
        for lang in ("fr", "ar", "en"):
            page.context.add_cookies([
                {"name": "ri_locale" if base == BASE else "sc_locale", "value": lang,
                 "url": base}])
            for theme in ("light", "dark"):
                page.evaluate("(t) => localStorage.setItem('ap_theme', t)", theme)
                for path in paths:
                    # The one-page report is written in its own language, not the reader's.
                    if path.startswith("/print/one-page") and lang != "fr":
                        continue
                    url = path.format(**{k: v for k, v in w.items() if isinstance(v, str)})
                    now.clear()
                    page.set_viewport_size(dict(zip(("width", "height"), SIZES["desktop"],
                                                    strict=True)))
                    page.goto(base + url)
                    with contextlib.suppress(PlaywrightTimeout):     # a page that polls
                        page.wait_for_load_state("networkidle", timeout=8_000)
                    if path.startswith("/print"):
                        with contextlib.suppress(PlaywrightTimeout):
                            page.wait_for_selector("[data-report-ready='1']", timeout=20_000)
                    for size in SIZES if not path.startswith("/print") else ("desktop",):
                        page.set_viewport_size(dict(zip(("width", "height"), SIZES[size],
                                                        strict=True)))
                        page.wait_for_timeout(250)
                        cases += 1
                        for f in [*page.evaluate(CHECK, lang), *now]:
                            found.append({"page": f"{who}:{path}", "lang": lang, "theme": theme,
                                          "size": size, **f})
                        now.clear()
                        if size == "laptop":              # checked, not photographed
                            continue
                        slug = re.sub(r"[^\w-]+", "-", path.replace("period=7d", "")
                                      .replace("/", "_")).strip("-_") or "home"
                        if "tab=crisis" in path and lang == "fr" and size == "desktop":
                            # The other reading of a story must replace the first drawing.
                            page.get_by_role("button", name="Par date").click()
                            page.wait_for_timeout(400)
                        page.screenshot(path=OUT / f"{who}-{slug}-{lang}-{theme}-{size}.jpg",
                                        type="jpeg", quality=55, full_page=True)
    (OUT / "report.json").write_text(json.dumps(found, ensure_ascii=False, indent=1))
    print(f"{cases} cases, {len(found)} findings, {time.strftime('%H:%M')}")
    grouped: dict[tuple, list[str]] = {}
    for f in found:
        grouped.setdefault((f["kind"], f.get("el", ""), f["note"]), []).append(
            f"{f['page']}·{f['lang']}·{f['theme'][0]}·{f['size'][0]}")
    for (kind, el, note), where in sorted(grouped.items()):
        print(f"UI| {kind} | {note} | {el} | {len(where)}x {', '.join(where[:3])}")
    hard = [f for f in found if f["kind"] in ("crash", "page-too-wide", "outside", "overlap",
                                              "raw-key", "contrast", "no-name")
            or f["kind"] in ("english-in-french", "french-in-english")
            and not f["page"].startswith("console:")
            or f["kind"] == "request" and f["note"].startswith("5")]
    if os.environ.get("UI_STRICT") == "1":
        assert not hard, f"{len(hard)} blocking findings, see the UI| lines"
