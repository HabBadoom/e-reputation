"""One-page insight reports (templates "marketing" and "sales", app/reports/one_page.py)."""

import hashlib
import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
from pydantic import SecretStr

from app.core.config import get_settings
from app.db.models import Competitor, Mention, MentionAnalysis, Product
from app.db.session import session_scope, set_context
from app.nlp.llm import LLMResult
from app.reports import analytics_pdf, one_page
from tests.conftest import drain

NOW = datetime.now(UTC).replace(microsecond=0)


def _add(db, tenant, brand, text, *, days, sentiment, geo="dz", topics=("prix",),
         entity="Djezzy", etype="brand", intents=()):
    url = f"https://x.dz/{uuid.uuid4().hex[:12]}"
    m = Mention(id=uuid.uuid4(), tenant_id=tenant, brand_id=brand, entity_type=etype,
                entity_name=entity, url=url, canonical_url=url, domain="facebook.com",
                title=None, original_text=text, snippet="",
                published_at=NOW - timedelta(days=days), published_at_source="page_metadata",
                collected_at=NOW - timedelta(days=days),
                collection_method="third_party_provider", connector="apify",
                connector_version="1", verification_status="feed_item", platform="facebook",
                content_type="comment", raw={}, author_external_id="karim.dz",
                engagement={"likes": 3}, geo=geo,
                content_hash=hashlib.sha256(url.encode()).hexdigest())
    db.add(m)
    db.flush()
    db.add(MentionAnalysis(mention_id=m.id, tenant_id=tenant, status="done", sentiment=sentiment,
                           language="fr", about_target="yes", emotions=[], topics=list(topics),
                           intents=list(intents), sarcasm="no", agreement=1.0, analysed_at=NOW))


@pytest.fixture
def setup(make_user, monkeypatch):
    api = make_user()
    b = api.post("/api/v1/brands", json={"name": "Djezzy"}).json()["id"]
    tenant, brand = uuid.UUID(api.tenant_id), uuid.UUID(b)
    with session_scope() as db:
        set_context(db, tenant_id=tenant, user_id=None)
        for i in range(14):
            _add(db, tenant, brand, "Le réseau Djezzy coupe tout le temps, @karim.dz appelle "
                 "le 0555 12 34 56 ou https://x.dz/promo", days=2 + i % 10,
                 sentiment="negative" if i < 8 else "neutral")
        for i in range(8):
            _add(db, tenant, brand, "Le nouveau forfait Djezzy est vraiment bien",
                 days=3 + i, sentiment="positive", topics=("forfait",))
        _add(db, tenant, brand, "Djezzy is great in Paris", days=2, sentiment="positive",
             geo="foreign")
        _add(db, tenant, brand, "Mobilis marche mieux", days=4, sentiment="positive",
             entity="Mobilis", etype="competitor")
    seen = {}

    def fake_render(report):
        seen["url"] = analytics_pdf.page_url(report)
        return b"%PDF-1.7 one page"

    monkeypatch.setattr(analytics_pdf, "render", fake_render)
    api.brand_id = b
    api.seen = seen
    return api


def _post(api, **kw):
    body = {"kind": "analytics", "format": "pdf", "template": "marketing",
            "query": f"period=30d&brand={api.brand_id}", **kw}
    return api.post("/api/v1/reports", json=body)


def test_validation(setup, make_user):
    api = setup
    for period in ("24h", "7d"):
        assert _post(api, query=f"period={period}&brand={api.brand_id}").status_code == 422
    assert _post(api, query="period=30d").status_code == 422                 # no brand
    assert _post(api, sections=["executive"]).status_code == 422
    assert _post(api, kind="custom").status_code == 422
    assert _post(api, query=f"period=custom&start=2024-01-01&end=2026-12-01"
                 f"&brand={api.brand_id}").status_code == 422             # over 366 days
    other = make_user()
    ob = other.post("/api/v1/brands", json={"name": "Autre"}).json()["id"]
    assert _post(api, query=f"period=30d&brand={ob}").status_code == 404
    r = _post(api).json()
    assert other.get(f"/api/v1/reports/{r['id']}/one-page").status_code == 404


