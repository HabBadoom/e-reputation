"""Analytics tab "Revue de presse": web articles and social posts, never comments."""

import hashlib
import uuid
from datetime import UTC, datetime, timedelta

from app.db.models import Mention
from app.db.session import session_scope, set_context

NOW = datetime.now(UTC)


def _add(api, brand_id, text, *, social=False, comment=False, hours=2, domain="tsa-algerie.com",
         engagement=None, content_type=None, method=None, raw=None):
    tenant = uuid.UUID(api.tenant_id)
    url = f"https://{domain}/{uuid.uuid4().hex[:10]}"
    with session_scope() as db:
        set_context(db, tenant_id=tenant, user_id=None)
        db.add(Mention(
            id=uuid.uuid4(), tenant_id=tenant, brand_id=uuid.UUID(brand_id), entity_type="brand",
            entity_name="Djezzy", url=url, canonical_url=url, domain=domain, title=text[:40],
            original_text=text, snippet="", published_at=NOW - timedelta(hours=hours),
            published_at_source="page_metadata",
            collection_method=method or ("third_party_provider" if social else "search_api"),
            connector="social" if social else "serper", connector_version="1",
            platform="facebook" if social else None,
            content_type=(None if content_type == "none" else content_type
                          or ("comment" if comment else ("post" if social else None))),
            raw=raw or {},
            verification_status="verified_on_page", engagement=engagement,
            content_hash=hashlib.sha256(url.encode()).hexdigest()))


def test_press_review(make_user):
    api = make_user()
    b = api.post("/api/v1/brands", json={"name": "Djezzy"}).json()["id"]
    _add(api, b, "Djezzy lance la 5G à Oran", hours=1)
    _add(api, b, "Djezzy : nouvelle offre", social=True, hours=3, domain="facebook.com",
         engagement={"reactions": 500, "comments": 20})
    _add(api, b, "Djezzy ma3andhach réseau", social=True, comment=True, domain="facebook.com")
    # A YouTube reply, and a Scanner comment delivered before content types: still comments.
    _add(api, b, "Djezzy rak 3ayi", social=True, content_type="reply", domain="youtube.com")
    _add(api, b, "Djezzy khayeb", social=True, content_type="none", method="scanner",
         raw={"scanner": {"kind": "comment"}}, domain="facebook.com")
    r = api.get("/api/v1/analytics/press", params={"period": "7d", "brand_id": b})
    assert r.status_code == 200, r.text
    x = r.json()
    assert (x["articles"], x["posts"], x["page"]["total"]) == (1, 1, 2)
    assert [m["title"] for m in x["page"]["items"]] == ["Djezzy lance la 5G à Oran",
                                                        "Djezzy : nouvelle offre"]
    assert {s["count"] for s in x["sources"]} == {1}
    # By impact, the engaging post first.
    top = api.get("/api/v1/analytics/press",
                  params={"period": "7d", "brand_id": b, "sort": "engagement"}).json()
    assert top["page"]["items"][0]["title"] == "Djezzy : nouvelle offre"
    # A content filter narrows it; asking for comments gives nothing here.
    only = api.get("/api/v1/analytics/press",
                   params={"period": "7d", "brand_id": b, "content": "article"}).json()
    assert (only["articles"], only["posts"], only["page"]["total"]) == (1, 0, 1)
    none = api.get("/api/v1/analytics/press",
                   params={"period": "7d", "brand_id": b, "content": "comment"}).json()
    assert none["page"]["total"] == 0
    csv = api.get("/api/v1/analytics/export.csv",
                  params={"tab": "press", "period": "7d", "brand_id": b})
    assert csv.status_code == 200 and "Articles and posts" in csv.text
    assert "Djezzy lance la 5G à Oran" in csv.text and "ma3andhach" not in csv.text
