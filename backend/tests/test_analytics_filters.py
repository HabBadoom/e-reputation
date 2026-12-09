"""The shared filter layer (app/analytics/filters.py): every breakdown key, opened as a
drill-down, counts exactly the mentions of that key; global filters always apply."""

import hashlib
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.analytics import filters as af
from app.db.models import Mention, MentionAnalysis
from app.db.session import session_scope, set_context

NOW = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)

# (channel kind, platform, content, sentiment, corrected, language, emotions, topics,
#  intents, entity, entity_type, hours ago, about, repost)
ROWS = [
    ("social", "facebook", "post", "negative", None, "ar-DZ", ["anger"], ["prix"],
     ["complaint"], "Djezzy", "brand", 1, "yes", False),
    ("social", "facebook", "comment", "negative", "positive", "ar-DZ", ["joy"], ["prix"],
     [], "Djezzy", "brand", 3, "yes", False),
    ("social", "tiktok", "post", "positive", None, "fr", ["joy", "surprise"], ["réseau"],
     ["praise"], "Djezzy", "brand", 26, "yes", False),
    ("scanner", "instagram", "post", "neutral", None, "ar", [], ["réseau"], [],
     "Djezzy", "brand", 30, "yes", False),
    ("web", None, None, "mixed", None, "fr", ["frustration"], ["service client"],
     ["complaint"], "Djezzy", "brand", 50, "yes", False),
    ("rss", None, None, "UNCERTAIN", None, "en", [], [], [], "Djezzy", "brand", 5, "yes",
     False),
    ("web", None, None, None, None, None, [], [], [], "Djezzy Max", "product", 7, "yes",
     False),
    ("web", None, None, "positive", None, "fr", [], ["prix"], [], "Ooredoo", "competitor", 2,
     "yes", False),
    # never counted: not about the brand, a repost, out of the period
    ("web", None, None, "negative", None, "fr", [], [], [], "Djezzy", "brand", 4, "no", False),
    ("web", None, None, "negative", None, "fr", [], [], [], "Djezzy", "brand", 4, "yes", True),
    ("web", None, None, "negative", None, "fr", [], [], [], "Djezzy", "brand", 24 * 10, "yes",
     False),
]


def _seed(api, brand_id):
    tenant = uuid.UUID(api.tenant_id)
    with session_scope() as db:
        set_context(db, tenant_id=tenant, user_id=None)
        first = None
        for (kind, platform, content, sent, corrected, lang, emo, topics, intents, entity,
             etype, hours, about, repost) in ROWS:
            url = f"https://x.dz/{uuid.uuid4().hex[:10]}"
            method, connector, raw = {
                "social": ("third_party_provider", "apify", {}),
                "scanner": ("scanner", "scanner", {"scanner": {"platform": platform}}),
                "web": ("search_api", "serper", {}),
                "rss": ("rss", "rss", {}),
            }[kind]
            m = Mention(id=uuid.uuid4(), tenant_id=tenant, brand_id=uuid.UUID(brand_id),
                        entity_type=etype, entity_name=entity, url=url, canonical_url=url,
                        domain="x.dz", title="t", original_text="texte", snippet="",
                        published_at=NOW - timedelta(hours=hours, minutes=-30),
                        published_at_source="page_metadata", collection_method=method,
                        connector=connector, connector_version="1",
                        verification_status="feed_item",
                        platform=platform if kind == "social" else None,
                        content_type=content, raw=raw,
                        author_external_id="acc-1" if kind == "social" else None,
                        engagement={"likes": 10, "comments": 2} if kind == "social" else None,
                        content_hash=hashlib.sha256(url.encode()).hexdigest(),
                        duplicate_of=first if repost else None)
            db.add(m)
            db.flush()
            first = first or m.id
            if sent is not None:
                db.add(MentionAnalysis(mention_id=m.id, tenant_id=tenant, status="done",
                                       sentiment=sent, corrected_sentiment=corrected,
                                       language=lang, about_target=about, emotions=emo,
                                       topics=topics, intents=intents, sarcasm="no",
                                       agreement=1.0, analysed_at=NOW))


