"""Sharing the analytics (P8): CSV export of each tab, findings linked to their mentions,
saved views and their scheduled e-mail."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.db.models import AnalyticsView
from app.db.session import session_scope, set_context
from app.modules.analytics import share
from tests.conftest import drain, outbox
from tests.test_analytics_filters import _seed

D = "/api/v1/analytics/drilldown"


@pytest.fixture
def api(make_user):
    api = make_user()
    r = api.post("/api/v1/brands", json={"name": "Djezzy"})
    assert r.status_code == 201, r.text
    _seed(api, r.json()["id"])
    api.brand_id = r.json()["id"]
    return api


@pytest.mark.parametrize("tab", ["executive", "insights", "sentiment", "competition", "crisis",
                                 "audience"])
def test_csv_export_of_every_tab(api, tab):
    r = api.get("/api/v1/analytics/export.csv", params={"tab": tab, "period": "7d"})
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/csv")
    assert f"analytics-{tab}-" in r.headers["content-disposition"]
    body = r.content.decode("utf-8")
    assert body.startswith("﻿") and "AynPulse analytics" in body


def test_csv_separator_and_formula_guard(api):
    r = api.get("/api/v1/analytics/export.csv", params={"tab": "executive", "period": "7d",
                                                         "sep": "tab"})
    assert "kpi\tvalue\tprevious" in r.text
    assert share._cell("=HYPERLINK(1)") == "'=HYPERLINK(1)" and share._cell(-5) == -5
    assert share._cell(None) == ""


def test_findings_point_at_their_mentions(api):
    r = api.get("/api/v1/analytics/insights", params={"period": "7d"})
    assert r.status_code == 200, r.text
    items = r.json()
    assert items, "a period with mentions always says something"
    for f in items:
        assert f["tone"] in ("good", "bad", "info") and f["key"]
        if f["drill"]:
            q = {"period": "7d", **{f"d_{k}": v for k, v in f["drill"].items()}}
            assert api.get(D, params=q).json()["total"] > 0, f


def test_saved_views_and_their_e_mail(api, make_user):
    me = api.get("/api/v1/auth/me").json()["user_id"]
    body = {"name": "Facebook négatif", "query": "?period=7d&channel=facebook&sentiment=negative"}
    r = api.post("/api/v1/analytics/views", json=body)
    assert r.status_code == 201, r.text
    v = r.json()
    assert v["query"] == "period=7d&channel=facebook&sentiment=negative"
    assert api.post("/api/v1/analytics/views", json={**body, "name": "facebook NÉGATIF"}) \
        .status_code == 409
    stranger = make_user().get("/api/v1/auth/me").json()["user_id"]
    bad = {**body, "schedule": "weekly", "recipients": [stranger]}
    assert api.put(f"/api/v1/analytics/views/{v['id']}", json=bad).status_code == 404
    ok = {**body, "schedule": "weekly", "recipients": [me]}
    assert api.put(f"/api/v1/analytics/views/{v['id']}", json=ok).json()["schedule"] == "weekly"
    assert [x["name"] for x in api.get("/api/v1/analytics/views").json()] == ["Facebook négatif"]
    assert make_user().get("/api/v1/analytics/views").json() == []

    now = datetime.now(UTC)
    tenant = uuid.UUID(api.tenant_id)
    before = len(outbox().outbox)
    with session_scope() as db:
        set_context(db, tenant_id=tenant, user_id=None)
        assert share.send_due_views(db, tenant, now) == 1
        assert share.send_due_views(db, tenant, now + timedelta(days=1)) == 0     # not due yet
        view = db.get(AnalyticsView, uuid.UUID(v["id"]))
        assert view is not None and view.last_sent_at == now
        assert share.due(view, now + timedelta(days=7))
    drain()
    mails = outbox().outbox[before:]
    assert len(mails) == 1 and mails[0].subject.startswith("Facebook négatif")
    assert "/analytics?period=7d&channel=facebook&sentiment=negative" in mails[0].text
    assert api.delete(f"/api/v1/analytics/views/{v['id']}").status_code == 204


def test_saved_query_parsing():
    tag = str(uuid.uuid4())
    p = share.params_from_query(f"period=custom&brand=nope&channel=web&tag={tag}&tag=x"
                                "&content=comment&content=bad", "30d")
    assert p.period == "30d" and p.brand_id is None
    assert p.lists["channels"] == ["web"] and p.lists["tags"] == [tag]
    assert p.lists["contents"] == ["comment"]
