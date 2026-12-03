"""Autonomous monitoring (0021): automatic social searches from the project's keywords,
Facebook Page/group discovery through Google (Algeria), coverage, onboarding variants."""

import json

import httpx
import pytest
from pydantic import SecretStr

from app.connectors import serper as serper_mod
from app.core.config import get_settings
from app.nlp import llm
from app.social.auto import facebook_candidate
from tests.conftest import drain
from tests.test_social import apify, youtube  # noqa: F401 — fixture reuse

FB_GROUP_RESULTS = [
    {"link": "https://www.facebook.com/groups/algerie.telecom.users/posts/123/",
     "title": "Algérie Télécom users | Djezzy encore en panne", "snippet": "Djezzy réseau..."},
    {"link": "https://web.facebook.com/groups/1234567890/", "title": "Clients Djezzy Oran",
     "snippet": "groupe public"},
]
FB_RESULTS = [
    {"link": "https://www.facebook.com/djezzy/posts/pfbid0abc", "title": "Djezzy | Facebook",
     "snippet": "Page officielle"},
    {"link": "https://www.facebook.com/watch/?v=987", "title": "vidéo", "snippet": ""},
    {"link": "https://www.facebook.com/profile.php?id=42", "title": "Someone", "snippet": ""},
    {"link": "https://m.facebook.com/TechDZ.Info/", "title": "TechDZ", "snippet": "Djezzy 5G"},
    {"link": "https://www.elwatan.dz/djezzy", "title": "Article", "snippet": ""},
]


@pytest.fixture
def google(monkeypatch):
    state = {"queries": []}

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        state["queries"].append(body)
        assert body["gl"] == "dz"
        q = body["q"]
        if q.startswith("site:facebook.com/groups"):
            return httpx.Response(200, json={"organic": FB_GROUP_RESULTS})
        if q.startswith("site:facebook.com"):
            return httpx.Response(200, json={"organic": FB_RESULTS})
        return httpx.Response(200, json={"organic": [], "news": []})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(serper_mod, "serper_client", lambda: client)
    monkeypatch.setattr(get_settings(), "serper_api_key", SecretStr("serper-key"))
    return state


def _brand(api, *, aliases=("جازي",), competitors=()):
    b = api.post("/api/v1/brands", json={"name": "Djezzy",
                                         "aliases": [{"alias": a} for a in aliases]}).json()
    for c in competitors:
        assert api.post(f"/api/v1/brands/{b['id']}/competitors", json={"name": c}
                        ).status_code == 201
    return b


def _project(api, brand_id, **opts):
    r = api.post("/api/v1/monitoring-projects", json={
        "name": "Veille", "brand_id": brand_id, "languages": ["fr", "ar"], "status": "paused",
        **opts})
    assert r.status_code == 201, r.text
    return r.json()


def _social(api, pid):
    return api.get("/api/v1/social-sources", params={"project_id": pid}).json()["sources"]


def _keys(sources, *, enabled=True):
    return sorted((s["kind"], s["query"]) for s in sources if s["enabled"] is enabled)


