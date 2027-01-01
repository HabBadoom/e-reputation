"""P9: wilayas named in mentions (migration 0026) and how stories spread (reposts, comment
threads)."""

import hashlib
import uuid
from datetime import UTC, datetime, timedelta

from app.db.models import Mention
from app.db.session import session_scope, set_context

D = "/api/v1/analytics/drilldown"
NOW = datetime.now(UTC)


def _brand(api):
    r = api.post("/api/v1/brands", json={"name": "Djezzy"})
    assert r.status_code == 201, r.text
    return r.json()["id"]


FANS = "Page Djezzy fans"


def _add(api, brand_id, text, *, domain="x.dz", hours=2, duplicate_of=None, parent=None,
         social=False, content="post", title="", engagement=None, scanner=None,
         publisher=FANS, raw=None, geo="unknown", path=None):
    tenant = uuid.UUID(api.tenant_id)
    url = f"https://{domain}/{path or uuid.uuid4().hex[:10]}"
    mid = uuid.uuid4()
    with session_scope() as db:
        set_context(db, tenant_id=tenant, user_id=None)
        db.add(Mention(id=mid, tenant_id=tenant, brand_id=uuid.UUID(brand_id),
                       entity_type="brand", entity_name="Djezzy", url=url, canonical_url=url,
                       domain=domain, title=title, original_text=text, snippet="",
                       published_at=NOW - timedelta(hours=hours),
                       published_at_source="page_metadata",
                       collection_method="third_party_provider" if social else "search_api",
                       connector="apify" if social else "serper", connector_version="1",
                       verification_status="provider_record" if social else "feed_item",
                       platform="facebook" if social else None,
                       content_type=content if social else None,
                       author_external_id=publisher if social else None,
                       publisher=publisher if social or publisher != FANS else None,
                       engagement=engagement, geo=geo,
                       raw={**(raw or {}), **({"scanner": scanner} if scanner else {})},
                       duplicate_of=duplicate_of, parent_mention_id=parent,
                       content_hash=hashlib.sha256(url.encode()).hexdigest()))
    return mid


