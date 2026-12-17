"""Analytics tab "Insights" (app/modules/analytics/insights.py): signals, ranking, drill-down,
AI sentences cached by their numbers, templates without AI."""

import hashlib
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import SecretStr

from app.core.config import get_settings
from app.db.models import Mention, MentionAnalysis
from app.db.session import session_scope, set_context
from app.modules.analytics.insights import rank
from app.nlp.llm import LLMResult

URL = "/api/v1/analytics/top-insights"
D = "/api/v1/analytics/drilldown"
NOW = datetime.now(UTC).replace(microsecond=0)


def _add(db, tenant, brand, *, entity="Djezzy", etype="brand", days=1.0, sentiment="neutral",
         topics=(), intents=(), engagement=None, platform="facebook"):
    url = f"https://x.dz/{uuid.uuid4().hex[:12]}"
    m = Mention(id=uuid.uuid4(), tenant_id=tenant, brand_id=brand, entity_type=etype,
                entity_name=entity, url=url, canonical_url=url, domain="facebook.com",
                title="t", original_text="Djezzy rani ndir", snippet="",
                published_at=NOW - timedelta(days=days), published_at_source="page_metadata",
                collection_method="third_party_provider", connector="apify",
                connector_version="1", verification_status="feed_item", platform=platform,
                content_type="post", raw={}, author_external_id=f"acc-{uuid.uuid4().hex[:6]}",
                engagement=engagement or {"likes": 3}, geo="dz",
                content_hash=hashlib.sha256(url.encode()).hexdigest())
    db.add(m)
    db.flush()
    db.add(MentionAnalysis(mention_id=m.id, tenant_id=tenant, status="done", sentiment=sentiment,
                           language="ar-DZ", about_target="yes", emotions=[],
                           topics=list(topics), intents=list(intents), sarcasm="no",
                           agreement=1.0, analysed_at=NOW))


@pytest.fixture
def api(make_user):
    api = make_user()
    r = api.post("/api/v1/brands", json={"name": "Djezzy"})
    assert r.status_code == 201, r.text
    api.brand_id = r.json()["id"]
    tenant, brand = uuid.UUID(api.tenant_id), uuid.UUID(api.brand_id)
    with session_scope() as db:
        set_context(db, tenant_id=tenant, user_id=None)
        # This week: price complaints jump (2 → 14, 10 negative), a post takes off.
        for i in range(14):
            _add(db, tenant, brand, days=1 + i % 5, topics=["prix"],
                 sentiment="negative" if i < 10 else "neutral",
                 intents=["complaint"] if i < 8 else [])
        for _ in range(6):
            _add(db, tenant, brand, days=2, topics=["reseau"], sentiment="positive")
        _add(db, tenant, brand, days=1, sentiment="negative", topics=["prix"],
             engagement={"likes": 4200, "comments": 800, "shares": 300})
        # A competitor doubles.
        for i in range(24):
            _add(db, tenant, brand, entity="Mobilis", etype="competitor", days=1 + i % 6,
                 sentiment="positive")
        # The week before.
        for _ in range(2):
            _add(db, tenant, brand, days=9, topics=["prix"], sentiment="neutral")
        for _ in range(10):
            _add(db, tenant, brand, days=10, topics=["reseau"], sentiment="positive")
        for _ in range(10):
            _add(db, tenant, brand, entity="Mobilis", etype="competitor", days=10,
                 sentiment="neutral")
    return api


def test_top_five_by_impact_with_their_mentions(api):
    r = api.get(URL, params={"period": "7d", "brand_id": api.brand_id})
    assert r.status_code == 200, r.text
    body = r.json()
    items = body["items"]
    assert 1 <= len(items) <= 5 and body["total"] == 21
    kinds = [i["kind"] for i in items]
    assert {"topic_rising", "complaints", "competitor_rising", "viral"} & set(kinds), kinds
    assert [i["impact"] for i in items] == sorted((i["impact"] for i in items), reverse=True)
    assert len({i["params"].get("topic") for i in items if i["params"].get("topic")}) == \
        len([i for i in items if i["params"].get("topic")])          # one insight per topic
    for i in items:
        assert i["text"] is None                     # no AI in tests: the template is used
        assert i["tone"] in ("risk", "opportunity", "info") and 1 <= i["impact"] <= 100
        if i["drill"]:
            q = [("period", "7d"), ("brand_id", api.brand_id)]
            for k, v in i["drill"].items():
                if k == "entity_types":
                    q += [("entity_type", e) for e in v]
                else:
                    q.append((f"d_{k}", v))
            assert api.get(D, params=q).json()["total"] > 0, i
    viral = next(i for i in items if i["kind"] == "viral")
    assert viral["params"]["engagement"] == 5300 and viral["url"] and viral["tone"] == "risk"
    rising = next((i for i in items if i["kind"] == "competitor_rising"), None)
    if rising:
        assert rising["params"]["competitor"] == "Mobilis"


def test_quiet_period_says_nothing_made_up(make_user):
    api = make_user()
    r = api.get(URL, params={"period": "7d"})
    assert r.status_code == 200 and r.json()["items"] == []


class FakeLLM:
    name = "fake"
    calls = 0

    def complete_json(self, **kw):
        FakeLLM.calls += 1
        assert "<data>" in kw["user"] and "French" in kw["user"]
        n = kw["user"].count('"kind"')
        return LLMResult({"insights": [{"id": i, "text": f"Phrase {i}."} for i in range(n)]},
                         "fake", 10, 10)


def test_ai_sentences_are_cached_by_their_numbers(api, monkeypatch, owner_engine):
    from sqlalchemy import text
    monkeypatch.setattr(get_settings(), "openai_api_key", SecretStr("sk-test"))
    monkeypatch.setattr(get_settings(), "nlp_models", ["test-model"])
    monkeypatch.setattr("app.nlp.llm.get_provider", lambda: FakeLLM())
    FakeLLM.calls = 0
    q = {"period": "7d", "brand_id": api.brand_id, "lang": "fr"}
    first = api.get(URL, params=q).json()["items"]
    assert [i["text"] for i in first] == [f"Phrase {n}." for n in range(len(first))]
    assert api.get(URL, params=q).json()["items"] == first
    assert FakeLLM.calls == 1                         # same numbers: no second call
    with owner_engine.begin() as c:
        used = c.execute(text("SELECT coalesce(sum(quantity), 0) FROM usage_events "
                              "WHERE metric = 'ai_calls'")).scalar()
    assert used == 1


def test_rank_keeps_variety():
    def c(kind, group, score):
        return {"kind": kind, "group": group, "score": score, "tone": "risk", "mentions": 1,
                "params": {}, "drill": None, "url": None}
    got = rank(10, [c("topic_negative", "topic:a", 90), c("topic_rising", "topic:a", 80),
                    c("topic_rising", "topic:b", 70), c("topic_positive", "topic:c", 60),
                    c("complaints", "complaints", 50), c("viral", "viral", 40),
                    c("nss_down", "nss_down", 30), c("volume_up", "volume_up", 20)])
    assert [g["group"] for g in got] == ["topic:a", "topic:b", "complaints", "viral", "nss_down"]
    assert got[0]["impact"] == 100 and all(1 <= g["impact"] <= 100 for g in got)
