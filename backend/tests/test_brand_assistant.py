"""Brand assistant (app/brand_assistant, migration 0033, docs/brand-assistant.md)."""

import pytest
from pydantic import SecretStr

from app.brand_assistant.service import build_proposal, clean_spellings
from app.core.config import get_settings
from app.nlp.llm import LLMResult
from tests.conftest import drain

ANSWER = {
    "parent_spellings": [{"alias": "سيفيتال", "script": "arabic", "kind": "transliteration"},
                         {"alias": "Cevitale", "script": "latin", "kind": "misspelling"},
                         {"alias": "سيفيتال", "script": "latin", "kind": "alias"}],  # wrong script
    "brands": [
        {"name": "Elio", "sector": "oils", "confidence": "high", "sources": [1],
         "spellings": [{"alias": "إيليو", "script": "arabic", "kind": "transliteration"}]},
        {"name": "Skor", "sector": "sugar", "confidence": "medium", "sources": [],
         "spellings": []},
        {"name": "Mystère", "sector": "", "confidence": "low", "sources": [], "spellings": []},
        {"name": "<script>", "sector": "oils", "confidence": "high", "sources": [],
         "spellings": []},
    ],
    "competitors": [
        {"name": "Afia", "sector": "oils", "confidence": "high", "sources": [2, 99],
         "spellings": [{"alias": "عافية", "script": "arabic", "kind": "transliteration"}]},
    ],
    "context_words": ["huile", "زيت", "Elio"],
    "exclude_words": [{"word": "Schwarzenegger", "reason": "Afia, a person"}],
}


class FakeLLM:
    name = "fake"
    calls = 0

    def complete_json(self, **kw):
        FakeLLM.calls += 1
        assert "<data>" in kw["user"] and "oils" in kw["user"]
        return LLMResult(ANSWER, "fake", 10, 10)


@pytest.fixture
def ai(monkeypatch):
    monkeypatch.setattr(get_settings(), "openai_api_key", SecretStr("sk-test"))
    monkeypatch.setattr(get_settings(), "nlp_models", ["test-model"])
    monkeypatch.setattr("app.nlp.llm.get_provider", lambda: FakeLLM())


def test_proposal_is_checked():
    refs = {"oils": "11111111-1111-1111-1111-111111111111"}
    evidence = [{"n": 1, "url": "https://a.dz", "title": "", "snippet": ""},
                {"n": 2, "url": "https://b.dz", "title": "", "snippet": ""}]
    p = build_proposal(ANSWER, name="Cevital", own_brands=["Tchina"], refs=refs,
                       evidence=evidence)
    names = [x["name"] for x in p["products"]]
    assert names[0] == "Tchina" and "Elio" in names and "<script>" not in names
    elio = next(x for x in p["products"] if x["name"] == "Elio")
    assert elio["sector_id"] == refs["oils"] and elio["sources"] == ["https://a.dz"]
    assert not elio["verify"] and elio["selected"]
    skor = next(x for x in p["products"] if x["name"] == "Skor")
    assert skor["sector_id"] is None and skor["verify"]            # unknown key, no source
    mystery = next(x for x in p["products"] if x["name"] == "Mystère")
    assert mystery["verify"] and not mystery["selected"]           # low confidence: unticked
    assert {a["alias"] for a in mystery["aliases"]} >= {"Mystere"}  # rule-based spelling
    afia = p["competitors"][0]
    assert afia["sources"] == ["https://b.dz"]                     # 99 is not a result
    assert [a["alias"] for a in p["parent"]["aliases"]] == ["سيفيتال", "Cevitale"]
    assert [w["word"] for w in p["context"]] == ["huile", "زيت"]   # brand names are not words
    assert p["exclude"][0]["reason"] == "Afia, a person"
    assert p["sectors"] == []          # sectors come from the ticked items on approval