def _get(api, url, **params):
    r = api.get(url, params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_wilayas_named_in_mentions(make_user):
    api = make_user()
    b = _brand(api)
    _add(api, b, "Coupure à Oran et à Tizi-Ouzou depuis ce matin")
    _add(api, b, "انقطاع الشبكة في وهران وبقسنطينة")
    _add(api, b, "La Mascara de Mila : rien à voir. L'Algérie entière.")      # no wilaya
    _add(api, b, "Réseau parfait dans la capitale, الجزائر العاصمة")
    _add(api, b, "Coupure à Bou Saâda et à Aflou ; Massaad le chanteur")     # 2025 wilayas
    g = _get(api, "/api/v1/analytics/geography", period="7d")
    assert g["total"] == 5 and g["located"] == 4
    w = {r["code"]: r for r in g["wilayas"]}
    assert set(w) == {"31", "15", "25", "16", "59", "68"}
    assert w["68"]["name_fr"] == "Bou Saâda" and w["59"]["name_ar"] == "آفلو"
    assert w["31"]["count"] == 2 and w["31"]["name_fr"] == "Oran" and w["31"]["name_ar"] == "وهران"
    for r in g["wilayas"]:
        assert _get(api, D, period="7d", d_wilaya=r["code"])["total"] == r["count"]
    assert _get(api, D, period="7d", d_wilaya="1")["total"] == 0          # "1" means "01"


def test_cascades_and_conversations(make_user):
    api = make_user()
    b = _brand(api)
    origin = _add(api, b, "Djezzy augmente ses prix", domain="tsa-algerie.com", hours=10)
    _add(api, b, "Djezzy augmente ses prix", domain="algerie360.com", hours=8,
         duplicate_of=origin)
    _add(api, b, "Djezzy augmente ses prix", domain="dzair-daily.dz", hours=5,
         duplicate_of=origin)
    post = _add(api, b, "Nouvelle offre 4G", social=True, hours=6)
    for i in range(3):
        _add(api, b, f"commentaire {i}", social=True, content="comment", hours=5, parent=post)
    x = _get(api, "/api/v1/analytics/propagation", period="7d")
    assert len(x["cascades"]) == 2                  # and the post people commented
    c = x["cascades"][0]
    assert c["origin"]["label"] == "tsa-algerie.com"                     # patient zero
    assert [r["label"] for r in c["reposts"]] == ["algerie360.com", "dzair-daily.dz"]
    assert c["hours_to_last"] == 5.0
    conv = x["conversations"]
    assert len(conv) == 1 and conv[0]["comments"] == 3 and conv[0]["label"] == "Page Djezzy fans"
    other = make_user()
    assert _get(other, "/api/v1/analytics/propagation", period="7d") == {
        "cascades": [], "flows": [], "conversations": []}


def test_whole_spread_and_reported_comments(make_user):
    """Close texts count as relays, the public's response is attached, and the comments the
    network or the Scanner reports are counted even when none was collected."""
    api = make_user()
    b = _brand(api)
    _add(api, b, "x", title="Djezzy lance une nouvelle offre internet illimitée étudiants",
         domain="tsa-algerie.com", hours=30)
    _add(api, b, "y", title="Nouvelle offre internet illimitée pour étudiants chez Djezzy",
         domain="algerie360.com", hours=26)
    _add(api, b, "Nouvelle offre internet illimitée étudiants Djezzy", social=True, hours=20,
         publisher="Tech DZ", engagement={"reactions": 40, "comments": 12, "shares": 7})
    _add(api, b, "Match de football ce soir à Oran contre Blida", domain="sport.dz", hours=25)
    _add(api, b, "Panne générale du réseau", social=True, hours=5, publisher="Oran Infos",
         scanner={"entry_id": "e1", "comments": 30, "reactions": None, "shares": None})
    _add(api, b, "Djezzy toujours en panne", social=True, hours=4, content="comment",
         publisher="Ali", raw={"parent_url": "https://facebook.com/posts/9",
                               "container": "Groupe Bejaia"})
    x = _get(api, "/api/v1/analytics/propagation", period="7d")
    c = x["cascades"][0]
    assert c["origin"]["label"] == "tsa-algerie.com" and c["hours_to_last"] == 10.0
    assert [(r["label"], r["hours"], r["same_text"]) for r in c["reposts"]] == [
        ("algerie360.com", 4.0, False), ("Tech DZ", 10.0, False)]
    assert (c["reposts"][1]["comments"], c["reposts"][1]["shares"], c["public"]) == (12, 7, 59)
    assert "sport.dz" not in str(x)                          # published once, not passed on
    assert [(v["label"], v["comments"], v["excerpt"][:5]) for v in x["conversations"]] == [
        ("Oran Infos", 30, "Panne"), ("Tech DZ", 12, "Nouve"), ("Groupe Bejaia", 1, "")]


def test_story_keeps_its_relays_of_unknown_zone(make_user):
    """The page shows Algeria first. A Facebook post that names no country still belongs to the
    Algerian story it relays; a foreign one does not, nor a story without Algerian sign."""
    api = make_user()
    b = _brand(api)
    title = "Djezzy annonce une hausse des tarifs internet en février"
    _add(api, b, "x", title=title, domain="tsa-algerie.com", hours=30, geo="dz")
    _add(api, b, title, social=True, hours=20, publisher="Infos", engagement={"comments": 9})
    _add(api, b, title, domain="abroad.fr", title=title, hours=10, geo="foreign")
    _add(api, b, "Rien de spécial chez Djezzy", social=True, hours=6, publisher="Ailleurs",
         engagement={"comments": 50})
    asked = _add(api, b, "Djezzy en panne ?", social=True, hours=5, publisher="Forum")
    _add(api, b, "Oui, en panne à Oran", social=True, hours=4, content="comment", parent=asked,
         publisher="Ali", geo="dz")
    x = _get(api, "/api/v1/analytics/propagation", period="7d", zone="dz")
    assert [r["label"] for r in x["cascades"][0]["reposts"]] == ["Infos"]
    assert [v["label"] for v in x["conversations"]] == ["Infos", "Forum"]
    everywhere = _get(api, "/api/v1/analytics/propagation", period="7d")
    assert {v["label"] for v in everywhere["conversations"]} == {"Infos", "Forum", "Ailleurs"}
    assert len(everywhere["cascades"][0]["reposts"]) == 2


def test_passages_between_media(make_user):
    """Web → Facebook by a link or a close text; editions of one site and search engines are
    not relays; one post read several times is listed once."""
    api = make_user()
    b = _brand(api)
    title = "Djezzy annonce une hausse des tarifs internet en février"
    art = _add(api, b, "x", title=title, domain="tsa-algerie.com", hours=30)
    with session_scope() as db:
        set_context(db, tenant_id=uuid.UUID(api.tenant_id), user_id=None)
        url = db.get(Mention, art).url
    _add(api, b, title, title=title, domain="news.tsa-algerie.com", hours=28)
    _add(api, b, title, title=title, domain="www.google.com", hours=27)
    _add(api, b, f"Regardez ça {url}?fbclid=1", social=True, hours=26, publisher="Infos")
    _add(api, b, title, title=title, domain="elwatan.dz", hours=20)
    for words in ("GRANDE PANDA FIAT LIVAN 16-254", "FIAT GRANDE PANDA 16-254 LIFAN"):
        _add(api, b, words, domain="facebook.com", social=True, hours=5, publisher=None,
             engagement={"comments": 5})
    x = _get(api, "/api/v1/analytics/propagation", period="7d")
    relays = x["cascades"][0]["reposts"]
    assert [(r["label"], r["channel"], r["via"]) for r in relays] == [
        ("Infos", "facebook", "tsa-algerie.com"), ("elwatan.dz", "web", "")]
    assert x["flows"] == [
        {"source": "web", "target": "facebook", "stories": 1, "relays": 1, "hours": 4.0},
        {"source": "web", "target": "web", "stories": 1, "relays": 1, "hours": 10.0}]
    assert [(c["label"], c["comments"]) for c in x["conversations"]] == [("", 5)]


def test_posts_found_by_web_search_belong_to_their_network(make_user):
    api = make_user()
    b = _brand(api)
    title = "Djezzy annonce une hausse des tarifs internet en février"
    _add(api, b, "x", title=title, domain="www.youtube.com", hours=30, path="watch?v=abc")
    _add(api, b, "x", title=title, domain="dznews.dz", hours=22)
    _add(api, b, "x", title=title, domain="facebook.com", hours=5, path="DzInfos/posts/12")
    _add(api, b, "x", title=title, domain="m.facebook.com", hours=4, path="groups/9/posts/3")
    x = _get(api, "/api/v1/analytics/propagation", period="7d")
    c = x["cascades"][0]
    assert [(n["channel"], n["label"]) for n in [c["origin"], *c["reposts"]]] == [
        ("youtube", ""), ("web", "dznews.dz"), ("facebook", "DzInfos"), ("facebook", "")]
    assert {(f["source"], f["target"], f["relays"]) for f in x["flows"]} == {
        ("youtube", "web", 1), ("youtube", "facebook", 2)}


def test_network_pages_found_by_web_search_count_for_their_network(make_user):
    """Everywhere: channel filter, posts and articles, authors, mention list."""
    api = make_user()
    b = _brand(api)
    _add(api, b, "Djezzy en panne", domain="www.youtube.com", publisher="YouTube · Echorouk")
    _add(api, b, "Djezzy en panne encore", domain="m.facebook.com", publisher="Facebook")
    _add(api, b, "Djezzy : les prix", domain="notfacebook.com", publisher="Le site")
    drill = "/api/v1/analytics/drilldown"
    for channel, n in (("youtube", 1), ("facebook", 1), ("web", 1)):
        got = _get(api, drill, period="7d", channel=channel)
        assert got["total"] == n, channel
    press = _get(api, "/api/v1/analytics/press", period="7d")
    assert (press["articles"], press["posts"]) == (1, 2)
    assert {(x["label"], x["channel"]) for x in press["sources"]} == {
        ("Echorouk", "youtube"), ("m.facebook.com", "facebook"), ("notfacebook.com", "web")}
    assert {m["platform"] for m in _get(api, "/api/v1/mentions")["items"]} == {
        "youtube", "facebook", None}


def test_trends_compare_two_halves_of_a_short_history(make_user, owner_engine):
    from sqlalchemy import text as sql
    api = make_user()
    b = _brand(api)
    for hours in (3, 4, 5):
        _add(api, b, "Rupture fibre chez Djezzy", hours=hours)
    for hours in (100, 101, 102, 103):
        _add(api, b, "Promotion fibre chez Djezzy", hours=hours)
    audience = "/api/v1/analytics/audience"
    tr = _get(api, audience, period="30d")["trends"]
    assert tr["comparable"] is False and tr["words"] == []          # collected today only
    with owner_engine.begin() as c:
        c.execute(sql("UPDATE mentions SET collected_at = collected_at - interval '6 days' "
                      "WHERE tenant_id = :t"), {"t": api.tenant_id})
    tr = _get(api, audience, period="30d")["trends"]
    assert tr["comparable"] is True and tr["total"] == 3
    assert tr["previous_start"] < tr["start"] < tr["end"]
    w = {t["word"]: t for t in tr["words"]}
    assert (w["rupture"]["count"], w["rupture"]["previous"]) == (3, 0)
    assert "promotion" not in w and "fibre" not in w                # no more than before
