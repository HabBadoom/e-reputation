"""Reporting & Analytics API, tab 1 and drill-down (docs/analytics.md): invariants between
the numbers shown and the mentions opened from them."""

from datetime import timedelta

import pytest

from tests.test_analytics_filters import NOW, _seed

E = "/api/v1/analytics/executive"
D = "/api/v1/analytics/drilldown"


@pytest.fixture
def api(make_user):
    api = make_user()
    r = api.post("/api/v1/brands", json={"name": "Djezzy"})
    assert r.status_code == 201, r.text
    _seed(api, r.json()["id"])
    api.brand_id = r.json()["id"]
    return api


def _get(api, url, **params):
    r = api.get(url, params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_executive_numbers_are_consistent(api):
    x = _get(api, E, period="7d")
    p = x["period"]
    assert p["granularity"] == "day" and p["timezone"] == "Africa/Algiers"
    assert p["previous_end"] == p["start"]
    k = x["kpis"]
    assert k["volume"]["value"] == 7 and k["volume"]["previous"] == 1
    assert k["volume"]["change"] == 6.0
    # 3 social posts/comments with likes 10 + comments 2; web articles report nothing
    assert k["engagement"]["value"] == 36 and k["engagement"]["coverage"] == round(3 / 7, 3)
    assert sum(b["volume"] for b in x["timeline"]) == 7
    assert sum(b["engagement"] for b in x["timeline"]) == 36
    assert k["volume"]["series"] == [b["volume"] for b in x["timeline"]]
    s = x["sentiment"]
    assert sum(s["counts"].values()) == s["total"] == 7
    assert s["counts"]["unanalysed"] == 1 and s["counts"]["uncertain"] == 1
    assert s["analysed"] == 5
    # 5 analysed < 10: no NSS, no presence score — said, not invented
    assert x["nss"]["value"] is None and x["nss"]["sample"] == 5
    assert k["nss"]["available"] is False and k["nss"]["reason"] == "sample_too_small"
    assert x["presence"]["entity"] == "Djezzy" and x["presence"]["value"] is None
    assert {c["entity"] for c in x["presence"]["compared"]} == {"Djezzy", "Ooredoo"}
    assert k["reach"]["available"] is False and k["reach"]["reason"] == "not_collected_yet"
    g = x["growth"]
    assert g[0]["key"] == "previous" and g[0]["value"] == 1
    assert g[-1]["key"] == "current" and g[-1]["value"] == 7
    assert g[0]["value"] + sum(st["delta"] for st in g[1:-1]) == g[-1]["value"]


def test_hourly_granularity_up_to_48h(api):
    x = _get(api, E, period="24h")
    assert x["period"]["granularity"] == "hour"
    assert 24 <= len(x["timeline"]) <= 25
    assert sum(b["volume"] for b in x["timeline"]) == x["kpis"]["volume"]["value"]


def test_every_point_opens_its_mentions(api):
    x = _get(api, E, period="7d")
    for key, n in x["sentiment"]["counts"].items():
        d = _get(api, D, period="7d", d_sentiment=key, limit=100)
        assert d["total"] == n and len(d["items"]) == n, key
    channels = {st["key"] for st in x["growth"][1:-1]}
    assert sum(_get(api, D, period="7d", d_channel=c)["total"] for c in channels) == 7
    for b in x["timeline"]:
        if b["volume"]:
            d = _get(api, D, period="7d", d_day=b["t"][:10])
            assert d["total"] == b["volume"], b
    # global filters stay applied on top of the point
    d = _get(api, D, period="7d", channel=["facebook"], d_sentiment="positive")
    assert d["total"] == 1
    # providers never show
    items = _get(api, D, period="7d", limit=100)["items"]
    assert items and all(i["connector"] in ("social", "web", "rss") for i in items)
    assert all(i["collection_method"] != "scanner" for i in items)


def test_drilldown_sorts_by_engagement(api):
    d = _get(api, D, period="7d", sort="engagement", limit=3)
    assert len(d["items"]) == 3 and all(i["engagement"] for i in d["items"])


def test_competitors_only_when_asked(api):
    x = _get(api, E, period="7d", entity_type=["brand", "competitor"])
    assert x["kpis"]["volume"]["value"] == 7          # 6 Djezzy + 1 Ooredoo
    d = _get(api, D, period="7d", entity_type=["competitor"])
    assert d["total"] == 1 and d["items"][0]["entity_name"] == "Ooredoo"


def test_custom_period_and_validation(api):
    start = (NOW - timedelta(days=3)).isoformat()
    end = (NOW + timedelta(hours=1)).isoformat()
    x = _get(api, E, start=start, end=end)
    assert x["period"]["granularity"] == "day" and x["kpis"]["volume"]["value"] == 7
    assert api.get(E, params={"start": start}).status_code == 400
    assert api.get(E, params={"start": end, "end": start}).status_code == 400
    assert api.get(E, params={"period": "1y"}).status_code == 422


def test_isolation(api, make_user):
    other = make_user()
    x = _get(other, E, period="7d")
    assert x["kpis"]["volume"]["value"] == 0
    assert x["presence"]["available"] is False
    assert _get(other, D, period="7d")["total"] == 0
    assert other.get(E, params={"brand_id": api.brand_id}).status_code == 404


def test_sentiment_tab_numbers_and_drilldowns(api):
    x = _get(api, "/api/v1/analytics/sentiment", period="7d")
    assert x["total"] == 7 and x["analysed"] == 6
    assert x["others"] == {"mixed": 1, "uncertain": 1, "unanalysed": 1}
    ch = {r["channel"]: r for r in x["by_channel"]}
    assert ch["facebook"] == {"channel": "facebook", "positive": 1, "neutral": 0,
                              "negative": 1, "other": 0}
    assert ch["web"]["other"] == 2 and ch["rss"]["other"] == 1
    drawn = sum(b["positive"] + b["neutral"] + b["negative"] for b in x["timeline"])
    assert drawn == 4
    em = {e["key"]: e for e in x["emotions"]}
    assert em["joy"]["count"] == 2 and em["joy"]["share"] == round(2 / 6, 4)
    it = {e["key"]: e["count"] for e in x["intents"]}
    assert it == {"complaint": 2, "praise": 1}
    assert x["topics_shown"] == 3 and x["topics_total"] == 3

    def total(**point):
        return _get(api, D, period="7d", **point)["total"]

    for r in x["by_channel"]:
        for s in ("positive", "neutral", "negative"):
            assert total(d_channel=r["channel"], d_sentiment=s) == r[s], (r, s)
    for b in x["timeline"]:
        for s in ("positive", "neutral", "negative"):
            if b[s]:
                assert total(d_day=b["t"][:10], d_sentiment=s) == b[s]
    for e in x["emotions"]:
        assert total(d_emotion=e["key"]) == e["count"]
    for e in x["intents"]:
        assert total(d_intent=e["key"]) == e["count"]
    links = {(lk["source"], lk["target"]): lk["value"] for lk in x["sankey_links"]}
    assert links[("channel:facebook", "topic:prix")] == 2
    assert links[("topic:prix", "sentiment:negative")] == 1
    assert ("topic:service client", "sentiment:mixed") not in links
    for (src, dst), v in links.items():
        a, b = src.split(":", 1), dst.split(":", 1)
        assert total(**{f"d_{a[0]}": a[1], f"d_{b[0]}": b[1]}) == v, (src, dst)


def test_competition_tab_numbers_and_drilldowns(api, make_user):
    C = "/api/v1/analytics/competition"
    x = _get(api, C, period="7d")
    assert x["available"] and x["brand"] == "Djezzy"
    e = {r["entity"]: r for r in x["entities"]}
    assert set(e) == {"Djezzy", "Ooredoo"}                 # products are not compared
    assert x["entities"][0]["entity"] == "Djezzy" and e["Djezzy"]["is_brand"]
    assert e["Djezzy"]["volume"] == 6 and e["Ooredoo"]["volume"] == 1
    assert round(sum(r["sov_volume"] for r in x["entities"]), 6) == 100.0
    assert e["Djezzy"]["sov_engagement"] == 100.0
    assert (e["Djezzy"]["positive"], e["Djezzy"]["neutral"], e["Djezzy"]["negative"],
            e["Djezzy"]["other"]) == (2, 1, 1, 2)
    assert e["Djezzy"]["nss"] is None                       # 5 analysed < 10
    assert e["Djezzy"]["matrix_nss"] == 20.0                # the matrix places it anyway
    assert x["medians"]["nss"] is not None
    assert sum(b["counts"]["Djezzy"] for b in x["timeline"]) == 6
    for b in x["timeline"]:
        if sum(b["counts"].values()):
            assert round(sum(b["shares"].values()), 6) == 100.0
    t = {r["topic"]: r for r in x["topics"]}
    assert t["prix"]["counts"] == {"Djezzy": 2, "Ooredoo": 1}
    assert t["prix"]["shares"]["Ooredoo"] == 1.0

    def total(**point):
        return _get(api, D, period="7d", entity_type=["brand", "competitor"], **point)["total"]

    for r in x["entities"]:
        assert total(d_entity=r["entity"]) == r["volume"]
        for s in ("positive", "neutral", "negative"):
            assert total(d_entity=r["entity"], d_sentiment=s) == r[s]
    for r in x["topics"]:
        for ent, n in r["counts"].items():
            assert total(d_entity=ent, d_topic=r["topic"]) == n
    for b in x["timeline"]:
        for ent, n in b["counts"].items():
            if n:
                assert total(d_entity=ent, d_day=b["t"][:10]) == n
    assert _get(make_user(), C, period="7d")["reason"] == "choose_brand"


def test_crisis_tab_velocity_and_detractors(api):
    x = _get(api, "/api/v1/analytics/crisis", period="7d")
    assert len(x["velocity"]) == 72
    assert sum(v["value"] for v in x["velocity"]) == 7
    assert x["anomalies"] == 0 and x["min_count"] == 5      # 1 mention an hour is no surge
    for v in x["velocity"]:
        if v["value"]:
            assert _get(api, D, period="7d", d_day=v["t"][:10],
                        d_hour=int(v["t"][11:13]))["total"] == v["value"], v
    d = x["detractors"]
    assert d[0]["source"] == "acc-1" and d[0]["negative"] == 1 and d[0]["total"] == 3
    assert all("scanner" not in r["source"] and "scanner" not in r["label"] for r in d)
    for r in d:
        got = _get(api, D, period="7d", d_source=r["source"], d_sentiment="negative")
        assert got["total"] == r["negative"]
    assert x["crises"] == []
    short = _get(api, "/api/v1/analytics/crisis", period="24h")
    assert len(short["velocity"]) <= 24


def test_audience_tab_and_drilldowns(api):
    x = _get(api, "/api/v1/analytics/audience", period="7d")
    assert x["total"] == 7
    assert [w["word"] for w in x["words"]] == ["texte"]           # "Djezzy" is the brand
    assert x["words"][0]["count"] == 7
    assert _get(api, D, period="7d", d_word="TEXTE")["total"] == 7
    t = {c["topic"]: c for c in x["topics"]}
    assert t["prix"]["volume"] == 2 and t["prix"]["positive"] == 1 and t["prix"]["negative"] == 1
    assert sum(c["count"] for c in x["heatmap"]) == 7
    for c in x["heatmap"]:
        assert _get(api, D, period="7d", d_weekday=c["weekday"], d_hour=c["hour"])["total"] \
            == c["count"]
    src = {s["source"]: s for s in x["sources"]}
    assert src["acc-1"]["volume"] == 3 and src["x.dz"]["volume"] == 4
    for s in x["sources"]:
        assert _get(api, D, period="7d", d_source=s["source"])["total"] == s["volume"]
    assert x["hashtags"] == [] and x["influencers"] == []
    # Collected today: nothing to compare the period with, so no "Tendances".
    assert x["trends"]["comparable"] is False and x["trends"]["words"] == []


def test_cloud_trends_once_history_covers_the_previous_period(api, owner_engine):
    from sqlalchemy import text as sql
    with owner_engine.begin() as c:
        c.execute(sql("UPDATE mentions SET collected_at = collected_at - interval '30 days' "
                      "WHERE tenant_id = :t"), {"t": api.tenant_id})
    tr = _get(api, "/api/v1/analytics/audience", period="7d")["trends"]
    assert tr["comparable"] is True
    w = {t["word"]: t for t in tr["words"]}
    assert w["texte"]["count"] == 7 and w["texte"]["previous"] == 1   # the fixture has one older