def test_marketing_report_without_ai(setup):
    api = setup
    r = _post(api)
    assert r.status_code == 202, r.text
    rep = r.json()
    assert rep["template"] == "marketing"
    drain()
    done = api.get(f"/api/v1/reports/{rep['id']}").json()
    assert done["status"] == "ready", done
    assert done["filename"].startswith("djezzy-one-page-marketing-")
    assert api.seen["url"].endswith(f"/print/one-page?report={rep['id']}&server=1")
    d = api.get(f"/api/v1/reports/{rep['id']}/one-page").json()
    # Whole days ending yesterday, frozen in the report.
    tz_today = datetime.now(one_page.tz()).date()
    assert d["period"]["end"] == (tz_today - timedelta(days=1)).isoformat()
    assert date.fromisoformat(d["period"]["end"]) - date.fromisoformat(d["period"]["start"]) \
        == timedelta(days=29)
    assert d["mode"] == "signals" and d["ai"] is None            # no AI in tests
    kpis = {k["label"]: k for k in d["kpis"]}
    # Zone absent = Algeria: the Paris mention is not counted; each KPI = its mentions.
    assert kpis["mentions"]["value"] == 22
    q = [("brand_id", api.brand_id),
         ("start", f"{d['period']['start']}T00:00:00"),
         ("end", f"{(date.fromisoformat(d['period']['end']) + timedelta(days=1))}T00:00:00"),
         ("zone", "dz")]
    total = api.get("/api/v1/analytics/drilldown", params=q).json()["total"]
    assert total == 22
    analysed = api.get("/api/v1/analytics/drilldown", params=q + [
        ("d_sentiment", s) for s in kpis["nss"]["drill"]["sentiments"]]).json()["total"]
    assert analysed == kpis["nss"]["sample"] == 22
    assert d["comparison_available"] is False                    # history shorter than N-1
    assert kpis["mentions"]["change"] is None
    assert {e["entity"] for e in d["visuals"]["sov"]} == {"Djezzy", "Mobilis"}
    assert sum(e["pct"] for e in d["visuals"]["sov"]) == 100.0      # percentages, not x100
    assert kpis["share_of_voice"]["value"] == round(100 * 22 / 23, 1)


def test_short_history_gives_levels_not_changes():
    def c(kind, tone="info", n=30, **p):
        return {"kind": kind, "tone": tone, "mentions": n, "params": {**p, "n": n}, "drill": None,
                "url": None, "group": kind, "score": 1.0}

    got = one_page.absolute([
        c("volume_up", pct=1065, n=233, prev=20), c("sov_up", "opportunity", points=62, pct=79),
        c("nss_up", "opportunity", points=31.7, nss=-6.8, prev=-38.5),
        c("topic_rising", topic="prix", n=18, prev=1, neg_pct=11),
        c("complaints", "risk", n=6, prev=1, pct=3), c("threats", "risk", n=2)])
    assert [(x["kind"], x["tone"], x["params"]) for x in got] == [
        ("sov_level", "opportunity", {"pct": 79}), ("nss_level", "info", {"nss": -6.8}),
        ("topic_main", "info", {"topic": "prix", "n": 18, "neg_pct": 11}),
        ("complaints_level", "risk", {"n": 6}), ("threats", "risk", {"n": 2})]


