"""Analytics PDF reports (kind "analytics"): every tab or the chosen ones, rendered by the
worker's Chromium from the web app's printable page with a short read-only session."""

import uuid
from datetime import datetime

from sqlalchemy import text

from app.core.security import create_access_token
from app.reports import analytics_pdf
from tests.conftest import drain


def test_analytics_report_with_chosen_sections(make_user, monkeypatch, owner_engine):
    api = make_user()
    b = api.post("/api/v1/brands", json={"name": "Djezzy"}).json()["id"]
    seen = {}

    def fake_render(report):
        seen["url"] = analytics_pdf.page_url(report)
        seen["user"] = report.created_by
        return b"%PDF-1.7 fake"

    monkeypatch.setattr(analytics_pdf, "render", fake_render)
    r = api.post("/api/v1/reports", json={
        "kind": "analytics", "format": "pdf", "locale": "fr",
        "query": f"period=7d&brand={b}&zone=dz&zone=unknown&evil=1&tab=crisis",
        "sections": ["insights", "executive"]})
    assert r.status_code == 202, r.text
    rep = r.json()
    assert rep["kind"] == "analytics" and rep["brand_id"] == b
    assert rep["sections"] == ["executive", "insights"]          # in the Analytics order
    days = (datetime.fromisoformat(rep["period_end"])
            - datetime.fromisoformat(rep["period_start"])).days
    assert days == 7
    drain()
    done = api.get(f"/api/v1/reports/{rep['id']}").json()
    assert done["status"] == "ready", done
    assert done["filename"].startswith("djezzy-analytics-") and done["filename"].endswith(".pdf")
    d = api.get(f"/api/v1/reports/{rep['id']}/download")
    assert d.content.startswith(b"%PDF") and d.headers["content-type"] == "application/pdf"
    url = seen["url"]
    assert url.startswith("http://aynpulse-web:3000/print/analytics?") and "evil" not in url
    assert "tab=" not in url and "zone=dz&zone=unknown" in url
    assert "sections=executive%2Cinsights" in url and "server=1" in url
    assert str(seen["user"]) == _me(api)

    # Every tab by default.
    all_ = api.post("/api/v1/reports", json={"kind": "analytics", "format": "pdf"}).json()
    assert all_["sections"] == ["executive", "insights", "sentiment", "competition", "crisis",
                                "audience", "press"]
    with owner_engine.begin() as c:
        assert c.execute(text("SELECT count(*) FROM usage_events "
                              "WHERE metric = 'reports_generated'")).scalar() == 1


def test_analytics_report_validation(make_user):
    api = make_user()
    post = lambda **kw: api.post("/api/v1/reports", json={"kind": "analytics", **kw})  # noqa: E731
    assert post(format="xlsx").status_code == 422
    assert post(format="pdf", sections=[]).status_code == 422
    assert post(format="pdf", sections=["nope"]).status_code == 422
    assert post(format="pdf", query=f"brand={uuid.uuid4()}").status_code == 404
    other = make_user()
    ob = other.post("/api/v1/brands", json={"name": "Autre"}).json()["id"]
    assert post(format="pdf", query=f"brand={ob}").status_code == 404     # another tenant


def _me(api) -> str:
    return api.get("/api/v1/auth/me").json()["user_id"]


def test_read_only_session_only_reads(make_user, owner_engine):
    api = make_user()
    uid = _me(api)
    with owner_engine.begin() as c:
        sid = c.execute(text("SELECT family_id FROM refresh_tokens WHERE user_id = :u "
                             "AND revoked_at IS NULL LIMIT 1"), {"u": uid}).scalar()
    token, _ = create_access_token(uuid.UUID(uid), uuid.UUID(api.tenant_id), sid,
                                   ttl_seconds=60, read_only=True)
    h = {"authorization": f"Bearer {token}", "x-auth-mode": "token"}
    assert api.c.get("/api/v1/brands", headers=h).status_code == 200
    r = api.c.post("/api/v1/brands", headers=h, json={"name": "X"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "read_only"
