"""Autonomous monitoring (0021, 0022): automatic social searches from the project's keywords,
discovery of Facebook Pages/groups and Instagram accounts through Google (Algeria) reviewed by
the platform agents, Instagram collection, one search for the client (coverage, Scanner
deliveries shown as their network), onboarding variants."""

# ruff: noqa: F811  (provider fixtures imported from test_social)
import csv
import io
import json
import uuid

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import text

from app.connectors import serper as serper_mod
from app.core.config import get_settings
from app.nlp import llm
from app.social.auto import (
    facebook_candidate,
    instagram_candidate,
    tiktok_candidate,
    youtube_candidate,
)
from tests.conftest import drain
from tests.test_social import OLD, S, apify, make_user, no_automation, youtube  # noqa: F401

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
IG_RESULTS = [
    {"link": "https://www.instagram.com/djezzy/", "title": "Djezzy (@djezzy) • Instagram",
     "snippet": "Opérateur"},
    {"link": "https://www.instagram.com/p/Cabc123/", "title": "post", "snippet": ""},
    {"link": "https://www.instagram.com/explore/tags/djezzy/", "title": "#djezzy",
     "snippet": ""},
    {"link": "https://www.instagram.com/techdz.info/reel/xyz/", "title": "TechDZ reel",
     "snippet": "test Djezzy"},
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
        if q.startswith("site:instagram.com"):
            return httpx.Response(200, json={"organic": IG_RESULTS})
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


def _automation(api, pid, **body):
    r = api.patch(f"{S(api)}/monitoring-projects/{pid}/automation", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def _social(api, pid):
    return api.get(f"{S(api)}/social-sources", params={"project_id": pid}).json()["sources"]


def _keys(sources, *, enabled=True):
    return sorted((s["kind"], s["query"]) for s in sources if s["enabled"] is enabled)


def _queue(api, status="pending"):
    return api.get("/api/v1/admin/social/suggestions", params={"status": status}).json()


def _client(api, owner_engine):
    """The same user without the platform-agent flag: what the client sees."""
    with owner_engine.begin() as c:
        c.execute(text("UPDATE users SET is_platform_admin = false WHERE email = :e"),
                  {"e": api.email})
    return api


def _summary(owner_engine, project_id):
    """Full run summary, as the platform console sees it."""
    with owner_engine.begin() as c:
        return c.execute(text("SELECT summary FROM monitoring_runs WHERE project_id = :p "
                              "ORDER BY queued_at DESC LIMIT 1"), {"p": project_id}).scalar_one()


def _searches(term, *, tag=None):
    tag = tag or term.replace(" ", "")
    return [("youtube_search", term), ("tiktok_search", term), ("tiktok_hashtag", tag),
            ("instagram_hashtag", tag)]


# ------------------------------------------------------------------- automatic searches
def test_keywords_become_social_searches(make_user, apify, youtube):  # noqa: F811
    api = make_user()
    b = _brand(api, competitors=("Mobilis",))
    p = _project(api, b["id"])
    assert "auto_social" not in p                       # not a client setting any more
    srcs = _social(api, p["id"])
    assert _keys(srcs) == sorted(_searches("Djezzy") + _searches("جازي") + _searches("Mobilis"))
    assert all(s["discovered_via"] == "auto" and s["auto_term"] and s["match_mode"] == "terms"
               for s in srcs)
    yt = next(s for s in srcs if s["kind"] == "youtube_search" and s["query"] == "Djezzy")
    assert yt["url"] == "https://www.youtube.com/results?search_query=Djezzy"
    ig = next(s for s in srcs if s["kind"] == "instagram_hashtag" and s["query"] == "Djezzy")
    assert ig["url"] == "https://www.instagram.com/explore/tags/Djezzy/" and \
        ig["platform"] == "instagram"
    assert yt["next_sync_at"] is not None                 # collected at the next scheduler pass

    # Competitors off → their searches are switched off, and back on when re-enabled
    api.patch(f"/api/v1/monitoring-projects/{p['id']}", json={"include_competitors": False})
    off = _keys(_social(api, p["id"]), enabled=False)
    assert ("youtube_search", "Mobilis") in off and len(off) == 4
    api.patch(f"/api/v1/monitoring-projects/{p['id']}", json={"include_competitors": True})
    assert len(_keys(_social(api, p["id"]))) == 12

    # A source the agent deletes is not recreated
    victim = next(s for s in _social(api, p["id"]) if s["kind"] == "tiktok_hashtag"
                  and s["query"] == "Mobilis")
    assert api.delete(f"{S(api)}/social-sources/{victim['id']}").status_code == 204
    _automation(api, p["id"], auto_social=True)                      # runs reconcile again
    assert ("tiktok_hashtag", "Mobilis") not in _keys(_social(api, p["id"]))

    # A source the agent disabled stays disabled when automation runs again
    keep_off = next(s for s in _social(api, p["id"]) if s["query"] == "جازي"
                    and s["kind"] == "youtube_search")
    api.patch(f"{S(api)}/social-sources/{keep_off['id']}", json={"enabled": False})
    api.patch(f"/api/v1/monitoring-projects/{p['id']}", json={"include_competitors": False})
    api.patch(f"/api/v1/monitoring-projects/{p['id']}", json={"include_competitors": True})
    again = next(s for s in _social(api, p["id"]) if s["id"] == keep_off["id"])
    assert again["enabled"] is False

    # Automation off (platform setting) → every automatic source is disabled
    _automation(api, p["id"], auto_social=False)
    assert _keys(_social(api, p["id"])) == []
    # A client sending the old option cannot change it
    api.patch(f"/api/v1/monitoring-projects/{p['id']}", json={"auto_social": True})
    assert _keys(_social(api, p["id"])) == []


def test_no_automatic_sources_without_providers(make_user):
    api = make_user()
    b = _brand(api)
    p = _project(api, b["id"])
    assert _social(api, p["id"]) == []


def test_alias_added_later_is_picked_up_at_the_next_run(make_user, youtube, google,
                                                        owner_engine):  # noqa: F811
    api = make_user()
    b = _brand(api, aliases=())
    p = _project(api, b["id"])
    _automation(api, p["id"], facebook_discovery="off")
    assert _keys(_social(api, p["id"])) == [("youtube_search", "Djezzy")]
    api.post(f"/api/v1/brands/{b['id']}/aliases", json={"alias": "جيزي"})
    assert api.post(f"/api/v1/monitoring-projects/{p['id']}/runs").status_code == 202
    drain()
    assert ("youtube_search", "جيزي") in _keys(_social(api, p["id"]))
    assert _summary(owner_engine, p["id"])["auto_sources"]["created"] == 1
    # internal work is not in what the client reads
    run = api.get(f"/api/v1/monitoring-projects/{p['id']}").json()["last_run"]
    assert "auto_sources" not in run["summary"] and "facebook_discovery" not in run["summary"]


# ------------------------------------------------------------------------ discovery
def test_candidates_from_google_results():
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
    assert instagram_candidate("https://www.instagram.com/djezzy/") == \
        ("instagram_profile", "https://www.instagram.com/djezzy/")
    assert instagram_candidate("https://www.instagram.com/techdz.info/reel/xyz/") == \
        ("instagram_profile", "https://www.instagram.com/techdz.info/")
    for bad in ("https://www.instagram.com/p/Cabc/", "https://www.instagram.com/explore/tags/x/",
                "https://www.instagram.com/", "https://instagram.com.evil.example/x",
                "https://www.instagram.com/stories/x/"):
        assert instagram_candidate(bad) is None, bad


def test_discovery_groups_automatic_pages_and_accounts_to_agents(  # noqa: F811
        make_user, google, apify, owner_engine):
    api = make_user()
    b = _brand(api, aliases=())
    p = _project(api, b["id"])
    no_automation(api, p["id"])
    _automation(api, p["id"], facebook_discovery="auto")
    r = api.post(f"{S(api)}/monitoring-projects/{p['id']}/discover")
    assert r.status_code == 200, r.text
    res = r.json()
    assert res["status"] == "ok" and res["queries"] == 10 and res["new"] == 6
    assert {q["q"] for q in google["queries"]} == {'site:facebook.com/groups "Djezzy"',
                                                    'site:instagram.com "Djezzy"',
                                                    'site:facebook.com "Djezzy"',
                                                    'site:tiktok.com "Djezzy"',
                                                    'site:youtube.com "Djezzy"'}
    assert {q["hl"] for q in google["queries"]} == {"fr", "ar"}
    # Public groups are followed at once; nothing waits for the client
    groups = [s for s in _social(api, p["id"]) if s["kind"] == "facebook_group"]
    assert sorted(s["url"] for s in groups) == [
        "https://www.facebook.com/groups/1234567890/",
        "https://www.facebook.com/groups/algerie.telecom.users/"]
    assert all(s["discovered_via"] == "facebook_discovery" for s in groups)
    # Pages and Instagram accounts wait in the agents' queue, across organisations
    queue = [s for s in _queue(api) if s["tenant_id"] == api.tenant_id]
    assert sorted((s["kind"], s["url"]) for s in queue) == [
        ("facebook_page", "https://www.facebook.com/TechDZ.Info/"),
        ("facebook_page", "https://www.facebook.com/djezzy/"),
        ("instagram_profile", "https://www.instagram.com/djezzy/"),
        ("instagram_profile", "https://www.instagram.com/techdz.info/")]
    page = next(s for s in queue if s["url"] == "https://www.facebook.com/djezzy/")
    assert page["hits"] == 2 and page["project_name"] == "Veille" and \
        page["brand_name"] == "Djezzy" and page["tenant_name"]

    base = f"/api/v1/admin/tenants/{api.tenant_id}/suggestions"
    ok = api.post(f"{base}/{page['id']}/accept", json={"match_mode": "brand"})
    assert ok.status_code == 200, ok.text
    src = next(s for s in _social(api, p["id"]) if s["url"] == page["url"])
    assert src["kind"] == "facebook_page" and src["match_mode"] == "brand"
    assert api.post(f"{base}/{page['id']}/accept", json={}).status_code == 409
    acc = next(s for s in queue if s["url"] == "https://www.instagram.com/djezzy/")
    assert api.post(f"{base}/{acc['id']}/accept", json={}).status_code == 200
    assert any(s["kind"] == "instagram_profile" and s["url"] == acc["url"]
               for s in _social(api, p["id"]))
    other = next(s for s in queue if "TechDZ" in s["url"])
    assert api.post(f"{base}/{other['id']}/dismiss").json()["status"] == "dismissed"
    assert len([s for s in _queue(api) if s["tenant_id"] == api.tenant_id]) == 1
    # Decisions are written to the organisation's audit log
    audit = api.get("/api/v1/audit-logs", params={"limit": 50}).json()
    actions = {a["action"] for a in (audit["items"] if isinstance(audit, dict) else audit)}
    assert {"platform.social_source_added", "platform.social_suggestion_dismissed",
            "platform.discovery"} <= actions

    # Three discoveries a day per project, then refused
    for _ in range(2):
        assert api.post(f"{S(api)}/monitoring-projects/{p['id']}/discover").status_code == 200
    assert api.post(f"{S(api)}/monitoring-projects/{p['id']}/discover").status_code == 429

    # Another organisation's agent path cannot reach these suggestions
    stranger = make_user()
    assert stranger.post(f"/api/v1/admin/tenants/{stranger.tenant_id}/suggestions/"
                         f"{acc['id']}/dismiss").status_code == 404
    # The client sees none of it
    client = _client(make_user(), owner_engine)
    assert client.get("/api/v1/admin/social/suggestions").status_code == 403
    assert client.post(f"{base}/{other['id']}/dismiss").status_code == 403
    assert api.get(f"/api/v1/monitoring-projects/{p['id']}/suggestions").status_code == 404


def test_suggest_mode_sends_everything_to_the_agents(make_user, google, apify):  # noqa: F811
    api = make_user()
    b = _brand(api, aliases=())
    p = _project(api, b["id"])
    no_automation(api, p["id"])
    _automation(api, p["id"], facebook_discovery="suggest")
    res = api.post(f"{S(api)}/monitoring-projects/{p['id']}/discover").json()
    assert res["auto_added"] == []
    assert [s for s in _social(api, p["id"]) if s["kind"] == "facebook_group"] == []
    assert len([s for s in _queue(api) if s["tenant_id"] == api.tenant_id]) == 6


def test_discovery_runs_with_the_weekly_monitoring_run(make_user, google, owner_engine):
    api = make_user()
    b = _brand(api, aliases=())
    p = _project(api, b["id"])
    api.post(f"/api/v1/monitoring-projects/{p['id']}/runs")
    drain()
    assert _summary(owner_engine, p["id"])["facebook_discovery"]["new"] == 6
    projects = api.get(f"{S(api)}/monitoring-projects").json()
    assert projects[0]["discovery_at"] is not None and projects[0]["facebook_discovery"] == "auto"
    n = len(google["queries"])
    api.post(f"/api/v1/monitoring-projects/{p['id']}/runs")
    drain()
    discovery_queries = [q for q in google["queries"][n:] if q["q"].startswith("site:")]
    assert discovery_queries == []                       # not again within the week


def test_discovery_off_or_not_configured(make_user, google, monkeypatch):
    api = make_user()
    b = _brand(api, aliases=())
    p = _project(api, b["id"])
    _automation(api, p["id"], facebook_discovery="off")
    assert api.post(f"{S(api)}/monitoring-projects/{p['id']}/discover").json()["status"] == "off"
    _automation(api, p["id"], facebook_discovery="auto")
    monkeypatch.setattr(get_settings(), "serper_api_key", SecretStr(""))
    res = api.post(f"{S(api)}/monitoring-projects/{p['id']}/discover").json()
    assert res["status"] == "not_configured" and google["queries"] == []


# ------------------------------------------------------------------------ Instagram
IG_POST = "https://www.instagram.com/p/Cabc/"


def test_instagram_account_posts_and_comments(make_user, apify):  # noqa: F811
    apify["rows"]["apify~instagram-scraper"] = [
        {"id": "3100", "shortCode": "Cabc", "url": IG_POST, "type": "Image",
         "caption": "Nouvelle offre Djezzy 5G", "timestamp": OLD, "ownerUsername": "djezzy",
         "ownerFullName": "Djezzy", "ownerId": "55", "likesCount": -1, "commentsCount": 5,
         "latestComments": [{"id": "ic1", "text": "bravo", "ownerUsername": "kamel",
                             "timestamp": OLD}]},
        {"id": "3101", "shortCode": "Cdef", "caption": "recette du jour", "timestamp": OLD,
         "ownerUsername": "cuisine", "commentsCount": 0},
        {"error": "not_found", "errorDescription": "Post not available"},
    ]
    apify["rows"]["apify~instagram-comment-scraper"] = [
        {"id": "ic9", "text": "réseau lent à Oran", "ownerUsername": "amine", "timestamp": OLD,
         "postUrl": IG_POST, "likesCount": 1,
         "replies": [{"id": "ic10", "text": "pareil", "ownerUsername": "sara",
                      "timestamp": OLD}]},
    ]
    api = make_user()
    b = _brand(api, aliases=())
    p = _project(api, b["id"], status="active")
    no_automation(api, p["id"])
    for bad in ("https://www.instagram.com/p/Cabc/", "https://evil.example/djezzy", "@a b"):
        assert api.post(f"{S(api)}/social-sources", json={
            "project_id": p["id"], "kind": "instagram_profile", "url": bad}).status_code == 422
    r = api.post(f"{S(api)}/social-sources", json={
        "project_id": p["id"], "kind": "instagram_profile", "url": "@djezzy"})
    assert r.status_code == 201, r.text
    src = r.json()
    assert src["url"] == "https://www.instagram.com/djezzy/" and src["provider"] == "apify"
    assert api.post(f"{S(api)}/social-sources/{src['id']}/sync").status_code == 202
    drain()
    syncs = api.get(f"{S(api)}/social-sources/{src['id']}/syncs").json()
    items = next(s for s in syncs if s["stage"] == "items")
    comments = next(s for s in syncs if s["stage"] == "comments")
    assert items["status"] == "succeeded" and items["items_unreadable"] == 1
    assert items["mentions_new"] == 2                     # post + its latest comment
    assert comments["status"] == "succeeded" and comments["mentions_new"] == 2
    runs = {r["actor"]: r for r in apify["runs"].values()}
    assert runs["apify~instagram-scraper"]["input"]["directUrls"] == [src["url"]]
    assert runs["apify~instagram-comment-scraper"]["input"]["directUrls"] == [IG_POST]

    ms = api.get("/api/v1/mentions", params={"limit": 50}).json()["items"]
    ig = {m["original_text"]: m for m in ms if m["platform"] == "instagram"}
    assert set(ig) == {"Nouvelle offre Djezzy 5G", "bravo", "réseau lent à Oran", "pareil"}
    post = ig["Nouvelle offre Djezzy 5G"]
    assert post["engagement"] == {"comments": 5}           # hidden likes (-1) not invented
    assert ig["bravo"]["parent_mention_id"] == post["id"]
    assert ig["réseau lent à Oran"]["parent_mention_id"] == post["id"]
    assert ig["pareil"]["parent_mention_id"] == ig["réseau lent à Oran"]["id"]
    assert ig["pareil"]["author_url"] == "https://www.instagram.com/sara/"
    usage = api.get("/api/v1/billing").json()["usage_month"]
    assert usage["instagram_posts"] == 3 and usage["instagram_comments"] == 1


def test_instagram_hashtag_input():
    from app.connectors.apify import build_input
    assert build_input("instagram_hashtag", url="", query="#Djezzy", limit=40, since=None) == \
        {"hashtags": ["Djezzy"], "resultsType": "posts", "resultsLimit": 40}


# ------------------------------------------------------------- one search for the client
def _scanner_mention(owner_engine, api, brand_id, *, url, domain, platform):
    mid = str(uuid.uuid4())
    with owner_engine.begin() as c:
        c.execute(text("""
          INSERT INTO mentions (id, tenant_id, brand_id, entity_type, entity_name, url,
            canonical_url, domain, title, original_text, collection_method, connector,
            connector_version, verification_status, content_hash, raw, published_at_source,
            published_at)
          VALUES (:id, :t, :b, 'brand', 'Djezzy', :u, :cu, :d, 'Commentaire de Lina',
            'Djezzy pas de réseau', 'scanner', 'aynpulse_scanner', '1', 'scanner_unvalidated',
            repeat('c', 64), CAST(:raw AS jsonb), 'scanner_time_label', now())"""),
            {"id": mid, "t": api.tenant_id, "b": brand_id, "u": url, "d": domain,
             "cu": f"scanner:entry:{uuid.uuid4()}",
             "raw": json.dumps({"scanner": {"kind": "comment", "platform": platform,
                                            "agent_account_id": str(uuid.uuid4()),
                                            "collection_id": str(uuid.uuid4())}})})
    return mid


def test_scanner_deliveries_are_shown_as_their_network(make_user, owner_engine):
    api = make_user()
    b = _brand(api, aliases=())
    p = _project(api, b["id"])
    sid = _scanner_mention(owner_engine, api, b["id"],
                           url="https://scanner.aynpulse/collection/123", domain="scanner.aynpulse",
                           platform="instagram")
    _client(api, owner_engine)
    m = next(x for x in api.get("/api/v1/mentions").json()["items"] if x["id"] == sid)
    assert m["collection_method"] == "social" and m["verification_status"] == "social_record"
    assert m["connector"] == "social" and m["platform"] == "instagram"
    assert m["url"] == "" and m["domain"] == "instagram.com"     # no invented link
    assert m["published_at_source"] == "page_label"
    d = api.get(f"/api/v1/mentions/{sid}").json()
    assert d["provider_fields"] == {} and d["canonical_url"] == ""
    assert "scanner" not in json.dumps(d).lower()
    filtered = api.get("/api/v1/mentions", params={"verification": "social_record"}).json()
    assert [x["id"] for x in filtered["items"]] == [sid]
    rows = list(csv.reader(io.StringIO(api.get("/api/v1/mentions/export.csv").text)))
    assert rows[1][11:13] == ["social", "social_record"]
    assert "scanner" not in api.get("/api/v1/mentions/export.csv").text.lower()
    dash = api.get("/api/v1/dashboard/summary").json()["mention_stats"]
    assert {x["key"] for x in dash["by_method"]} == {"social"}
    assert all(x["key"] != "scanner.aynpulse" for x in dash["top_domains"])

    # Coverage: Instagram counts as covered through the delivered mention
    cov = api.get(f"/api/v1/monitoring-projects/{p['id']}/coverage").json()
    ch = {c["key"]: c for c in cov["channels"]}
    assert ch["instagram"]["mentions_30d"] == 1 and ch["instagram"]["status"] == "active"
    assert set(ch["instagram"]) == {"key", "status", "sources", "mentions_30d",
                                    "last_success_at"}
    assert "scanner" not in ch and "scanner" not in json.dumps(cov).lower()


def test_coverage_for_the_agents(make_user, apify, youtube, google):  # noqa: F811
    api = make_user()
    b = _brand(api, aliases=())
    p = _project(api, b["id"])
    _automation(api, p["id"], facebook_discovery="suggest")
    api.post(f"{S(api)}/monitoring-projects/{p['id']}/discover")
    cov = api.get(f"{S(api)}/monitoring-projects/{p['id']}/coverage").json()
    ch = {c["key"]: c for c in cov["channels"]}
    assert ch["web"]["status"] == "active"
    assert ch["youtube"]["status"] == "active" and ch["youtube"]["auto_sources"] == 1
    assert ch["tiktok"]["sources"] == 2 and ch["instagram"]["auto_sources"] == 1
    assert ch["facebook"]["status"] == "no_source" and ch["facebook"]["pending_suggestions"] == 4
    assert ch["instagram"]["pending_suggestions"] == 2
    assert ch["linkedin"]["status"] == "no_source"
    assert "facebook_search" in cov["not_reachable"]
    client = api.get(f"/api/v1/monitoring-projects/{p['id']}/coverage").json()
    assert {c["key"] for c in client["channels"]} == set(ch)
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


# ------------------------------------------------------------- free search account (0.27.0)
FREE_REFUSAL = {"message": "Query pattern not allowed for free accounts.", "statusCode": 400}


def _advanced(q: str) -> bool:
    return "site:" in q or " OR " in q or '"' in q or " -" in q


@pytest.fixture
def free_google(monkeypatch):
    """A free Serper account: operators are refused, plain words answer."""
    state = {"queries": []}

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        state["queries"].append(body)
        q = body["q"]
        if _advanced(q):
            return httpx.Response(400, json=FREE_REFUSAL)
        if q.endswith("groupe facebook"):
            return httpx.Response(200, json={"organic": FB_GROUP_RESULTS})
        if q.endswith("instagram"):
            return httpx.Response(200, json={"organic": IG_RESULTS})
        if q.endswith("page facebook"):
            return httpx.Response(200, json={"organic": FB_RESULTS})
        return httpx.Response(200, json={"organic": [], "news": []})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(serper_mod, "serper_client", lambda: client)
    monkeypatch.setattr(get_settings(), "serper_api_key", SecretStr("serper-key"))
    return state


def test_discovery_falls_back_to_plain_queries_on_a_free_account(make_user, free_google,
                                                                  owner_engine):
    api = make_user()
    b = _brand(api, aliases=())
    p = _project(api, b["id"])
    res = api.post(f"{S(api)}/monitoring-projects/{p['id']}/discover").json()
    assert res["status"] == "ok" and res["new"] == 6, res
    sent = [q["q"] for q in free_google["queries"]]
    assert sent[0].startswith("site:")                   # one refused query, then plain words
    assert not any(_advanced(q) for q in sent[1:])
    assert "Djezzy groupe facebook" in sent
    with owner_engine.begin() as c:
        problem = c.execute(text("SELECT problem FROM connector_health WHERE key='serper'")
                            ).scalar_one()
    assert "free accounts" in problem
    providers = {x["key"]: x for x in api.get(f"{S(api)}/social-sources").json()["providers"]}
    assert "free accounts" in providers["serper"]["problem"]     # operator console only
    # The next discovery goes straight to plain words.
    n = len(free_google["queries"])
    with owner_engine.begin() as c:
        c.execute(text("UPDATE monitoring_projects SET discovery_at = NULL"))
    api.post(f"{S(api)}/monitoring-projects/{p['id']}/discover")
    assert not any(_advanced(q["q"]) for q in free_google["queries"][n:])


def test_collection_searches_plain_words_on_a_free_account(make_user, free_google,
                                                           owner_engine):
    api = make_user()
    b = _brand(api, aliases=("جازي",), competitors=("Mobilis",))
    p = _project(api, b["id"])
    _automation(api, p["id"], facebook_discovery="off")
    api.post(f"/api/v1/monitoring-projects/{p['id']}/runs")
    drain()
    serper = _summary(owner_engine, p["id"])["connectors"]["serper"]
    assert serper["status"] == "ok" and serper["mode"] == "plain", serper
    plain = [q for q in free_google["queries"] if not _advanced(q["q"])]
    words = {q["q"] for q in plain}
    assert {"Djezzy", "جازي", "Mobilis"} <= words
    assert {q["hl"] for q in plain if q["q"] == "جازي"} == {"ar"}


def test_refused_searches_are_an_error_and_discovery_retries_tomorrow(make_user, google,
                                                                     owner_engine):
    api = make_user()
    b = _brand(api, aliases=())
    p = _project(api, b["id"])
    google_refuses = httpx.Client(transport=httpx.MockTransport(
        lambda req: httpx.Response(400, json={"message": "Bad request"})))
    serper_mod.serper_client = lambda: google_refuses  # restored by the `google` fixture
    api.post(f"/api/v1/monitoring-projects/{p['id']}/runs")
    drain()
    summary = _summary(owner_engine, p["id"])
    assert summary["connectors"]["serper"]["status"] == "error"
    assert summary["facebook_discovery"]["status"] == "error"
    with owner_engine.begin() as c:
        due = c.execute(text("SELECT now() - discovery_at > interval '5 days' "
                             "FROM monitoring_projects")).scalar_one()
    assert due                                     # due again within a day, not in a week


# ------------------------------------------------------------- TikTok / YouTube discovery
def test_tiktok_and_youtube_candidates():
    assert tiktok_candidate("https://www.tiktok.com/@djezzy_dz/video/7312") == (
        "tiktok_profile", "https://www.tiktok.com/@djezzy_dz")
    assert tiktok_candidate("https://www.tiktok.com/tag/djezzy") is None
    assert tiktok_candidate("https://www.tiktok.com/discover/djezzy") is None
    assert tiktok_candidate("https://www.facebook.com/@x") is None
    assert youtube_candidate("https://www.youtube.com/@DjezzyOfficiel/videos") == (
        "youtube_channel", "https://www.youtube.com/@DjezzyOfficiel")
    assert youtube_candidate("https://m.youtube.com/channel/UCabcdefghijklmnopqrstuv") == (
        "youtube_channel", "https://www.youtube.com/channel/UCabcdefghijklmnopqrstuv")
    assert youtube_candidate("https://www.youtube.com/watch?v=abc") is None


def test_discovered_tiktok_and_youtube_accounts_wait_for_the_agents(make_user, monkeypatch,
                                                                   owner_engine):
    results = {
        "tiktok": [{"link": "https://www.tiktok.com/@djezzy_dz/video/1", "title": "Djezzy",
                    "snippet": ""}],
        "youtube": [{"link": "https://www.youtube.com/@DjezzyOfficiel", "title": "Djezzy",
                     "snippet": ""}],
    }

    def handler(req: httpx.Request) -> httpx.Response:
        q = json.loads(req.content)["q"]
        for host, items in results.items():
            if q.startswith(f"site:{host}.com"):
                return httpx.Response(200, json={"organic": items})
        return httpx.Response(200, json={"organic": []})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(serper_mod, "serper_client", lambda: client)
    monkeypatch.setattr(get_settings(), "serper_api_key", SecretStr("serper-key"))
    api = make_user()
    b = _brand(api, aliases=())
    p = _project(api, b["id"])
    res = api.post(f"{S(api)}/monitoring-projects/{p['id']}/discover").json()
    assert res["new"] == 2 and res["auto_added"] == []
    queue = {x["kind"]: x for x in _queue(api) if x["tenant_id"] == api.tenant_id}
    assert set(queue) == {"tiktok_profile", "youtube_channel"}
    base = f"{S(api)}/suggestions"
    for kind in ("tiktok_profile", "youtube_channel"):
        r = api.post(f"{base}/{queue[kind]['id']}/accept", json={})
        assert r.status_code == 200, r.text
    with owner_engine.begin() as c:
        rows = {r.kind: r for r in c.execute(text(
            "SELECT kind, url, connector, query, domain FROM sources "
            "WHERE discovered_via = 'facebook_discovery'"))}
    assert rows["tiktok_profile"].url == "https://www.tiktok.com/@djezzy_dz"
    assert rows["tiktok_profile"].query == "djezzy_dz"
    assert rows["youtube_channel"].connector == "youtube"
    assert rows["youtube_channel"].url == "https://www.youtube.com/@DjezzyOfficiel"