def test_sector_keeps_the_brand_or_compares_its_products(setup):
    """The brand's only sector is the whole brand; one of two sectors is its products."""
    api = setup
    cat = [s["id"] for g in api.get("/api/v1/sector-catalog").json() for s in g["sectors"]][:2]
    url = f"/api/v1/brands/{api.brand_id}"
    first = api.post(f"{url}/sectors", json={"catalog_id": cat[0]}).json()["id"]
    # Straight into the database: the API would also have the zone of the mentions read again.
    with session_scope() as db:
        set_context(db, tenant_id=uuid.UUID(api.tenant_id), user_id=None)
        own = {"tenant_id": uuid.UUID(api.tenant_id), "brand_id": uuid.UUID(api.brand_id)}
        db.add(Product(**own, name="Djezzy Max", sector_id=uuid.UUID(first)))
        db.add(Competitor(**own, name="Mobilis"))
        for i in range(12):
            _add(db, uuid.UUID(api.tenant_id), uuid.UUID(api.brand_id), "Djezzy Max arrive",
                 days=2 + i, sentiment="neutral", entity="Djezzy Max", etype="product")

    def page(**kw):
        rep = _post(api, query=f"period=30d&brand={api.brand_id}&sector={first}", **kw).json()
        drain()
        return api.get(f"/api/v1/reports/{rep['id']}/one-page").json()

    d = page()
    assert d["total"] == 22 + 12 and d["products_only"] is False and len(d["sectors"]) == 1
    assert d["kpis"][2]["available"] and any(e["is_brand"] for e in d["visuals"]["sov"])

    api.post(f"{url}/sectors", json={"catalog_id": cat[1]})
    d = page()
    assert d["total"] == 12 and d["products_only"] is True
    assert d["kpis"][2]["value"] == 92.3                        # 12 against 1 for Mobilis
    brand = next(e for e in d["visuals"]["sov"] if e["is_brand"])
    assert brand["v"] == 12 and brand["drill"] == {"entity_types": ["product"]}
    sales = page(template="sales")
    assert sales["kpis"][4]["value"] == 92.3 and "own" not in sales["kpis"][4]
    rivals = next(p for p in sales["visuals"]["panels"] if p["key"] == "rivals")["rows"]
    assert [(r["label"], r["v"]) for r in rivals] == [("Djezzy", 12), ("Mobilis", 1)]


def test_insufficient_sample_no_score_no_ai(make_user, monkeypatch):
    api = make_user()
    b = api.post("/api/v1/brands", json={"name": "Djezzy"}).json()["id"]
    with session_scope() as db:
        set_context(db, tenant_id=uuid.UUID(api.tenant_id), user_id=None)
        for i in range(3):
            _add(db, uuid.UUID(api.tenant_id), uuid.UUID(b), "Djezzy ok", days=2 + i,
                 sentiment="positive")
    monkeypatch.setattr(analytics_pdf, "render", lambda report: b"%PDF")
    calls = []
    monkeypatch.setattr("app.nlp.llm.get_provider", lambda: calls.append(1))
    r = api.post("/api/v1/reports", json={"kind": "analytics", "format": "pdf",
                                          "template": "marketing",
                                          "query": f"period=30d&brand={b}"}).json()
    drain()
    d = api.get(f"/api/v1/reports/{r['id']}/one-page").json()
    assert d["insufficient"] is True and d["ai"] is None and calls == []
    assert {k["label"]: k for k in d["kpis"]}["nss"]["value"] is None


class FakeLLM:
    name = "fake"
    calls = 0

    def complete_json(self, **kw):
        FakeLLM.calls += 1
        assert kw["schema_name"] == "onepage_marketing" and "<data>" in kw["user"]
        assert "Data Analysis" in kw["system"] and "LECTEUR : directeur marketing" in kw["system"]
        ok = {"title": "Le réseau déçoit", "text": "Les clients se plaignent de coupures.",
              "facts": ["F1"], "mentions": [0, 1]}
        return LLMResult({
            "verdict": "La qualité du réseau pèse sur l'image.",
            "summary": ["Les coupures dominent.", "Le forfait plaît.", "Hausse de 987 %."],
            "insights": [
                {**ok, "so_what": "Risque d'image.", "tone": "risk"},
                {**ok, "title": "Inventé", "text": "Les mentions ont bondi de 987 %.",
                 "so_what": "x", "tone": "risk"},                    # invented number
                {**ok, "title": "Sans preuve", "facts": ["F99"], "mentions": [500],
                 "so_what": "x", "tone": "watch"},                   # unknown evidence
            ],
            "weak_signals": [], "opportunities": [{**ok, "title": "Forfait apprécié"}],
            "risks": [],
            "recommendations": [{"action": "Communiquer sur les travaux réseau.",
                                 "why": "Les coupures reviennent.", "area": "communication",
                                 "priority": "high", "horizon": "now", "facts": ["F1"],
                                 "mentions": []}],
        }, "fake", 10, 10)


