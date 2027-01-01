"""Relevance and country of mentions (app/collection/relevance.py, migration 0028)."""

import hashlib
import uuid
from datetime import UTC, datetime, timedelta

from app.collection.relevance import assess, geo_of, relevance_of
from app.db.models import Mention
from app.db.session import session_scope, set_context
from app.modules.monitoring.query_plan import QueryGroup

NOW = datetime.now(UTC)


def test_geo_signals():
    assert geo_of(domain="facebook.com", text="Huile LaBelle à 450 DA") == "dz"
    assert geo_of(domain="tsa-algerie.com", text="Cevital annonce") == "dz"
    assert geo_of(domain="facebook.com", text="Afia rani nchri men hna") == "dz"      # Darija
    assert geo_of(domain="facebook.com", text="زيت عافية", wilayas=["31"]) == "dz"
    assert geo_of(domain="people.com", text="Patti LaBelle sings at the gala") == "foreign"
    # A country edition is from that country, even when its menu lists Algeria.
    for site in ("kw.opensooq.com", "jo.opensooq.com", "ps.opensooq.com"):
        assert geo_of(domain=site, text="سيارات فيات للبيع - السوق المفتوح الجزائر") == "foreign"
    assert geo_of(domain="dz.opensooq.com", text="سيارات فيات للبيع") == "dz"
    assert geo_of(domain="facebook.com", text="سيارات فيات للبيع في الأردن") == "foreign"
    assert geo_of(domain="lemonde.fr", text="La Belle au bois dormant") == "foreign"
    assert geo_of(domain="x.com", text="Afia Schwarzenegger à Accra, Ghana") == "foreign"
    assert geo_of(domain="facebook.com", text="Afia est une belle fille") == "unknown"
    # "Algérie" wins over another country named in the same text.
    assert geo_of(domain="x.com", text="Match Algérie - Maroc : Afia sponsor") == "dz"
    # Not Algerian languages: English, Kinyarwanda (numbers like "12PM", "29th" are not Darija).
    assert geo_of(domain="youtube.com", text="LIVE || NEWS FLASH WITH AFIA TWUMWAA KAAKYIRE "
                  "AT 12PM || 09-12-2026") == "foreign"
    assert geo_of(domain="youtube.com", text="GRWM for my 29th Birthday | Vlog Hey guys, you "
                  "already know what type of day it is") == "foreign"
    assert geo_of(domain="youtube.com", text="JACKY, GASHUMBA, LABELLE, JASCA na BANDAGAJE "
                  "BAVUZE KURI BABOU! wa ISIBO TikToker ari Abanyabwenge!") == "foreign"
    assert geo_of(domain="youtube.com", text="Franchement l'huile Afia est devenue trop chère "
                  "ce mois-ci, je ne sais pas pourquoi") == "unknown"
    assert geo_of(domain="youtube.com", text="rak tchouf afia wla elio, 3lach ghalia hakda "
                  "khouya sa7a") == "dz"
    # The evening prayer (المغرب) is not Morocco.
    assert geo_of(domain="facebook.com", text="بعد صلاة المغرب شريت زيت عافية") == "unknown"


def test_relevance_rules():
    afia = QueryGroup("brand", "Afia", ["Afia"], ["Schwarzenegger"], ["huile", "زيت", "oil"])
    labelle = QueryGroup("brand", "LaBelle", ["LaBelle"], [], [])

    def rel(text, group, geo="unknown", **kw):
        return relevance_of(text=text, group=group, geo=geo, country_only=True,
                            checked=kw.pop("checked", True), **kw)

    assert rel("Huile Afia 5L en promo", afia) == "ok"
    assert rel("Afia Schwarzenegger huile", afia) == "excluded_word"
    assert rel("Joyeux anniversaire Afia !", afia) == "no_context"
    # In an Algerian text the name is enough: context words only settle doubtful cases.
    assert rel("Afia recrute à Ghardaïa", afia, geo="dz") == "ok"
    assert rel("Afia ma voisine", afia, context_found=["Huile"]) == "ok"   # seen on the page
    assert rel("La Belle époque", labelle) == "term_not_found"           # near spelling
    assert rel("LaBelle à Paris", labelle, geo="foreign") == "foreign"
    assert relevance_of(text="LaBelle à Paris", group=labelle, geo="foreign",
                        country_only=False, checked=True) == "ok"
    # Scanner deliveries, comments, the brand's own pages: not checked.
    assert rel("La Belle époque", labelle, geo="foreign", checked=False) == "ok"


