"""Sectors of a brand and the catalog limits (migration 0031, docs/catalog.md)."""


def _brand(api, name="Cevital"):
    r = api.post("/api/v1/brands", json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _ref(api, key):
    """Id of a reference-list sector by key (migrations/sector_taxonomy.py)."""
    for g in api.get("/api/v1/sector-catalog").json():
        for s in g["sectors"]:
            if s["key"] == key:
                return s["id"]
    raise AssertionError(key)


def _add_sector(api, b, key):
    r = api.post(f"/api/v1/brands/{b}/sectors", json={"catalog_id": _ref(api, key)})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_sectors_organise_products_and_competitors(make_user):
    api = make_user()
    groups = api.get("/api/v1/sector-catalog").json()
    assert groups[0]["key"] == "fmcg_food" and len(groups) >= 20
    assert any(s["key"] == "heavy_trucks" and s["name_ar"] for g in groups for s in g["sectors"])
    b = _brand(api)
    huile = _add_sector(api, b, "oils")
    sucre = _add_sector(api, b, "sugar")
    r = api.post(f"/api/v1/brands/{b}/sectors", json={"catalog_id": _ref(api, "oils")})
    assert r.status_code == 409                                     # already there
    # Free text is no longer accepted: names come from the reference list.
    assert api.post(f"/api/v1/brands/{b}/sectors", json={"name": "huile"}).status_code == 422
    elio = api.post(f"/api/v1/brands/{b}/products", json={"name": "Elio", "sector_id": huile})
    assert elio.status_code == 201 and elio.json()["sector_id"] == huile
    afia = api.post(f"/api/v1/brands/{b}/competitors", json={"name": "Afia", "sector_id": huile})
    assert afia.status_code == 201 and afia.json()["sector_id"] == huile
    api.post(f"/api/v1/brands/{b}/competitors", json={"name": "Groupe X"})   # whole brand
    rows = {s["id"]: s for s in api.get(f"/api/v1/brands/{b}/sectors").json()}
    assert rows[huile]["name"] == "Huiles alimentaires" and rows[huile]["name_ar"]
    assert (rows[huile]["products"], rows[huile]["competitors"]) == (1, 1)
    assert (rows[sucre]["products"], rows[sucre]["competitors"]) == (0, 0)

    # Move, rename, delete: products and competitors stay, without a sector.
    pid = elio.json()["id"]
    r = api.patch(f"/api/v1/brands/{b}/products/{pid}", json={"sector_id": sucre})
    assert r.json()["sector_id"] == sucre
    assert api.delete(f"/api/v1/brands/{b}/sectors/{sucre}").status_code == 204
    p = next(x for x in api.get(f"/api/v1/brands/{b}/products").json() if x["id"] == pid)
    assert p["sector_id"] is None

    # A sector of another brand is refused.
    other = _brand(api, "Autre")
    autre = _add_sector(api, other, "water")
    r = api.post(f"/api/v1/brands/{b}/products", json={"name": "Lalla", "sector_id": autre})
    assert r.status_code == 404


def test_sector_filter_in_analytics(make_user):
    api = make_user()
    b = _brand(api)
    huile = _add_sector(api, b, "oils")
    r = api.get("/api/v1/analytics/drilldown",
                params={"period": "7d", "brand_id": b, "sector": huile})
    assert r.status_code == 200 and r.json()["total"] == 0
    r = api.get("/api/v1/analytics/drilldown",
                params={"period": "7d", "sector": "00000000-0000-0000-0000-000000000000"})
    assert r.status_code == 404


def test_tracked_names_and_competitors_per_sector_limits(make_user, custom_plan):
    api = make_user()
    custom_plan(api, max_tracked_names=2, max_competitors_per_sector=1)
    b = _brand(api)                                                         # 1 name
    huile = _add_sector(api, b, "oils")
    assert api.post(f"/api/v1/brands/{b}/products", json={"name": "Elio"}).status_code == 201
    r = api.post(f"/api/v1/brands/{b}/products", json={"name": "Fleurial"})  # 3rd name
    assert r.status_code == 402 and r.json()["error"]["code"] == "plan_limit_reached"
    assert api.post("/api/v1/brands", json={"name": "Autre"}).status_code == 402
    # Sectors themselves are not limited.
    _add_sector(api, b, "sugar")

    ok = api.post(f"/api/v1/brands/{b}/competitors", json={"name": "Afia", "sector_id": huile})
    assert ok.status_code == 201
    r = api.post(f"/api/v1/brands/{b}/competitors", json={"name": "Lesieur", "sector_id": huile})
    assert r.status_code == 402
    # Another group (no sector) still has room.
    assert api.post(f"/api/v1/brands/{b}/competitors", json={"name": "Lesieur"}).status_code == 201
    # The client sees the counter next to the products, and in the brand assistant.
    seen = api.get("/api/v1/billing").json()
    assert seen["usage"]["max_tracked_names"] == 2
    assert seen["plan"]["limits"]["max_tracked_names"] == 2
    assert seen["plan"]["limits"]["max_competitors_per_sector"] == 1


def test_operator_manages_the_reference_list(make_user, platform_admin):
    api = make_user()
    assert api.get("/api/v1/admin/sector-catalog").status_code == 403
    op = platform_admin(make_user())
    gid = api.get("/api/v1/sector-catalog").json()[0]["id"]
    r = op.post("/api/v1/admin/sector-catalog/sectors",
                json={"group_id": gid, "name_fr": "Huile d'olive", "name_ar": "زيت الزيتون"})
    assert r.status_code == 201, r.text
    sid = r.json()["id"]
    assert op.post("/api/v1/admin/sector-catalog/sectors",
                   json={"group_id": gid, "name_fr": "huile  d'olive"}).status_code == 409
    b = _brand(api)
    assert api.post(f"/api/v1/brands/{b}/sectors", json={"catalog_id": sid}).status_code == 201
    # Retired: no longer offered, but the brand keeps it.
    assert op.patch(f"/api/v1/admin/sector-catalog/sectors/{sid}",
                    json={"active": False}).status_code == 200
    offered = [s["id"] for g in api.get("/api/v1/sector-catalog").json() for s in g["sectors"]]
    assert sid not in offered
    assert any(s["catalog_id"] == sid for s in api.get(f"/api/v1/brands/{b}/sectors").json())
    other = _brand(api, "Autre")
    assert api.post(f"/api/v1/brands/{other}/sectors", json={"catalog_id": sid}).status_code == 404


def test_several_sectors_add_up(make_user):
    """Reports tick several sectors: their products and competitors add up."""
    api = make_user()
    b = _brand(api)
    huile = _add_sector(api, b, "oils")
    sucre = _add_sector(api, b, "sugar")
    api.post(f"/api/v1/brands/{b}/products", json={"name": "Elio", "sector_id": huile})
    api.post(f"/api/v1/brands/{b}/products", json={"name": "Skor", "sector_id": sucre})
    q = [("period", "7d"), ("brand_id", b), ("sector", huile), ("sector", sucre)]
    assert api.get("/api/v1/analytics/drilldown", params=q).status_code == 200
    from app.modules.reports.router import clean_query
    assert clean_query(f"brand={b}&sector={huile}&sector={sucre}").count("sector=") == 2
