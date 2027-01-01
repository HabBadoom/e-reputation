"""Analytics enrichment (migration 0024, docs/analytics.md P6): hashtags and emojis computed by
Postgres, estimated reach, tags on mentions, event annotations."""

import hashlib
import uuid
from datetime import UTC, datetime, timedelta

from app.connectors import apify
from app.db.models import Mention, MentionAnalysis
from app.db.session import session_scope, set_context

E = "/api/v1/analytics/executive"
D = "/api/v1/analytics/drilldown"
NOW = datetime.now(UTC)


def _brand(api):
    r = api.post("/api/v1/brands", json={"name": "Djezzy"})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _mention(api, brand_id, text, *, views=None, followers=None, hours=2,
             publisher="Compte Test", engagement=None, content="post", parent=None, scanner=None,
             platform="tiktok"):
    tenant = uuid.UUID(api.tenant_id)
    url = f"https://x.dz/{uuid.uuid4().hex[:10]}"
    with session_scope() as db:
        set_context(db, tenant_id=tenant, user_id=None)
        m = Mention(id=uuid.uuid4(), tenant_id=tenant, brand_id=uuid.UUID(brand_id),
                    entity_type="brand", entity_name="Djezzy", url=url, canonical_url=url,
                    domain="x.dz", title="", original_text=text, snippet="",
                    published_at=NOW - timedelta(hours=hours), published_at_source="page_metadata",
                    collection_method="third_party_provider", connector="apify",
                    connector_version="1", verification_status="provider_record",
                    platform=platform, content_type=content, publisher=publisher,
                    parent_mention_id=uuid.UUID(parent) if parent else None,
                    raw={"scanner": scanner} if scanner else {},
                    engagement=engagement if engagement is not None else {
                        "likes": 3, **({"views": views} if views is not None else {})},
                    author_followers=followers,
                    content_hash=hashlib.sha256(url.encode()).hexdigest())
        db.add(m)
        db.flush()
        db.add(MentionAnalysis(mention_id=m.id, tenant_id=tenant, status="done",
                               sentiment="negative", about_target="yes", sarcasm="no",
                               agreement=1.0, analysed_at=NOW))
        return str(m.id)