def _brand(api, name):
    r = api.post("/api/v1/brands", json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _add(api, brand_id, name, text, *, domain="facebook.com", parent=None):
    tenant = uuid.UUID(api.tenant_id)
    url = f"https://{domain}/{uuid.uuid4().hex[:10]}"
    mid = uuid.uuid4()
    with session_scope() as db:
        set_context(db, tenant_id=tenant, user_id=None)
        db.add(Mention(id=mid, tenant_id=tenant, brand_id=uuid.UUID(brand_id),
                       entity_type="brand", entity_name=name, url=url, canonical_url=url,
                       domain=domain, title="", original_text=text, snippet="",
                       published_at=NOW - timedelta(hours=2),
                       published_at_source="page_metadata", collection_method="search_api",
                       connector="serper", connector_version="1",
                       verification_status="snippet_only", parent_mention_id=parent,
                       content_type="comment" if parent else None,
                       content_hash=hashlib.sha256(url.encode()).hexdigest()))
    return mid


def _console(api, mention) -> str:
    """Setting aside and restoring: the AynPulse team, from the console."""
    return f"/api/v1/admin/tenants/{api.tenant_id}/mentions/{mention}/analysis"


def _all(api) -> str:
    """Every mention, set aside or not: the console's list."""
    return f"/api/v1/admin/tenants/{api.tenant_id}/mentions"


def _assess(api, brand_id):
    tenant = uuid.UUID(api.tenant_id)
    with session_scope() as db:
        set_context(db, tenant_id=tenant, user_id=None)
        return assess(db, tenant, uuid.UUID(brand_id))


def test_set_aside_and_restore(make_user, platform_admin):
    api = platform_admin(make_user())
    b = _brand(api, "Afia")
    r = api.post(f"/api/v1/brands/{b}/keywords", json={"expression": "huile", "kind": "context"})
    assert r.status_code == 201, r.text
    good = _add(api, b, "Afia", "Huile Afia à 650 DA à Oran")
    name = _add(api, b, "Afia", "Joyeux anniversaire Afia !")
    abroad = _add(api, b, "Afia", "Huile Afia vendue à Accra, Ghana")
    near = _add(api, b, "Afia", "Huile Afiaa ?")
    counts = _assess(api, b)
    assert counts == {"ok": 1, "no_context": 1, "foreign": 1, "term_not_found": 1}

    kept = api.get("/api/v1/mentions", params={"brand_id": b}).json()
    assert [m["id"] for m in kept["items"]] == [str(good)]
    assert kept["items"][0]["geo"] == "dz" and not kept["items"][0]["set_aside"]
    aside = api.get(_all(api), params={"brand_id": b, "status": "set_aside"}).json()
    reasons = {m["id"]: m["relevance"] for m in aside["items"]}
    assert reasons == {str(name): "no_context", str(abroad): "foreign",
                       str(near): "term_not_found"}
    assert all(m["set_aside"] for m in aside["items"])
    total = api.get("/api/v1/analytics/drilldown", params={"period": "7d", "brand_id": b})
    assert total.json()["total"] == 1

    # The client has no way to see them: not in the list, one by one, or in the export.
    for status in ("set_aside", "all"):
        r = api.get("/api/v1/mentions", params={"brand_id": b, "status": status}).json()
        assert [m["id"] for m in r["items"]] == [str(good)]
    assert api.get("/api/v1/mentions", params={"about_target": "no"}).json()["total"] == 1
    assert api.get(f"/api/v1/mentions/{good}").status_code == 200
    assert api.get(f"/api/v1/mentions/{abroad}").status_code == 404
    export = api.get("/api/v1/mentions/export.csv", params={"status": "all"}).text
    assert "Oran" in export and "Ghana" not in export

    # A human restores one: it counts again, everywhere.
    r = api.patch(_console(api, name), json={"about_target": "yes"})
    assert r.status_code == 200, r.text
    assert r.json()["set_aside"] is False
    kept = api.get("/api/v1/mentions", params={"brand_id": b}).json()
    assert {m["id"] for m in kept["items"]} == {str(good), str(name)}
    total = api.get("/api/v1/analytics/drilldown", params={"period": "7d", "brand_id": b})
    assert total.json()["total"] == 2

    # Zone filter: Algeria confirmed only.
    dz = api.get("/api/v1/analytics/drilldown",
                 params={"period": "7d", "brand_id": b, "zone": "dz"}).json()
    assert dz["total"] == 1


def test_competitors_share_the_brand_context(make_user, platform_admin):
    api = platform_admin(make_user())
    b = _brand(api, "Cevital")
    api.post(f"/api/v1/brands/{b}/keywords", json={"expression": "huile", "kind": "context"})
    assert api.post(f"/api/v1/brands/{b}/competitors", json={"name": "Afia"}).status_code == 201
    tenant = uuid.UUID(api.tenant_id)
    ids = {}
    for key, text in (("oil", "Huile Afia moins chère cette semaine"),
                      ("name", "Joyeux anniversaire Afia, ma belle !")):
        mid = _add(api, b, "Afia", text)
        with session_scope() as db:
            set_context(db, tenant_id=tenant, user_id=None)
            db.get(Mention, mid).entity_type = "competitor"
        ids[key] = str(mid)
    _assess(api, b)
    aside = api.get(_all(api), params={"brand_id": b, "status": "set_aside"}).json()
    assert {m["id"]: m["relevance"] for m in aside["items"]} == {ids["name"]: "no_context"}


def test_country_only_switch(make_user):
    api = make_user()
    b = _brand(api, "LaBelle")
    _add(api, b, "LaBelle", "Patti LaBelle sings tonight in New York", domain="people.com")
    assert _assess(api, b) == {"foreign": 1}
    r = api.patch(f"/api/v1/brands/{b}", json={"country_only": False})
    assert r.status_code == 200 and r.json()["country_only"] is False
    assert _assess(api, b) == {"ok": 1}


def test_noisy_names_are_searched_in_algeria():
    from app.social.auto import auto_terms, desired_sources
    groups = [QueryGroup("brand", "Cevital", ["Cevital"], [], ["huile"]),
              QueryGroup("competitor", "Burn", ["Burn"], [], []),
              QueryGroup("competitor", "Afia", ["Afia"], [], [])]
    terms = auto_terms(groups, include_competitors=True, noisy={"burn"})
    assert "Burn Algérie" in terms and "Cevital" in terms and "Afia" in terms
    kinds = desired_sources(["Burn Algérie"], youtube=True, tiktok=True, instagram=True)
    assert kinds == [("youtube_search", "Burn Algérie"), ("tiktok_search", "Burn Algérie")]


def test_foreign_is_the_reason_shown_first():
    burn = QueryGroup("competitor", "Burn", ["Burn"], [], ["boisson"])
    assert relevance_of(text="Burn 400 calories at home with this workout", group=burn,
                        geo="foreign", country_only=True, checked=True) == "foreign"


def test_comments_follow_their_post(make_user, platform_admin):
    api = platform_admin(make_user())
    b = _brand(api, "Burn")
    post = _add(api, b, "Burn", "Burn 400 calories at home with this workout today",
                domain="youtube.com")
    comment = _add(api, b, "Burn", "Nice", domain="youtube.com", parent=post)
    assert _assess(api, b) == {"foreign": 1, "parent": 1}
    aside = api.get(_all(api), params={"brand_id": b, "status": "set_aside"}).json()
    assert {m["id"]: m["relevance"] for m in aside["items"]} == {str(post): "foreign",
                                                                 str(comment): "parent"}
    # Restoring the post brings its comments back.
    api.patch(_console(api, post), json={"about_target": "yes"})
    kept = api.get("/api/v1/mentions", params={"brand_id": b}).json()
    assert {m["id"] for m in kept["items"]} == {str(post), str(comment)}


def test_foreign_threads_under_a_doubtful_post_are_set_aside(make_user, platform_admin):
    """0.27.2: English replies under a video a common word ("Burn") brought in."""
    api = platform_admin(make_user())
    b = _brand(api, "Burn")
    post_text = "Franchement Burn est devenue trop chère ce mois-ci, je ne sais pas pourquoi"
    english = "it's not the main route. it's a different route called pride if, you understand"
    darija = "rak tchouf burn wla elio, 3lach ghalia hakda khouya sa7a"
    assert geo_of(domain="youtube.com", text=post_text) == "unknown"
    assert geo_of(domain="youtube.com", text=english) == "foreign"
    post = _add(api, b, "Burn", post_text, domain="youtube.com")
    comment = _add(api, b, "Burn", darija, domain="youtube.com", parent=post)
    reply = _add(api, b, "Burn", english, domain="youtube.com", parent=comment)
    algerian = _add(api, b, "Burn", "Burn à 120 DA à Alger, ça vaut le coup", domain="youtube.com")
    # Under an Algerian post: English or a stated other nationality goes, French naming another
    # country or English with the Algerian flag stays.
    under_dz = _add(api, b, "Burn", english, domain="youtube.com", parent=algerian)
    moroccan = _add(api, b, "Burn", "الله ينصر المملكة المغربية ملكا و شعبا", domain="youtube.com",
                    parent=algerian)
    french = _add(api, b, "Burn", "Exactement ! Le rachat d'Evcon en Allemagne est un très bel "
                  "exemple de transfert de technologie.", domain="youtube.com", parent=algerian)
    flag = _add(api, b, "Burn", "Mash'Allah the AWAKEN of this giant country \U0001F1E9\U0001F1FF",
                domain="youtube.com", parent=algerian)
    assert _assess(api, b) == {"ok": 5, "foreign": 3}
    aside = api.get(_all(api), params={"brand_id": b, "status": "set_aside"}).json()
    assert {m["id"] for m in aside["items"]} == {str(reply), str(under_dz), str(moroccan)}
    kept = {m["id"] for m in api.get("/api/v1/mentions", params={"brand_id": b}).json()["items"]}
    assert {str(post), str(comment), str(algerian), str(french), str(flag)} <= kept
    def total(*zones: str) -> int:
        q = [("brand_id", b), ("status", "all")] + [("zone", z) for z in zones]
        return api.get(_all(api), params=q).json()["total"]
    assert total("dz", "foreign") == total("dz") + total("foreign") > total("dz") > 0
    with session_scope() as db:      # under an Algerian post, naming Germany is not foreign
        set_context(db, tenant_id=uuid.UUID(api.tenant_id), user_id=None)
        assert db.get(Mention, french).geo == "dz"
    # A person keeping the reply wins; a person hiding the comment takes its replies along.
    api.patch(_console(api, reply), json={"about_target": "yes"})
    assert _assess(api, b) == {"ok": 6, "foreign": 2}
    api.patch(_console(api, reply), json={"about_target": None})
    api.patch(_console(api, comment), json={"about_target": "no"})
    counts = _assess(api, b)
    assert counts.get("parent") == 1, counts


def test_algerian_signs_in_comments():
    moroccan = ("لابال ديستريبيتور ديال لابال تيعاون ديفونص عاد يماركي راه وحدو فرقة")
    assert geo_of(domain="google.com", text=moroccan) == "foreign"
    assert geo_of(domain="google.com", text="واش راك خويا ديال الحومة") == "dz"
    assert geo_of(domain="youtube.com", text="shame french dd's are just meh. like if you had "
                  "to choose a cl line today its just usa wooster or des moin.") == "foreign"
    assert geo_of(domain="youtube.com", text="Foumek rabi . Amine y'a rabi Tahia El Djazaïr "
                  "inchallah y'a rab \U0001F1E9\U0001F1FF") == "dz"
    assert geo_of(domain="youtube.com", text="Mash'Allah the AWAKEN of this giant country "
                  "\U0001F1E9\U0001F1FF") == "dz"


def test_place_names_and_competitor_words_on_web_pages():
    """0.27.5: "Météo Ifri", "Tizi N'Berber", "Auberge de jeunes N'Gaous", "Amazigh (Berber)"."""
    def rel(name: str, text: str, *, strict: bool = True, entity: str = "competitor") -> str:
        g = QueryGroup(entity, name, [name], [], ["jus", "eau", "boisson"])
        return relevance_of(text=text, group=g, geo=geo_of(domain="example.com", text=text),
                            country_only=True, checked=True, unconfirmed=False, strict=strict)
    assert rel("Ifri", "Meteo Ifri - Algérie (Béjaïa) : Aujourd'hui à Ifri, le ciel restera "
               "très chargé.", entity="brand", strict=False) == "no_context"
    assert rel("BERBER", "Cette nuit à Tizi N'Berber, ciel peu nuageux.") == "no_context"
    assert rel("N'gaous", "Auberge de jeunes N'Gaous") == "no_context"
    assert rel("N'gaous", "Gâteaux Sola, Dessert Shop. Batna , N'Gaous, Algeria.") == "no_context"
    assert rel("BERBER", "Amazigh (Berber) women are indigenous to North Africa, including "
               "Algeria") == "foreign"
    assert rel("BERBER", "Les femmes amazighes (Berber) d'Afrique du Nord, dont l'Algérie"
               ) == "no_context"
    # The brand at work, a product with a price, or a context word: kept.
    assert rel("Ifri", "L'usine Ifri d'Ifri Ouzellaguen recrute en Algérie", entity="brand",
               strict=False) == "ok"
    assert rel("N'gaous", "Le jus N'gaous à Alger, c'est le meilleur") == "ok"
    assert rel("N'gaous", "N'gaous 1 litre à 120 DA chez tous les commerçants d'Alger") == "ok"
    assert rel("Ifri", "Météo : il pleut, l'eau Ifri se vend bien à Béjaïa", entity="brand",
               strict=False) == "ok"
    # On social networks (not strict), an Algerian post naming a competitor stays.
    assert rel("N'gaous", "N'gaous ghalia bezaf had les jours fi Dzayer", strict=False) == "ok"


def test_foreign_press_about_the_brand_is_kept_with_zone_foreign():
    text = ("The nominees for North African of the Year: Hassan Allam – CEO, Hassan Allam Holding "
            "(Egypt) • Malik Rebrab – CEO, Cevital Group (Algeria) • Tarak Belghith")
    assert geo_of(domain="google.com", text=text) == "foreign"
    brand = QueryGroup("brand", "Cevital", ["Cevital"], [], ["huile", "sucre"])
    assert relevance_of(text=text, group=brand, geo="foreign", country_only=True, checked=True,
                        unconfirmed=False) == "ok"
    competitor = QueryGroup("competitor", "Cevital", ["Cevital"], [], ["huile"])
    assert relevance_of(text=text, group=competitor, geo="foreign", country_only=True,
                        checked=True, unconfirmed=False) == "foreign"
    # In French, naming Algeria still makes it Algerian.
    assert geo_of(domain="google.com", text="Malik Rebrab, PDG de Cevital (Algérie)") == "dz"