def test_marketing_report_with_ai_checked(setup, monkeypatch):
    api = setup
    monkeypatch.setattr(get_settings(), "openai_api_key", SecretStr("sk-test"))
    monkeypatch.setattr(get_settings(), "nlp_models", ["test-model"])
    monkeypatch.setattr("app.nlp.llm.get_provider", lambda: FakeLLM())
    FakeLLM.calls = 0
    rep = _post(api, locale="fr").json()
    drain()
    d = api.get(f"/api/v1/reports/{rep['id']}/one-page").json()
    assert d["mode"] == "ai", d
    ai = d["ai"]
    assert ai["verdict"] == "La qualité du réseau pèse sur l'image."
    assert ai["summary"] == ["Les coupures dominent.", "Le forfait plaît."]   # 987 % dropped
    assert [i["title"] for i in ai["insights"]] == ["Le réseau déçoit"]
    assert len(ai["recommendations"]) == 1 and ai["opportunities"][0]["facts"] == ["F1"]
    ids = ai["insights"][0]["mentions"]
    assert len(ids) == 2 and all(uuid.UUID(i) for i in ids)
    # Verbatims: the mention's own text, anonymised.
    texts = [v["text"] for v in d["verbatims"].values()]
    assert texts and all("@karim" not in x and "0555" not in x and "https://" not in x
                         and "karim.dz" not in x for x in texts)
    assert FakeLLM.calls == 1
    _post(api, locale="fr")
    drain()
    assert FakeLLM.calls == 1                       # same data: the checked answer is cached


def test_report_waits_when_too_many_calls_were_made(setup, monkeypatch):
    from app.modules.analytics import insights
    from app.nlp.llm import LLMError
    api, pauses, answers = setup, [], []

    class Busy(FakeLLM):
        def complete_json(self, **kw):
            answers.append(1)
            if len(answers) == 1:
                raise LLMError("rate_limited", fatal=True, retry_after=12)
            return super().complete_json(**kw)

    monkeypatch.setattr(get_settings(), "openai_api_key", SecretStr("sk-test"))
    monkeypatch.setattr(get_settings(), "nlp_models", ["test-model"])
    monkeypatch.setattr("app.nlp.llm.get_provider", lambda: Busy())
    monkeypatch.setattr(insights.time, "sleep", pauses.append)
    rep = _post(api, locale="fr").json()
    drain()
    assert api.get(f"/api/v1/reports/{rep['id']}/one-page").json()["mode"] == "ai"
    assert 12 in pauses and len(answers) == 2


def test_fit_cuts_at_a_sentence_or_between_words():
    assert one_page.fit("Une phrase. Une autre phrase bien plus longue que la limite.", 20) \
        == "Une phrase."
    assert one_page.fit("Un texte sans point qui dépasse la limite", 18) == "Un texte sans…"
    assert one_page.numbers_ok("La 5G progresse", {"5"})
    assert not one_page.numbers_ok("Hausse de 40 %", {"5"})