# ------------------------------------------------------------------- automatic searches
def test_keywords_become_social_searches(make_user, apify, youtube):  # noqa: F811
    api = make_user()
    b = _brand(api, competitors=("Mobilis",))
    p = _project(api, b["id"])
    assert p["auto_social"] is True and p["facebook_discovery"] == "suggest"
    srcs = _social(api, p["id"])
    assert _keys(srcs) == sorted([
        ("youtube_search", "Djezzy"), ("tiktok_search", "Djezzy"), ("tiktok_hashtag", "Djezzy"),
        ("youtube_search", "جازي"), ("tiktok_search", "جازي"), ("tiktok_hashtag", "جازي"),
        ("youtube_search", "Mobilis"), ("tiktok_search", "Mobilis"),
        ("tiktok_hashtag", "Mobilis")])
    assert all(s["discovered_via"] == "auto" and s["auto_term"] and s["match_mode"] == "terms"
               for s in srcs)
    yt = next(s for s in srcs if s["kind"] == "youtube_search" and s["query"] == "Djezzy")
    assert yt["url"] == "https://www.youtube.com/results?search_query=Djezzy"
    assert yt["next_sync_at"] is not None                 # collected at the next scheduler pass

    # Competitors off → their searches are switched off, and back on when re-enabled
    api.patch(f"/api/v1/monitoring-projects/{p['id']}", json={"include_competitors": False})
    off = _keys(_social(api, p["id"]), enabled=False)
    assert ("youtube_search", "Mobilis") in off and len(off) == 3
    api.patch(f"/api/v1/monitoring-projects/{p['id']}", json={"include_competitors": True})
    assert len(_keys(_social(api, p["id"]))) == 9

    # A source the client deletes is not recreated
    victim = next(s for s in _social(api, p["id"]) if s["kind"] == "tiktok_hashtag"
                  and s["query"] == "Mobilis")
    assert api.delete(f"/api/v1/social-sources/{victim['id']}").status_code == 204
    api.post(f"/api/v1/monitoring-projects/{p['id']}/discover")    # runs reconcile too
    assert ("tiktok_hashtag", "Mobilis") not in _keys(_social(api, p["id"]))

    # A source the client disabled stays disabled when automation runs again
    keep_off = next(s for s in _social(api, p["id"]) if s["query"] == "جازي"
                    and s["kind"] == "youtube_search")
    api.patch(f"/api/v1/social-sources/{keep_off['id']}", json={"enabled": False})
    api.patch(f"/api/v1/monitoring-projects/{p['id']}", json={"include_competitors": False})
    api.patch(f"/api/v1/monitoring-projects/{p['id']}", json={"include_competitors": True})
    again = next(s for s in _social(api, p["id"]) if s["id"] == keep_off["id"])
    assert again["enabled"] is False

    # Automation off → every automatic source is disabled
    api.patch(f"/api/v1/monitoring-projects/{p['id']}", json={"auto_social": False})
    assert _keys(_social(api, p["id"])) == []


def test_no_automatic_sources_without_providers(make_user):
    api = make_user()
    b = _brand(api)
    p = _project(api, b["id"])
    assert _social(api, p["id"]) == []


def test_alias_added_later_is_picked_up_at_the_next_run(make_user, youtube, google):  # noqa: F811
    api = make_user()
    b = _brand(api, aliases=())
    p = _project(api, b["id"], facebook_discovery="off")
    assert _keys(_social(api, p["id"])) == [("youtube_search", "Djezzy")]
    api.post(f"/api/v1/brands/{b['id']}/aliases", json={"alias": "جيزي"})
    assert api.post(f"/api/v1/monitoring-projects/{p['id']}/runs").status_code == 202
    drain()
    assert ("youtube_search", "جيزي") in _keys(_social(api, p["id"]))
    run = api.get(f"/api/v1/monitoring-projects/{p['id']}").json()["last_run"]
    assert run["summary"]["auto_sources"]["created"] == 1


# ------------------------------------------------------------------ Facebook discovery
def test_facebook_candidates_from_google_results():
    assert facebook_candidate("https://www.facebook.com/groups/algerie.telecom.users/posts/1/"
                              ) == ("facebook_group",
                                    "https://www.facebook.com/groups/algerie.telecom.users/")
    assert facebook_candidate("https://m.facebook.com/TechDZ.Info/") == \
        ("facebook_page", "https://www.facebook.com/TechDZ.Info/")
    assert facebook_candidate("https://www.facebook.com/djezzy/posts/pfbid0abc") == \
        ("facebook_page", "https://www.facebook.com/djezzy/")
    for bad in ("https://www.facebook.com/watch/?v=1", "https://www.facebook.com/profile.php?id=4",
                "https://www.facebook.com/groups/feed/", "https://www.facebook.com/",
                "https://facebook.com.evil.example/djezzy", "https://www.elwatan.dz/x"):
        assert facebook_candidate(bad) is None, bad


