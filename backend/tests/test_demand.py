"""Dimension `demand` (app/analytics/demand.py): the SQL finds what `keys()` finds."""

import hashlib
import uuid
from datetime import UTC, datetime, timedelta

from app.analytics import demand
from app.analytics import filters as af
from app.db.models import Mention, MentionAnalysis
from app.db.session import session_scope, set_context

NOW = datetime.now(UTC).replace(microsecond=0)
CASES = {
    "C'est combien svp ?": ["price"], "ch7al had l'huile": ["price"],
    "شحال السعر هنا": ["price"], "Elio à 650 DA chez nous": ["price"],
    "350dzd c'est trop": ["price"], "Makanch l'huile f Bouira": ["availability"],
    "ماكانش الزيت في الحانوت": ["availability", "point_of_sale"],
    "Pénurie totale": ["availability"], "مُتوفرة؟": ["availability"],
    "Win nel9aha svp": ["point_of_sale"], "وين نلقاها في وهران": ["point_of_sale"],
    "Où   acheter ?": ["point_of_sale"], "Vous faites la livraison à Sétif ?": ["delivery"],
    "كاين توصيل؟": ["delivery"], "Il y a une promo ?": ["promotion"],
    "عروض رمضان": ["promotion"], "Bravo pour la vidéo": [], "Combien de temps ça dure": [],
    "kayen wela la?": [], "promotionnel": [],
    "نادرا متلقاها": ["availability"], "ما تلقاهاش هنا": ["availability"],
    "Nadra matel9ahach": ["availability"], "وين راه الزيت قولو الصح": ["availability"],
    "win rahi l'huile": ["availability"], "On ne trouve plus Elio": ["availability"],
}


def test_lexicon_keys():
    for text, expected in CASES.items():
        assert sorted(demand.keys(text)) == sorted(expected), text
    assert demand.keys("Prix ?", ["purchase_intent"], comment=False) == ["purchase"]
    assert demand.keys("C'est combien ?", comment=False) == []      # posts: intents only


def test_sql_matches_python_and_drills(make_user):
    api = make_user()
    b = api.post("/api/v1/brands", json={"name": "Elio"}).json()["id"]
    tenant, brand = uuid.UUID(api.tenant_id), uuid.UUID(b)
    with session_scope() as db:
        set_context(db, tenant_id=tenant, user_id=None)
        rows = [(t, "comment", []) for t in CASES] + [
            ("C'est combien ?", "post", []),                  # a post: the lexicon is ignored
            ("Je vais l'acheter", "post", ["purchase_intent"]),
            ("Mieux que Afia", "comment", ["comparison"])]
        for text, content, intents in rows:
            url = f"https://x.dz/{uuid.uuid4().hex[:12]}"
            m = Mention(id=uuid.uuid4(), tenant_id=tenant, brand_id=brand, entity_type="brand",
                        entity_name="Elio", url=url, canonical_url=url, domain="facebook.com",
                        title=None, original_text=text, snippet="",
                        published_at=NOW - timedelta(days=1),
                        published_at_source="page_metadata",
                        collection_method="third_party_provider", connector="apify",
                        connector_version="1", verification_status="feed_item",
                        platform="facebook", content_type=content, raw={}, geo="dz",
                        content_hash=hashlib.sha256(url.encode()).hexdigest())
            db.add(m)
            db.flush()
            db.add(MentionAnalysis(mention_id=m.id, tenant_id=tenant, status="done",
                                   sentiment="neutral", language="fr", about_target="yes",
                                   emotions=[], topics=[], intents=intents, sarcasm="no",
                                   agreement=1.0, analysed_at=NOW))
        db.flush()                                    # the last analysis too
        f = af.AnalyticsFilters(tenant_id=tenant, start=NOW - timedelta(days=3), end=NOW,
                                brand_id=brand)
        got = af.breakdown(db, f, "demand")
    expected: dict[str, int] = {}
    for text, content, intents in rows:
        for k in demand.keys(text, intents, comment=content == "comment"):
            expected[k] = expected.get(k, 0) + 1
    assert got == expected
    assert expected["purchase"] == 1 and expected["comparison"] == 1
    q = {"period": "7d", "brand_id": b, "d_demand": "point_of_sale"}
    r = api.get("/api/v1/analytics/drilldown", params=q).json()
    assert r["total"] == expected["point_of_sale"]
