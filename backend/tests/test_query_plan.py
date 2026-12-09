from app.modules.monitoring.query_plan import build_query_plan


def test_query_plan_groups_dedupes_and_excludes():
    plan = build_query_plan(
        brand_name="Djezzy", brand_aliases=["جازي", "djezy", "DJEZZY", "  djezy "],
        products=[("Hayla", ["هايلة", "hayla"])],
        competitors=[("Ooredoo", ["اوريدو"])],
        include_keywords=["djezzy 4g"], exclude_keywords=["djezzy fc", "Djezzy FC"],
    )
    assert [(g.entity_type, g.entity_name) for g in plan] == [
        ("brand", "Djezzy"), ("product", "Hayla"), ("competitor", "Ooredoo")]
    brand = plan[0]
    assert brand.terms == ["Djezzy", "جازي", "djezy", "djezzy 4g"]
    assert brand.exclude == ["djezzy fc"]
    assert plan[1].terms == ["Hayla", "هايلة"]
    expected = '("Djezzy" OR "جازي" OR "djezy" OR "djezzy 4g") -"djezzy fc"'
    assert brand.as_search_string() == expected
    assert plan[2].to_dict()["search_string"].startswith('("Ooredoo" OR "اوريدو")')


def test_query_plan_without_catalog():
    plan = build_query_plan(brand_name="Cevital", brand_aliases=[], products=[],
                            competitors=[], include_keywords=[], exclude_keywords=[])
    assert len(plan) == 1 and plan[0].as_search_string() == '("Cevital")'


def test_context_words_narrow_the_brand_only():
    """0023: "Cevital AND (huile OR sucre)" — products and competitors are not narrowed."""
    from app.social.ingest import attribute

    plan = build_query_plan(brand_name="Cevital", brand_aliases=["سيفيتال"],
                            products=[("Elio", ["ايليو"])], competitors=[("Labelle", [])],
                            include_keywords=[], exclude_keywords=["foot"],
                            context_keywords=["huile", "Sucre", "sucre", "زيت"])
    brand, product, competitor = plan
    assert brand.context == ["huile", "Sucre", "زيت"]
    assert product.context == [] and competitor.context == []
    assert brand.as_search_string() == \
        '("Cevital" OR "سيفيتال") ("huile" OR "Sucre" OR "زيت") -"foot"'
    assert product.as_search_string() == '("Elio" OR "ايليو") -"foot"'

    assert brand.context_ok("Cevital baisse le prix de l'huile")
    assert brand.context_ok("", "سيفيتال: زيت جديد")
    assert not brand.context_ok("Cevital recrute des ingénieurs")
    assert product.context_ok("anything")

    g, hit, excluded = attribute("Cevital augmente le prix du sucre", plan, "terms")
    assert g is brand and hit == ["Cevital"] and not excluded
    g, _, excluded = attribute("Cevital recrute des ingénieurs", plan, "terms")
    assert g is None and excluded                       # brand named without context
    g, _, _ = attribute("Cevital recrute, l'huile Elio en promo", plan, "terms")
    assert g is brand
    g, _, _ = attribute("Elio en promo chez Cevital Market", plan, "terms")
    assert g is product                                 # falls through to the product
    g, _, excluded = attribute("Nouvelle publication de la page", plan, "brand")
    assert g is brand and not excluded                  # the brand's own page: no context
