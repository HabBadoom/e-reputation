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


def _add(api, brand_id, text, *, domain="x.dz", hours=2, duplicate_of=None, parent=None,
         social=False, content="post"):
    tenant = uuid.UUID(api.tenant_id)
    url = f"https://{domain}/{uuid.uuid4().hex[:10]}"
    mid = uuid.uuid4()
    with session_scope() as db:
        set_context(db, tenant_id=tenant, user_id=None)
        db.add(Mention(id=mid, tenant_id=tenant, brand_id=uuid.UUID(brand_id),
                       entity_type="brand", entity_name="Djezzy", url=url, canonical_url=url,
                       domain=domain, title="", original_text=text, snippet="",
                       published_at=NOW - timedelta(hours=hours),
                       published_at_source="page_metadata",
                       collection_method="third_party_provider" if social else "search_api",
                       connector="apify" if social else "serper", connector_version="1",
                       verification_status="provider_record" if social else "feed_item",
                       platform="facebook" if social else None,
                       content_type=content if social else None,
                       author_external_id="page-1" if social else None,
                       publisher="Page Djezzy fans" if social else None,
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
    assert len(x["cascades"]) == 1
    c = x["cascades"][0]
    assert c["origin"]["label"] == "tsa-algerie.com"                     # patient zero
    assert [r["label"] for r in c["reposts"]] == ["algerie360.com", "dzair-daily.dz"]
    assert c["hours_to_last"] == 5.0
    conv = x["conversations"]
    assert len(conv) == 1 and conv[0]["comments"] == 3 and conv[0]["label"] == "Page Djezzy fans"
    other = make_user()
    assert _get(other, "/api/v1/analytics/propagation", period="7d") == {"cascades": [],
                                                                         "conversations": []}
