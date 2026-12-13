"""Sectors of a brand and the catalog limits (migration 0031, docs/catalog.md)."""


def _brand(api, name="Cevital"):
    r = api.post("/api/v1/brands", json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_sectors_organise_products_and_competitors(make_user):
    api = make_user()
    b = _brand(api)
    huile = api.post(f"/api/v1/brands/{b}/sectors", json={"name": "Huile"}).json()["id"]
    sucre = api.post(f"/api/v1/brands/{b}/sectors", json={"name": "Sucre"}).json()["id"]
    assert api.post(f"/api/v1/brands/{b}/sectors", json={"name": "huile"}).status_code == 409
    elio = api.post(f"/api/v1/brands/{b}/products", json={"name": "Elio", "sector_id": huile})
    assert elio.status_code == 201 and elio.json()["sector_id"] == huile
    afia = api.post(f"/api/v1/brands/{b}/competitors", json={"name": "Afia", "sector_id": huile})
    assert afia.status_code == 201 and afia.json()["sector_id"] == huile
    api.post(f"/api/v1/brands/{b}/competitors", json={"name": "Groupe X"})   # whole brand
    rows = {s["name"]: s for s in api.get(f"/api/v1/brands/{b}/sectors").json()}
    assert (rows["Huile"]["products"], rows["Huile"]["competitors"]) == (1, 1)
    assert (rows["Sucre"]["products"], rows["Sucre"]["competitors"]) == (0, 0)

    # Move, rename, delete: products and competitors stay, without a sector.
    pid = elio.json()["id"]
    r = api.patch(f"/api/v1/brands/{b}/products/{pid}", json={"sector_id": sucre})
    assert r.json()["sector_id"] == sucre
    assert api.patch(f"/api/v1/brands/{b}/sectors/{sucre}", json={"name": "Sucre blanc"}).json()[
        "products"] == 1
    assert api.delete(f"/api/v1/brands/{b}/sectors/{sucre}").status_code == 204
    p = next(x for x in api.get(f"/api/v1/brands/{b}/products").json() if x["id"] == pid)
    assert p["sector_id"] is None

    # A sector of another brand is refused.
    other = _brand(api, "Autre")
    autre = api.post(f"/api/v1/brands/{other}/sectors", json={"name": "Eau"}).json()["id"]
    r = api.post(f"/api/v1/brands/{b}/products", json={"name": "Lalla", "sector_id": autre})
    assert r.status_code == 404


def test_sector_filter_in_analytics(make_user):
    api = make_user()
    b = _brand(api)
    huile = api.post(f"/api/v1/brands/{b}/sectors", json={"name": "Huile"}).json()["id"]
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
    huile = api.post(f"/api/v1/brands/{b}/sectors", json={"name": "Huile"}).json()["id"]
    assert api.post(f"/api/v1/brands/{b}/products", json={"name": "Elio"}).status_code == 201
    r = api.post(f"/api/v1/brands/{b}/products", json={"name": "Fleurial"})  # 3rd name
    assert r.status_code == 402 and r.json()["error"]["code"] == "plan_limit_reached"
    assert api.post("/api/v1/brands", json={"name": "Autre"}).status_code == 402
    # Sectors themselves are not limited.
    assert api.post(f"/api/v1/brands/{b}/sectors", json={"name": "Sucre"}).status_code == 201

    ok = api.post(f"/api/v1/brands/{b}/competitors", json={"name": "Afia", "sector_id": huile})
    assert ok.status_code == 201
    r = api.post(f"/api/v1/brands/{b}/competitors", json={"name": "Lesieur", "sector_id": huile})
    assert r.status_code == 402
    # Another group (no sector) still has room.
    assert api.post(f"/api/v1/brands/{b}/competitors", json={"name": "Lesieur"}).status_code == 201
    usage = api.get("/api/v1/billing").json()
    assert usage["usage"]["max_tracked_names"] == 2