@pytest.fixture
def seeded(make_user):
    api = make_user()
    r = api.post("/api/v1/brands", json={"name": "Djezzy"})
    assert r.status_code == 201, r.text
    _seed(api, r.json()["id"])
    period = af.AnalyticsFilters(tenant_id=uuid.UUID(api.tenant_id),
                                 start=NOW - timedelta(days=7), end=NOW + timedelta(hours=1))
    return api, uuid.UUID(r.json()["id"]), period


def test_counting_rules_and_dimensions(seeded):
    _, _, f = seeded
    with session_scope() as db:
        set_context(db, tenant_id=f.tenant_id, user_id=None)
        assert af.count(db, f) == 7                      # brand + product; competitor apart
        assert af.breakdown(db, f, "channel") == {"facebook": 2, "tiktok": 1, "instagram": 1,
                                                  "web": 2, "rss": 1}
        # the human correction wins; uncertain and unanalysed are kept apart
        assert af.breakdown(db, f, "sentiment") == {"negative": 1, "positive": 2,
                                                    "neutral": 1, "mixed": 1,
                                                    "uncertain": 1, "unanalysed": 1}
        assert af.breakdown(db, f, "content") == {"post": 3, "comment": 1, "article": 3}
        assert af.breakdown(db, f, "emotion") == {"anger": 1, "joy": 2, "surprise": 1,
                                                  "frustration": 1}
        assert af.breakdown(db, f, "language")["ar-DZ"] == 2
        own_and_rivals = af.AnalyticsFilters(**{**f.__dict__,
                                                "entity_types": ("brand", "competitor")})
        assert af.breakdown(db, own_and_rivals, "entity") == {"Djezzy": 6, "Ooredoo": 1}


@pytest.mark.parametrize("dimension", ["channel", "sentiment", "language", "content",
                                       "entity", "entity_type", "source", "day", "hour",
                                       "weekday", "emotion", "topic", "intent"])
def test_every_point_drills_down_to_the_same_count(seeded, dimension):
    _, _, f = seeded
    narrowed = af.AnalyticsFilters(**{**f.__dict__, "channels": ("facebook", "web", "rss")})
    with session_scope() as db:
        set_context(db, tenant_id=f.tenant_id, user_id=None)
        for flt in (f, narrowed):
            points = af.breakdown(db, flt, dimension)
            assert points, dimension
            for key, n in points.items():
                d = af.Drilldown.of(dimension, key)
                assert af.count(db, flt, d) == n, (dimension, key)
                assert len(af.mention_ids(db, flt, d, limit=100)) == n


def test_global_and_point_filters_combine(seeded):
    _, brand_id, f = seeded
    with session_scope() as db:
        set_context(db, tenant_id=f.tenant_id, user_id=None)
        fb = af.AnalyticsFilters(**{**f.__dict__, "channels": ("facebook",),
                                    "brand_id": brand_id})
        assert af.count(db, fb) == 2
        assert af.count(db, fb, af.Drilldown(sentiments=("positive",))) == 1
        assert af.count(db, fb, af.Drilldown(channels=("tiktok",))) == 0
        assert af.count(db, f, af.Drilldown(emotions=("joy",), contents=("comment",))) == 1
        prev = f.shifted(f.start - (f.end - f.start), f.start)
        assert af.count(db, prev) == 1                   # the 10-day-old article
        top = af.mention_ids(db, f, af.Drilldown(channels=("facebook", "tiktok")),
                             sort="engagement", limit=2)
        assert len(top) == 2


def test_other_organisations_see_nothing(seeded, make_user):
    _, _, f = seeded
    other = make_user()
    with session_scope() as db:
        set_context(db, tenant_id=uuid.UUID(other.tenant_id), user_id=None)
        assert af.count(db, f) == 0                      # RLS on top of the tenant filter
        mine = af.AnalyticsFilters(**{**f.__dict__, "tenant_id": uuid.UUID(other.tenant_id)})
        assert af.count(db, mine) == 0


def test_filters_reject_naive_or_empty_periods():
    t = uuid.uuid4()
    with pytest.raises(ValueError):
        af.AnalyticsFilters(tenant_id=t, start=datetime(2026, 1, 1), end=datetime(2026, 1, 2))
    with pytest.raises(ValueError):
        af.AnalyticsFilters(tenant_id=t, start=NOW, end=NOW)
    with pytest.raises(ValueError):
        af.Drilldown.of("colour", "red")