def test_discovery_suggests_pages_and_groups(make_user, google, apify):  # noqa: F811
    api = make_user()
    b = _brand(api, aliases=())
    p = _project(api, b["id"], auto_social=False)
    r = api.post(f"/api/v1/monitoring-projects/{p['id']}/discover")
    assert r.status_code == 200, r.text
    res = r.json()
    assert res["status"] == "ok" and res["queries"] == 4 and res["new"] == 4
    assert {q["q"] for q in google["queries"]} == {'site:facebook.com/groups "Djezzy"',
                                                    'site:facebook.com "Djezzy"'}
    assert {q["hl"] for q in google["queries"]} == {"fr", "ar"}
    sugs = api.get(f"/api/v1/monitoring-projects/{p['id']}/suggestions").json()
    by = {s["url"]: s for s in sugs}
    assert set(by) == {"https://www.facebook.com/groups/algerie.telecom.users/",
                       "https://www.facebook.com/groups/1234567890/",
                       "https://www.facebook.com/djezzy/", "https://www.facebook.com/TechDZ.Info/"}
    grp = by["https://www.facebook.com/groups/algerie.telecom.users/"]
    assert grp["kind"] == "facebook_group" and grp["hits"] == 2 and grp["terms"] == ["Djezzy"]
    assert "panne" in grp["title"]
    # Seen again later: counted, not duplicated
    api.post(f"/api/v1/monitoring-projects/{p['id']}/discover")
    again = {s["url"]: s for s in api.get(
        f"/api/v1/monitoring-projects/{p['id']}/suggestions").json()}
    assert len(again) == 4 and again[grp["url"]]["hits"] == 4

    page = by["https://www.facebook.com/djezzy/"]
    ok = api.post(f"/api/v1/monitoring-projects/{p['id']}/suggestions/{page['id']}/accept",
                  json={"match_mode": "brand"})
    assert ok.status_code == 200 and ok.json()["status"] == "accepted"
    src = next(s for s in _social(api, p["id"]) if s["url"] == page["url"])
    assert src["kind"] == "facebook_page" and src["match_mode"] == "brand"
    assert src["discovered_via"] == "facebook_discovery"
    assert api.post(f"/api/v1/monitoring-projects/{p['id']}/suggestions/{page['id']}/accept",
                    json={}).status_code == 409
    other = by["https://www.facebook.com/TechDZ.Info/"]
    assert api.post(f"/api/v1/monitoring-projects/{p['id']}/suggestions/{other['id']}/dismiss"
                    ).json()["status"] == "dismissed"
    assert len(api.get(f"/api/v1/monitoring-projects/{p['id']}/suggestions").json()) == 2
    # Three discoveries a day per project, then refused
    assert api.post(f"/api/v1/monitoring-projects/{p['id']}/discover").status_code == 200
    assert api.post(f"/api/v1/monitoring-projects/{p['id']}/discover").status_code == 429

    stranger = make_user()
    assert stranger.get(f"/api/v1/monitoring-projects/{p['id']}/suggestions").status_code == 404
    assert stranger.post(f"/api/v1/monitoring-projects/{p['id']}/suggestions/{grp['id']}"
                         "/accept", json={}).status_code == 404


def test_auto_mode_adds_groups_never_pages(make_user, google, apify):  # noqa: F811
    api = make_user()
    b = _brand(api, aliases=())
    p = _project(api, b["id"], auto_social=False, facebook_discovery="auto")
    res = api.post(f"/api/v1/monitoring-projects/{p['id']}/discover").json()
    assert len(res["auto_added"]) == 2
    kinds = {s["kind"] for s in _social(api, p["id"])}
    assert kinds == {"facebook_group"}
    pending = api.get(f"/api/v1/monitoring-projects/{p['id']}/suggestions").json()
    assert {s["kind"] for s in pending} == {"facebook_page"}


def test_discovery_runs_with_the_weekly_monitoring_run(make_user, google):
    api = make_user()
    b = _brand(api, aliases=())
    p = _project(api, b["id"])
    api.post(f"/api/v1/monitoring-projects/{p['id']}/runs")
    drain()
    run = api.get(f"/api/v1/monitoring-projects/{p['id']}").json()
    assert run["last_run"]["summary"]["facebook_discovery"]["new"] == 4
    assert run["discovery_at"] is not None
    n = len(google["queries"])
    api.post(f"/api/v1/monitoring-projects/{p['id']}/runs")
    drain()
    discovery_queries = [q for q in google["queries"][n:] if q["q"].startswith("site:")]
    assert discovery_queries == []                       # not again within the week


