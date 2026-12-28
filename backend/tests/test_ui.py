"""The real application in a real browser (CI job "interface"): sign-in and access per role,
then every page in French, Arabic and English, light and dark, phone and desktop.

Runs only when UI_BASE_URL points at a running front end on the same database. The page checks
look for what a person would see: a page wider than the screen, controls on top of each other,
cut text, unreadable contrast, controls without a name, text left in another language, failed
requests and browser errors. Findings go to UI_OUT/report.json with one screenshot per case."""

import json
import os
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import text

from app.core import totp
from app.db.models import AiAction, AiTask, ApprovalRequest, Mention
from app.db.session import session_scope, set_context
from tests.conftest import PASSWORD, drain, join
from tests.test_account_security import _enable_mfa
from tests.test_analytics_filters import _seed as seed_channels
from tests.test_billing import ACCOUNT, LINES, seller  # noqa: F401
from tests.test_intelligence import _evaluate
from tests.test_intelligence import _seed as seed_mentions

BASE = os.environ.get("UI_BASE_URL", "")
OUT = Path(os.environ.get("UI_OUT", "/tmp/ui"))
pytestmark = pytest.mark.skipif(not BASE, reason="UI_BASE_URL not set")

SIZES = {"phone": (390, 844), "desktop": (1280, 860)}
TABS = ("executive", "sentiment", "competition", "crisis", "press", "insights")
CLIENT = ["/start", "/dashboard", "/brands", "/brands/{brand}", "/brands/assistant",
          "/monitoring", "/coverage", "/mentions", "/mentions?view=replies", "/alerts",
          *[f"/analytics?tab={t}&period=7d" for t in TABS],
          "/reports", "/reports/{report}", "/sources", "/team", "/settings", "/subscription",
          "/account"]
CONSOLE = ["/admin", "/admin/organizations", "/admin/organizations/{client}",
           "/admin/subscriptions", "/admin/connectors", "/admin/social", "/admin/collectors",
           "/admin/scanner", "/admin/agents", "/admin/queues", "/admin/nlp", "/admin/plans",
           "/admin/sectors", "/admin/team", "/admin/audit"]
PUBLIC = ["/login", "/register", "/forgot-password"]

CHECK = r"""(lang) => {
  const out = [], vw = document.documentElement.clientWidth;
  const add = (kind, el, note) => out.push({kind, note: String(note).slice(0, 160),
    el: el ? (el.tagName.toLowerCase() + '.' + String(el.className.baseVal ?? el.className)).slice(0, 110) : ''});
  const seen = (el) => { const r = el.getBoundingClientRect(), s = getComputedStyle(el);
    return r.width > 1 && r.height > 1 && s.visibility !== 'hidden' && +s.opacity > 0.05; };
  const up = (el, f) => { for (let e = el; e && e !== document.documentElement; e = e.parentElement) if (f(e)) return e; };
  const scrolls = (el) => up(el.parentElement, (e) => /auto|scroll|hidden|clip/.test(getComputedStyle(e).overflowX));
  const name = (el) => (el.innerText || el.value || el.getAttribute('aria-label') || '').trim().replace(/\s+/g, ' ').slice(0, 50);
  const all = [...document.body.querySelectorAll('*')].filter(seen);
  if (document.documentElement.scrollWidth > vw + 1) {
    add('page-too-wide', null, document.documentElement.scrollWidth + ' > ' + vw);
  }
  for (const el of all) {
    const r = el.getBoundingClientRect();
    if ((r.right > vw + 2 || r.left < -2) && !scrolls(el) && !up(el, (e) => getComputedStyle(e).position === 'fixed')) add('outside', el, name(el));
  }
  const ctl = all.filter((e) => e.matches('button,a,input,select,textarea') && !up(e, (x) => ['fixed', 'sticky'].includes(getComputedStyle(x).position)));
  for (let i = 0; i < ctl.length; i++) for (let j = i + 1; j < ctl.length; j++) {
    if (ctl[i].contains(ctl[j]) || ctl[j].contains(ctl[i])) continue;
    const a = ctl[i].getBoundingClientRect(), b = ctl[j].getBoundingClientRect();
    const w = Math.min(a.right, b.right) - Math.max(a.left, b.left), h = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
    if (w > 3 && h > 3 && !scrolls(ctl[i])) add('overlap', ctl[i], name(ctl[i]) + ' / ' + name(ctl[j]));
  }
  for (const el of all) {
    if (el.matches('input,select,textarea,svg,svg *,canvas,pre')) continue;
    const s = getComputedStyle(el), own = [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim());
    if (!own || s.display === 'inline' || el.classList.contains('sr-only')) continue;
    if (el.scrollWidth > el.clientWidth + 2 && !el.title && !/auto|scroll/.test(s.overflowX)) add('cut-text', el, name(el));
  }
  for (const el of all) if (el.matches('button,a,input:not([type=hidden]),select,textarea')) {
    const id = el.id && document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
    if (!((el.innerText || '').trim() || el.getAttribute('aria-label') || el.getAttribute('aria-labelledby') || el.title || id || el.closest('label') || el.querySelector('title,img[alt]')))
      add('no-name', el, el.outerHTML.slice(0, 150));
  }
  const rgb = (c) => { const m = c.match(/[\d.]+/g); return m ? [+m[0], +m[1], +m[2], m[3] === undefined ? 1 : +m[3]] : [0, 0, 0, 0]; };
  const lum = (c) => { const f = c.slice(0, 3).map((v) => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * f[0] + .7152 * f[1] + .0722 * f[2]; };
  const over = (t, u) => [0, 1, 2].map((i) => t[i] * t[3] + u[i] * (1 - t[3])).concat(1);
  const ground = (el) => { const st = []; let e = el;
    for (; e; e = e.parentElement) { const s = getComputedStyle(e); if (s.backgroundImage !== 'none' && e !== document.body) return null;
      const c = rgb(s.backgroundColor); if (c[3] > 0) { st.push(c); if (c[3] === 1) break; } }
    return st.reverse().reduce((u, c) => over(c, u), [255, 255, 255, 1]); };
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (w.nextNode()) {
    const txt = w.currentNode.textContent.trim(), el = w.currentNode.parentElement;
    if (!txt || !el || !seen(el) || el.closest('script,style,noscript,svg,.sr-only')) continue;
    if (/^[a-z]+[A-Za-z0-9_]*(\.[A-Za-z0-9_]+)+$/.test(txt) && !el.closest('code,[dir],.font-mono') && !/\.(dz|com|fr|net|org)$/.test(txt)) add('raw-key', el, txt);
    const foreign = !el.closest('code,[dir=ltr],[dir=auto],bdi,.font-mono,[lang],select,textarea');
    if (foreign && lang === 'ar' && /[A-Za-zÀ-ÿ]{3,}/.test(txt)) add('latin-in-arabic', el, txt);
    if (foreign && lang === 'fr' && /\b(the|and|with|your|this|from|for|are|not)\b/i.test(txt)) add('english-in-french', el, txt);
    if (foreign && lang === 'en' && /\b(les|des|une|pour|avec|votre|vos|dans|est|sur)\b/i.test(txt)) add('french-in-english', el, txt);
    const bg = ground(el); if (!bg || el.closest('[disabled],[aria-disabled=true]')) continue;
    const s = getComputedStyle(el), fg = over(rgb(s.color), bg), a = lum(fg), b = lum(bg);
    const ratio = (Math.max(a, b) + .05) / (Math.min(a, b) + .05), big = parseFloat(s.fontSize) >= 18.6 && +s.fontWeight >= 600 || parseFloat(s.fontSize) >= 24;
    if (ratio < (big ? 3 : 4.5)) add('contrast', el, ratio.toFixed(2) + ' ' + txt.slice(0, 40));
  }
  return out;
}"""