def test_evidence_codes_never_reach_the_reader():
    """"[F16]" in a text is removed; it is not an invented figure that drops the item."""
    facts = [{"id": "F2", "label": "mentions", "value": 40, "previous": None, "change": None}]
    item = {"title": "Le prix revient (F2)", "text": "Le prix est un frein. [F2, F16]",
            "facts": ["F2"], "mentions": []}
    raw = {"verdict": "Le prix freine [F12].", "summary": ["Prix trop élevé. [3, 7]"],
           "insights": [{**item, "so_what": "Expliquer le prix [F2].", "tone": "risk"}],
           "weak_signals": [], "opportunities": [], "risks": [item],
           "recommendations": [{"action": "Expliquer le prix.", "why": "Il gêne [F2; F9].",
                                "area": "price", "priority": "high", "horizon": "now",
                                "facts": ["F2"], "mentions": []}],
           "objections": [{"title": "Prix", "text": "Trop cher. [F3]", "quote_id": 0}]}
    a = one_page.check_answer(raw, "sales", facts, 2, set())
    assert a["verdict"] == "Le prix freine." and a["summary"] == ["Prix trop élevé."]
    assert a["insights"][0]["title"] == "Le prix revient"
    assert a["insights"][0]["so_what"] == "Expliquer le prix."
    assert a["risks"][0]["text"] == "Le prix est un frein."
    assert a["recommendations"][0]["why"] == "Il gêne."
    assert a["objections"][0]["text"] == "Trop cher."
    assert one_page.prose("Fiat 500 (2026) à 40 %", 99) == "Fiat 500 (2026) à 40 %"


# --- Sales ----------------------------------------------------------------------------------

@pytest.fixture
def sales(setup):
    api = setup
    tenant, brand = uuid.UUID(api.tenant_id), uuid.UUID(api.brand_id)
    with session_scope() as db:
        set_context(db, tenant_id=tenant, user_id=None)
        for i in range(4):
            _add(db, tenant, brand, "Djezzy c'est combien la puce ?", days=2 + i,
                 sentiment="neutral", intents=("purchase_intent",))
        _add(db, tenant, brand, "Djezzy nadra matel9ahach f Oran", days=3, sentiment="negative",
             intents=("complaint",))
        _add(db, tenant, brand, "Mobilis service client nul", days=5, sentiment="negative",
             entity="Mobilis", etype="competitor", intents=("support_dissatisfaction",))
    return api


def test_sales_validation(sales):
    assert _post(sales, template="sales").status_code == 202
    assert _post(sales, template="finance").status_code == 422


def test_sales_report_kpis_match_their_drilldowns(sales):
    api = sales
    rep = _post(api, template="sales").json()
    drain()
    done = api.get(f"/api/v1/reports/{rep['id']}").json()
    assert done["status"] == "ready", done
    assert done["filename"].startswith("djezzy-one-page-sales-")
    d = api.get(f"/api/v1/reports/{rep['id']}/one-page").json()
    assert d["template"] == "sales" and d["mode"] == "signals"
    kpis = {k["label"]: k for k in d["kpis"]}
    assert list(kpis) == ["demand_signals", "purchase_intents", "frictions", "products_nss",
                          "share_of_voice"]
    q = [("brand_id", api.brand_id),
         ("start", f"{d['period']['start']}T00:00:00"),
         ("end", f"{(date.fromisoformat(d['period']['end']) + timedelta(days=1))}T00:00:00"),
         ("zone", "dz")]

    def drilled(params):
        return api.get("/api/v1/analytics/drilldown", params=q + params).json()["total"]

    assert kpis["purchase_intents"]["value"] == 4 == drilled([("d_intent", "purchase_intent")])
    assert kpis["frictions"]["value"] == 1 == drilled(
        [("d_intent", i) for i in kpis["frictions"]["drill"]["intents"]])
    # Comments: the 4 purchase intents, "matel9ahach" (availability) and the 14 of the base
    # set whose link ends in "/promo" (promotion).
    assert kpis["demand_signals"]["value"] == 19 == drilled(
        [("d_demand", k) for k in kpis["demand_signals"]["drill"]["demands"]])
    assert kpis["products_nss"]["available"] is False
    assert kpis["products_nss"]["reason"] == "no_product"
    panels = {p["key"]: p["rows"] for p in d["visuals"]["panels"]}
    assert set(panels) == {"demand", "products", "wilayas", "rivals"}
    demand = {r["key"]: r["v"] for r in panels["demand"]}
    assert demand["purchase"] == 4 and demand["availability"] == 1
    assert {r["key"] for r in panels["rivals"]} == {"Djezzy", "Mobilis"}