def test_sources_read_from_results_and_safe_words():
    answer = {**ANSWER,
              "brands": [{"name": "Lalla Khedidja", "sector": "water", "confidence": "low",
                          "sources": [], "spellings": []}],
              "competitors": [],
              "context_words": ["eau", "produit", "الجزائر", "alimentaire"],
              "exclude_words": [{"word": "Djurdjura", "reason": "montagne"},
                                {"word": "score", "reason": "sport"},
                                {"word": "Schwarzenegger", "reason": "personne"}]}
    evidence = [{"n": 1, "url": "https://x.dz/eau", "title": "Lalla Khedidja, l'eau du Djurdjura",
                 "snippet": "Cevital"}]
    p = build_proposal(answer, name="Cevital", own_brands=[], refs={"water": "w"},
                       evidence=evidence)
    lk = p["products"][0]
    # Cited by nobody, but named in a result: sourced, no longer uncertain, ticked.
    assert lk["sources"] == ["https://x.dz/eau"] and not lk["verify"]
    assert (lk["confidence"], lk["selected"]) == ("medium", True)
    assert [w["word"] for w in p["context"]] == ["eau"]                    # generic words out
    # Djurdjura appears with the company's own water: not an exclusion. "score" is too common.
    assert [w["word"] for w in p["exclude"]] == ["Schwarzenegger"]


def test_spelling_scripts():
    assert clean_spellings([{"alias": "عافية", "script": "latin", "kind": "alias"}],
                           name="Afia") == []


def _start(api, **body):
    r = api.post("/api/v1/brand-assistant/drafts", json={"name": "Cevital", **body})
    assert r.status_code == 202, r.text
    drain()
    return api.get(f"/api/v1/brand-assistant/drafts/{r.json()['id']}").json()


def test_draft_review_and_approval(make_user, ai, platform_admin):
    owner = make_user()
    d = _start(owner, own_brands=["Tchina", "cevital"])
    assert d["status"] == "ready" and d["own_brands"] == ["Tchina"]
    p = d["proposal"]
    # The client edits: unticks Skor, adds a spelling to Afia.
    for x in p["products"]:
        if x["name"] == "Skor":
            x["selected"] = False
    p["competitors"][0]["aliases"].append({"alias": "Afiya", "script": "latin", "kind": "alias"})
    r = owner.put(f"/api/v1/brand-assistant/drafts/{d['id']}", json=p)
    assert r.status_code == 200, r.text
    # Nothing exists before approval.
    assert owner.get("/api/v1/brands").json()["total"] == 0
    assert owner.post(f"/api/v1/brand-assistant/drafts/{d['id']}/approve",
                      json={}).status_code == 409                   # not submitted yet
    assert owner.post(f"/api/v1/brand-assistant/drafts/{d['id']}/submit").status_code == 200
    assert owner.put(f"/api/v1/brand-assistant/drafts/{d['id']}", json=p).status_code == 409

    # Rejected with a note, corrected, submitted again, approved.
    r = owner.post(f"/api/v1/brand-assistant/drafts/{d['id']}/reject", json={"note": "Skor ?"})
    assert r.json()["status"] == "rejected" and r.json()["review_note"] == "Skor ?"
    owner.post(f"/api/v1/brand-assistant/drafts/{d['id']}/submit")
    r = owner.post(f"/api/v1/brand-assistant/drafts/{d['id']}/approve", json={})
    assert r.status_code == 200, r.text
    b = r.json()["brand_id"]
    assert r.json()["monitoring"] is True                # monitoring starts at approval
    projects = owner.get("/api/v1/monitoring-projects", params={"brand_id": b}).json()
    assert [p["name"] for p in projects] == ["Veille Cevital"]
    brand = owner.get(f"/api/v1/brands/{b}").json()
    assert brand["name"] == "Cevital"
    assert {a["alias"] for a in brand["aliases"]} == {"سيفيتال", "Cevitale"}
    products = {x["name"]: x for x in owner.get(f"/api/v1/brands/{b}/products").json()}
    assert set(products) == {"Tchina", "Elio"}                     # Skor and Mystère unticked
    sectors = owner.get(f"/api/v1/brands/{b}/sectors").json()
    assert [s["name"] for s in sectors] == ["Huiles alimentaires"]
    assert products["Elio"]["sector_id"] == sectors[0]["id"]
    afia = owner.get(f"/api/v1/brands/{b}/competitors").json()[0]
    assert afia["name"] == "Afia" and "Afiya" in afia["aliases"]
    kw = {(k["kind"], k["expression"]) for k in owner.get(f"/api/v1/brands/{b}/keywords").json()}
    assert kw == {("context", "huile"), ("context", "زيت"), ("exclude", "Schwarzenegger")}
    assert owner.get(f"/api/v1/brand-assistant/drafts/{d['id']}").json()["status"] == "approved"

    # A second draft for the same brand completes it without duplicates.
    d2 = _start(owner, brand_id=b)
    owner.post(f"/api/v1/brand-assistant/drafts/{d2['id']}/submit")
    r = owner.post(f"/api/v1/brand-assistant/drafts/{d2['id']}/approve", json={})
    assert r.status_code == 200, r.text
    assert len(owner.get(f"/api/v1/brands/{b}/products").json()) == 3   # + Skor (medium)
    assert len(owner.get(f"/api/v1/brands/{b}/competitors").json()) == 1