TEXTS = [
    ("negative", "Panne de réseau depuis ce matin à Oran, aucun message officiel sur la page"),
    ("negative", "الشبكة مقطوعة منذ الصباح في وهران ولا أحد يجيب على خدمة الزبائن"),
    ("positive", "Très bon accueil en agence à Alger, problème réglé en dix minutes"),
    ("neutral", "L'opérateur annonce une nouvelle offre internet pour les étudiants"),
    ("positive", "العرض الجديد ممتاز والسعر مناسب جدا مقارنة بالمنافسين"),
]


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
    owner.get("/api/v1/alert-rules")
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
                                  "text": "Bonjour, nous sommes désolés pour cette panne."},
                          rationale={"mention_title": TEXTS[0][1]})
        db.add(action)
        db.flush()
        db.add(ApprovalRequest(id=uuid.uuid4(), tenant_id=tenant, action_id=action.id,
                               expires_at=now + timedelta(days=2)))
        db.commit()
    _evaluate(owner)
    r = owner.post("/api/v1/reports", json={"kind": "weekly", "format": "html", "brand_id": b})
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
    found, cases = [], 0
    for who, page, paths in (("client", owner, CLIENT), ("console", boss, CONSOLE),
                             ("public", visitor, PUBLIC)):
        now: list[dict] = []
        page.on("console", lambda m, now=now: now.append({"kind": "console", "note": m.text[:200]})
                if m.type == "error" else None)
        page.on("pageerror", lambda e, now=now: now.append({"kind": "crash", "note": str(e)[:200]}))
        page.on("response", lambda r, now=now: now.append(
            {"kind": "request", "note": f"{r.status} {r.url.removeprefix(BASE)}"[:200]})
            if r.status >= 400 else None)
        page.goto(BASE + "/login")
        for lang in ("fr", "ar", "en"):
            page.context.add_cookies([{"name": "ri_locale", "value": lang, "url": BASE}])
            for theme in ("light", "dark"):
                page.evaluate("(t) => localStorage.setItem('ap_theme', t)", theme)
                for path in paths:
                    url = path.format(**{k: w[k] for k in ("brand", "report", "client")})
                    now.clear()
                    page.set_viewport_size(dict(zip(("width", "height"), SIZES["desktop"],
                                                    strict=True)))
                    page.goto(BASE + url)
                    try:
                        page.wait_for_load_state("networkidle", timeout=8_000)
                    except Exception:  # noqa: BLE001 — a page that polls is still checked
                        pass
                    for size in ("desktop", "phone"):
                        page.set_viewport_size(dict(zip(("width", "height"), SIZES[size],
                                                        strict=True)))
                        page.wait_for_timeout(250)
                        cases += 1
                        for f in [*page.evaluate(CHECK, lang), *now]:
                            found.append({"page": path, "lang": lang, "theme": theme,
                                          "size": size, **f})
                        now.clear()
                        slug = path.strip("/").replace("/", "_").replace("?", "-").replace(
                            "{", "").replace("}", "").replace("&period=7d", "") or "home"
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
                                              "raw-key")
            or f["kind"] == "request" and f["note"].startswith("5")]
    if os.environ.get("UI_STRICT") == "1":
        assert not hard, f"{len(hard)} blocking findings, see the UI| lines"