class FakeSalesLLM:
    calls = 0

    def complete_json(self, **kw):
        FakeSalesLLM.calls += 1
        assert kw["schema_name"] == "onepage_sales"
        assert "LECTEUR : directeur commercial" in kw["system"]
        import json as _json
        raw = kw["user"].removeprefix("<data>\n").removesuffix("\n</data>")
        sample = _json.loads(raw)["sample"]
        q = next(x["id"] for x in sample if x["about"] == "brand")   # an objection quotes the brand
        ok = {"title": "Demande de puces", "text": "Des clients demandent le prix.",
              "facts": ["F2"], "mentions": [0]}
        return LLMResult({
            "verdict": "La demande s'exprime surtout sur le prix.",
            "summary": ["Le prix revient.", "La disponibilité inquiète.", "Le réseau déçoit."],
            "insights": [{**ok, "so_what": "Afficher les prix.", "tone": "opportunity"}],
            "weak_signals": [], "opportunities": [], "risks": [],
            "objections": [
                {"title": "Rupture signalée", "text": "Des clients ne trouvent pas la puce.",
                 "quote_id": q, "facts": ["F1"], "mentions": []},
                {"title": "Sans verbatim", "text": "x", "quote_id": 999,
                 "facts": [], "mentions": []},                       # unknown quote
            ],
            "recommendations": [{"action": "Afficher les prix en point de vente.",
                                 "why": "La question revient.", "area": "price",
                                 "priority": "high", "horizon": "now", "facts": ["F2"],
                                 "mentions": []}],
        }, "fake", 10, 10)


def test_sales_report_with_ai_objections_checked(sales, monkeypatch):
    api = sales
    monkeypatch.setattr(get_settings(), "openai_api_key", SecretStr("sk-test"))
    monkeypatch.setattr(get_settings(), "nlp_models", ["test-model"])
    monkeypatch.setattr("app.nlp.llm.get_provider", lambda: FakeSalesLLM())
    FakeSalesLLM.calls = 0
    rep = _post(api, template="sales", locale="fr").json()
    drain()
    d = api.get(f"/api/v1/reports/{rep['id']}/one-page").json()
    assert d["mode"] == "ai", d
    obj = d["ai"]["objections"]
    assert [o["title"] for o in obj] == ["Rupture signalée"]
    assert uuid.UUID(obj[0]["quote"]) and obj[0]["quote"] in d["verbatims"]
    assert d["ai"]["recommendations"][0]["area"] == "price"


def test_sales_answer_rests_on_the_brand():
    facts = [{"id": "F1", "label": "frictions", "value": 3, "previous": None, "change": None}]
    rec = {"action": "Renforcer la présence en rayon.", "why": "Des clients la cherchent.",
           "area": "network", "priority": "high", "horizon": "now", "facts": []}
    raw = {"verdict": "La demande existe.", "summary": [], "insights": [], "weak_signals": [],
           "opportunities": [{"title": "Clients déçus d'un concurrent", "text": "Ils le disent.",
                              "facts": [], "mentions": [2, 3]}],
           "risks": [], "recommendations": [
               {**rec, "mentions": [2, 3]},                  # competitors only: dropped
               {**rec, "action": "Afficher les points de vente.", "mentions": [0, 3]}],
           "objections": [{"title": "Concurrent", "text": "x", "quote_id": 2},  # dropped
                          {"title": "Rupture", "text": "Introuvable.", "quote_id": 1}]}
    a = one_page.check_answer(raw, "sales", facts, 4, set(), frozenset({2, 3}))
    assert [r["action"] for r in a["recommendations"]] == ["Afficher les points de vente."]
    assert [o["title"] for o in a["objections"]] == ["Rupture"]
    assert len(a["opportunities"]) == 1                     # Conquête may rest on competitors
