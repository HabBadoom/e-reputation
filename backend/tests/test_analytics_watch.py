"""Crisis & real time: emerging themes and crises found on the period itself
(app/modules/analytics/watch.py)."""

import hashlib
import uuid
from datetime import UTC, datetime, timedelta

from app.db.models import Mention, MentionAnalysis
from app.db.session import session_scope, set_context

URL = "/api/v1/analytics/crisis"
NOW = datetime.now(UTC).replace(microsecond=0)


def _add(db, tenant, brand, text, *, days, sentiment, topics=(), intents=(), source=None):
    url = f"https://x.dz/{uuid.uuid4().hex[:12]}"
    m = Mention(id=uuid.uuid4(), tenant_id=tenant, brand_id=brand, entity_type="brand",
                entity_name="Cevital", url=url, canonical_url=url, domain="facebook.com",
                title=None, original_text=text, snippet="",
                published_at=NOW - timedelta(days=days), published_at_source="page_metadata",
                collection_method="third_party_provider", connector="apify",
                connector_version="1", verification_status="feed_item", platform="facebook",
                content_type="post", raw={},
                author_external_id=source or f"acc-{uuid.uuid4().hex[:6]}",
                engagement={"likes": 2}, geo="dz",
                content_hash=hashlib.sha256(url.encode()).hexdigest())
    db.add(m)
    db.flush()
    db.add(MentionAnalysis(mention_id=m.id, tenant_id=tenant, status="done", sentiment=sentiment,
                           language="fr", about_target="yes", emotions=[], topics=list(topics),
                           intents=list(intents), sarcasm="no", agreement=1.0, analysed_at=NOW))


def test_sustained_crisis_spike_and_themes(make_user):
    api = make_user()
    b = api.post("/api/v1/brands", json={"name": "Cevital"}).json()["id"]
    tenant, brand = uuid.UUID(api.tenant_id), uuid.UUID(b)
    with session_scope() as db:
        set_context(db, tenant_id=tenant, user_id=None)
        # Criticism of the oil all along the month (a high "usual" level: no daily spike).
        for i in range(24):
            _add(db, tenant, brand, "L'huile Elio est introuvable et trop chère, honte",
                 days=1 + i, sentiment="negative", topics=["pénurie"],
                 intents=["boycott_intent"] if i < 2 else [])
        for i in range(6):
            _add(db, tenant, brand, "Le sucre Cevital est de bonne qualité", days=2 + i * 3,
                 sentiment="positive", topics=["qualité"])
        # A surge on one day, after a quiet history.
        for _ in range(12):
            _add(db, tenant, brand, "Rappel de produit, le lait est avarié", days=3.2,
                 sentiment="negative", topics=["sécurité alimentaire"])
    r = api.get(URL, params={"period": "30d", "brand_id": b})
    assert r.status_code == 200, r.text
    x = r.json()
    themes = {t["label"]: t for t in x["themes"]}
    assert "pénurie" in themes and "huile" not in themes, list(themes)    # one subject
    critical = [t for t in x["themes"] if t["status"] == "critical"]
    assert critical and all(t["negative_share"] >= 50 for t in critical)
    assert "cevital" not in themes                          # the brand's own name is no theme
    sustained = [c for c in x["detected"] if c["kind"] == "sustained"]
    assert sustained, x["detected"]
    top = sustained[0]
    assert top["subject"] == "pénurie"            # the topic names it best; its words are merged
    assert not any(c["subject"] in ("huile", "elio", "introuvable") for c in sustained)
    assert top["negative"] >= 24 and top["threats"] >= 2 and top["severity"] in ("HIGH",
                                                                                 "CRITICAL")
    spike = [c for c in x["detected"] if c["kind"] == "spike"]
    assert spike and spike[0]["negative"] >= 12, x["detected"]
    # Every item opens its mentions.
    for item in [*x["themes"], *x["detected"]]:
        q = [("period", "30d"), ("brand_id", b)]
        for k, v in item["drill"].items():
            q.append((f"d_{k}", v))
        assert api.get("/api/v1/analytics/drilldown", params=q).json()["total"] > 0, item


def test_quiet_period(make_user):
    api = make_user()
    x = api.get(URL, params={"period": "7d"}).json()
    assert x["themes"] == [] and x["detected"] == []