def test_discovery_off_or_not_configured(make_user, google, monkeypatch):
    api = make_user()
    b = _brand(api, aliases=())
    p = _project(api, b["id"], facebook_discovery="off")
    assert api.post(f"/api/v1/monitoring-projects/{p['id']}/discover").json()["status"] == "off"
    api.patch(f"/api/v1/monitoring-projects/{p['id']}", json={"facebook_discovery": "suggest"})
    monkeypatch.setattr(get_settings(), "serper_api_key", SecretStr(""))
    res = api.post(f"/api/v1/monitoring-projects/{p['id']}/discover").json()
    assert res["status"] == "not_configured" and google["queries"] == []


# ------------------------------------------------------------------------- coverage
def test_coverage_shows_what_is_followed_and_what_is_not(make_user, apify, youtube,  # noqa: F811
                                                         google):
    api = make_user()
    b = _brand(api, aliases=())
    p = _project(api, b["id"])
    api.post(f"/api/v1/monitoring-projects/{p['id']}/discover")
    cov = api.get(f"/api/v1/monitoring-projects/{p['id']}/coverage").json()
    ch = {c["key"]: c for c in cov["channels"]}
    assert ch["web"]["status"] == "active"
    assert ch["youtube"]["status"] == "active" and ch["youtube"]["auto_sources"] == 1
    assert ch["tiktok"]["sources"] == 2
    assert ch["facebook"]["status"] == "no_source" and ch["facebook"]["pending_suggestions"] == 4
    assert ch["linkedin"]["status"] == "no_source" and ch["reddit"]["status"] == "no_source"
    assert ch["scanner"]["status"] == "no_source"
    assert "facebook_search" in cov["not_reachable"] and "instagram" in cov["not_reachable"]
    assert make_user().get(f"/api/v1/monitoring-projects/{p['id']}/coverage"
                           ).status_code == 404


# ----------------------------------------------------------------------- onboarding
def test_variants_rules_without_ai(make_user, monkeypatch):
    monkeypatch.setattr(get_settings(), "openai_api_key", SecretStr(""))
    api = make_user()
    r = api.post("/api/v1/onboarding/variants", json={"name": "Algérie Télécom"})
    assert r.status_code == 200
    out = r.json()
    assert out["ai"] == "not_configured"
    assert {v["alias"] for v in out["variants"]} == {"Algerie Telecom", "AlgérieTélécom",
                                                    "AlgerieTelecom"}
    assert api.post("/api/v1/onboarding/variants", json={"name": "x"}).status_code == 422


def test_variants_from_ai_are_validated(make_user, monkeypatch):
    calls = []

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        calls.append(body)
        assert body["response_format"]["json_schema"]["name"] == "name_variants"
        out = {"variants": [
            {"alias": "جيزي", "script": "arabic", "kind": "transliteration"},
            {"alias": "djezi", "script": "arabizi", "kind": "misspelling"},
            {"alias": "Djezzy", "script": "latin", "kind": "alias"},          # the name itself
            {"alias": "Ooredoo", "script": "arabic", "kind": "alias"},        # wrong script label
            {"alias": "https://djezzy.dz", "script": "latin", "kind": "alias"},
            {"alias": "جيزي", "script": "arabic", "kind": "transliteration"},  # duplicate
        ]}
        return httpx.Response(200, json={
            "model": body["model"], "usage": {"prompt_tokens": 30, "completion_tokens": 20},
            "choices": [{"message": {"role": "assistant", "content": json.dumps(out),
                                     "refusal": None}}]})
    client = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(llm, "openai_client", lambda: client)
    monkeypatch.setattr(get_settings(), "openai_api_key", SecretStr("sk-test"))
    monkeypatch.setattr(get_settings(), "nlp_models", ["test-model"])
    api = make_user()
    out = api.post("/api/v1/onboarding/variants", json={"name": "Djezzy"}).json()
    assert out["ai"] == "used"
    assert [(v["alias"], v["origin"]) for v in out["variants"]] == [("جيزي", "ai"),
                                                                    ("djezi", "ai")]
    assert "<data>" in calls[0]["messages"][1]["content"]
    usage = api.get("/api/v1/billing").json()["usage_month"]
    assert usage["ai_calls"] == 1 and usage["ai_tokens"] == 50