def _get(api, url, **params):
    r = api.get(url, params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_hashtags_emojis_and_reach(make_user):
    api = make_user()
    b = _brand(api)
    _mention(api, b, "Réseau en panne #Djezzy #جازي_4G 😡😡", views=1000)
    _mention(api, b, "#djezzy toujours rien 😡 👍🏽", followers=250)
    _mention(api, b, "mail@x.com#notag &#39; sans hashtag")
    with session_scope() as db:
        set_context(db, tenant_id=uuid.UUID(api.tenant_id), user_id=None)
        from app.analytics import filters as af
        f = af.AnalyticsFilters(tenant_id=uuid.UUID(api.tenant_id), start=NOW - timedelta(days=1),
                                end=NOW + timedelta(hours=1))
        assert af.breakdown(db, f, "hashtag") == {"djezzy": 2, "جازي_4g": 1}
        assert af.breakdown(db, f, "emoji") == {"😡": 2, "👍": 1}
    assert _get(api, D, period="7d", d_hashtag="DJEZZY")["total"] == 2
    assert _get(api, D, period="7d", d_emoji="😡")["total"] == 2
    k = _get(api, E, period="7d")["kpis"]["reach"]
    assert k["available"] and k["value"] == 1250 and k["coverage"] == round(2 / 3, 3)


def test_reach_stays_unavailable_without_views_or_followers(make_user):
    api = make_user()
    _mention(api, _brand(api), "rien")
    k = _get(api, E, period="7d")["kpis"]["reach"]
    assert k["available"] is False and k["reason"] == "not_collected_yet"


def test_tags_filter_and_drilldown(make_user, platform_admin):
    api = make_user()
    b = _brand(api)
    m1 = _mention(api, b, "un")
    _mention(api, b, "deux")
    console = f"/api/v1/admin/tenants/{api.tenant_id}"
    assert api.post("/api/v1/tags", json={"name": "Client"}).status_code in (404, 405)
    assert api.post(f"{console}/tags", json={"name": "Client"}).status_code == 403
    assert api.get("/api/v1/tags").status_code == 403          # AynPulse team only
    platform_admin(api)
    r = api.post(f"{console}/tags", json={"name": "  À traiter ", "color": "red"})
    assert r.status_code == 201 and r.json()["name"] == "À traiter"
    tag = r.json()["id"]
    assert api.post(f"{console}/tags", json={"name": "à TRAITER"}).status_code == 409
    assert api.post(f"{console}/tags", json={"name": "x", "color": "neon"}).status_code == 422
    assert api.put(f"{console}/mentions/{m1}/tags/{tag}").status_code == 204
    assert api.put(f"{console}/mentions/{m1}/tags/{tag}").status_code == 204    # idempotent
    assert api.get("/api/v1/tags").json()[0]["mentions"] == 1
    assert _get(api, E, period="7d", tag=[tag])["kpis"]["volume"]["value"] == 1
    d = _get(api, D, period="7d", d_tag=tag)
    assert d["total"] == 1 and d["items"][0]["tags"][0]["name"] == "À traiter"
    other = platform_admin(make_user())
    assert other.put(f"/api/v1/admin/tenants/{other.tenant_id}/mentions/{m1}/tags/{tag}"
                     ).status_code == 404
    listed = other.get(f"{console}/mentions", params={"tag": tag}).json()
    assert listed["total"] == 1 and listed["items"][0]["tags"][0]["name"] == "À traiter"
    assert other.get("/api/v1/tags").json() == []
    assert api.delete(f"{console}/mentions/{m1}/tags/{tag}").status_code == 204
    assert _get(api, D, period="7d", d_tag=tag)["total"] == 0
    assert api.delete(f"{console}/tags/{tag}").status_code == 204
    assert api.get("/api/v1/tags").json() == []


def test_event_annotations_on_the_timeline(make_user):
    api = make_user()
    b = _brand(api)
    _mention(api, b, "un")
    at = (NOW - timedelta(days=2)).isoformat()
    r = api.post("/api/v1/analytics/events", json={"occurred_at": at, "label": "Lancement 5G",
                                                  "brand_id": b})
    assert r.status_code == 201, r.text
    ev = [e for e in _get(api, E, period="7d")["events"] if e["kind"] == "annotation"]
    assert len(ev) == 1 and ev[0]["label"] == "Lancement 5G"
    assert make_user().get("/api/v1/analytics/events").json() == []
    assert api.delete(f"/api/v1/analytics/events/{r.json()['id']}").status_code == 204
    assert not [e for e in _get(api, E, period="7d")["events"] if e["kind"] == "annotation"]


def test_collectors_report_followers():
    item = apify._tiktok({"id": "1", "webVideoUrl": "https://tiktok.com/@a/video/1", "text": "x",
                          "authorMeta": {"name": "a", "fans": 1234}})
    assert item is not None and item.author_followers == 1234
    item = apify._tiktok({"id": "2", "webVideoUrl": "https://tiktok.com/@a/video/2", "text": "x",
                          "authorMeta": {"name": "a"}})
    assert item is not None and item.author_followers is None


def test_audience_hashtags_and_influencers(make_user):
    api = make_user()
    b = _brand(api)
    _mention(api, b, "#panne encore 😡", followers=10_000)
    _mention(api, b, "#panne #réseau", followers=10_000)
    x = _get(api, "/api/v1/analytics/audience", period="7d")
    assert x["hashtags"][0] == {"key": "panne", "count": 2, "avg_engagement": 3.0}
    assert x["emojis"][0]["key"] == "😡"
    inf = x["influencers"]
    assert len(inf) == 1 and inf[0]["followers"] == 10_000 and inf[0]["mentions"] == 2
    assert inf[0]["rate"] == round(3 / 10_000, 5) and inf[0]["sentiment"] == "negative"
    assert _get(api, D, period="7d", d_source=inf[0]["source"])["total"] == 2


def test_who_drives_the_discussion_without_followers(make_user):
    """Facebook and YouTube give no follower count: people are ranked by what they start."""
    api = make_user()
    b = _brand(api)
    post = _mention(api, b, "Djezzy en panne", publisher="Amine B.", engagement={"reactions": 5})
    for i in range(3):          # comments read under the post, that the network did not count
        _mention(api, b, f"Pareil chez moi {i}", publisher=f"Passant {i}", engagement={},
                 content="comment", parent=post)
    for name, times in (("Lina", 3), ("Omar", 2)):     # nobody answers Omar: left out
        for i in range(times):
            _mention(api, b, f"Djezzy trop cher {name} {i}", publisher=name, engagement={},
                     content="comment")
    _mention(api, b, "Djezzy lent", publisher="WarmBlueberry9058", engagement={"reactions": 50},
             platform="facebook")           # an anonymous member of a group
    _mention(api, b, "Vu au Scanner", publisher="Groupe Oran", engagement={},
             scanner={"reactions": 20, "comments": 4, "shares": None, "entry_id": "e1"})
    for name in ("Djezzy Algérie", "Participant anonyme", None):
        _mention(api, b, f"Djezzy {name}", publisher=name, engagement={"reactions": 900})
    inf = _get(api, "/api/v1/analytics/audience", period="7d")["influencers"]
    assert [(i["label"], i["engagement"], i["mentions"]) for i in inf] == [
        ("Groupe Oran", 24, 1), ("Amine B.", 8, 1), ("Lina", 0, 3)]
    assert inf[0]["followers"] is None and inf[0]["rate"] is None
    assert _get(api, D, period="7d", d_source=inf[2]["source"])["total"] == 3