def test_only_admins_approve_and_limits_hold(make_user, ai, custom_plan):
    owner = make_user()
    custom_plan(owner, max_tracked_names=2, max_brand_assistant_runs_per_day=1)
    d = _start(owner)
    p = d["proposal"]
    # The plan has room for Cevital + one product: the surest one is ticked, not Skor.
    ticked = {x["name"] for x in p["products"] if x["selected"]}
    assert ticked == {"Elio"}
    assert p["search"]["state"] == "not_configured"            # shown to the client
    # The client ticks Skor anyway: Cevital + Elio + Skor = 3 > 2, nothing is created.
    for x in p["products"]:
        x["selected"] = x["name"] in ("Elio", "Skor")
    owner.put(f"/api/v1/brand-assistant/drafts/{d['id']}", json=p)
    owner.post(f"/api/v1/brand-assistant/drafts/{d['id']}/submit")
    r = owner.post(f"/api/v1/brand-assistant/drafts/{d['id']}/approve", json={})
    assert r.status_code == 402 and r.json()["error"]["code"] == "plan_limit_reached"
    assert owner.get("/api/v1/brands").json()["total"] == 0
    assert owner.get(f"/api/v1/brand-assistant/drafts/{d['id']}").json()["status"] == "submitted"
    # One run a day on this plan; the monthly AI quota is not used.
    r = owner.post("/api/v1/brand-assistant/drafts", json={"name": "Autre"})
    assert r.status_code == 402
    usage = owner.get("/api/v1/billing").json()["usage_month"]
    assert usage.get("ai_calls", 0) == 0


def test_serper_out_of_credits_is_named(monkeypatch):
    import httpx
    from pydantic import SecretStr as _S

    from app.connectors import serper as serper_mod
    from app.connectors.base import ConnectorError
    from app.connectors.serper import SerperConnector

    def handler(request):
        return httpx.Response(400, json={"message": "Not enough credits", "statusCode": 400})
    client = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(serper_mod, "serper_client", lambda: client)
    monkeypatch.setattr(get_settings(), "serper_api_key", _S("serper-key"))
    with pytest.raises(ConnectorError) as e:
        SerperConnector().search("Ifri", hl="fr")
    assert e.value.reason == "quota_exhausted" and e.value.fatal
    # The assistant says so instead of looking empty.
    from app.brand_assistant.service import search_evidence
    evidence, status = search_evidence("Ifri", [])
    assert evidence == [] and status["state"] == "quota_exhausted"
