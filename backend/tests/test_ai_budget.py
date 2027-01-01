"""Monthly AI budget (app/nlp/budget.py): visible to platform operators only, blocked
mentions queued again when there is room, operators e-mailed at 80 % and 100 %."""

import hashlib
import uuid
from datetime import UTC, datetime

from sqlalchemy import text

from app.core.config import get_settings
from app.db.models import Mention, MentionAnalysis, UsageEvent
from app.db.session import session_scope, set_context
from app.nlp import budget
from tests.conftest import outbox


def _blocked(api, n=3):
    r = api.post("/api/v1/brands", json={"name": "Djezzy"})
    assert r.status_code == 201, r.text
    tenant = uuid.UUID(api.tenant_id)
    with session_scope() as db:
        set_context(db, tenant_id=tenant, user_id=None)
        for _ in range(n):
            url = f"https://x.dz/{uuid.uuid4().hex[:10]}"
            m = Mention(id=uuid.uuid4(), tenant_id=tenant, brand_id=uuid.UUID(r.json()["id"]),
                        entity_type="brand", entity_name="Djezzy", url=url, canonical_url=url,
                        domain="x.dz", title="t", original_text="Djezzy texte", snippet="",
                        collection_method="rss", connector="rss", connector_version="1",
                        verification_status="feed_item",
                        content_hash=hashlib.sha256(url.encode()).hexdigest())
            db.add(m)
            db.flush()
            db.add(MentionAnalysis(mention_id=m.id, tenant_id=tenant, status="pending",
                                   error=budget.QUOTA))


def _usage(api, quantity, at=None):
    tenant = uuid.UUID(api.tenant_id)
    with session_scope() as db:
        set_context(db, tenant_id=tenant, user_id=None)
        db.add(UsageEvent(tenant_id=tenant, metric="ai_calls", quantity=quantity,
                          occurred_at=at or datetime.now(UTC)))


def _nlp_jobs(owner_engine, tenant_id):
    with owner_engine.begin() as c:
        return c.scalar(text("SELECT count(*) FROM jobs WHERE kind = 'nlp.analyze' "
                             "AND tenant_id = :t"), {"t": tenant_id})


def test_clients_never_see_the_budget_reason(make_user):
    api = make_user()
    _blocked(api, 2)
    items = api.get("/api/v1/mentions").json()["items"]
    assert len(items) == 2
    for m in items:
        assert m["analysis"]["status"] == "pending" and m["analysis"]["error"] is None


def test_console_shows_budget_and_requeues_when_there_is_room(make_user, platform_admin,
                                                              custom_plan, owner_engine):
    api = platform_admin(make_user())
    cost = budget.cost_per_mention()
    custom_plan(api, max_ai_calls_per_month=10 * cost)
    _blocked(api, 3)
    _usage(api, 10 * cost)                                  # budget used up
    d = api.get(f"/api/v1/admin/tenants/{api.tenant_id}").json()["ai_budget"]
    assert d == {"used": 10 * cost, "limit": 10 * cost, "blocked": 3,
                 "cost_per_mention": cost, "share": 1.0}
    r = api.post(f"/api/v1/admin/tenants/{api.tenant_id}/ai-requeue")
    assert r.status_code == 200 and r.json() == {"queued": 0}
    custom_plan(api, max_ai_calls_per_month=12 * cost)      # room for two mentions
    assert api.post(f"/api/v1/admin/tenants/{api.tenant_id}/ai-requeue").json() == {"queued": 2}
    assert _nlp_jobs(owner_engine, api.tenant_id) >= 1
    # clients cannot use it
    other = make_user()
    assert other.post(f"/api/v1/admin/tenants/{other.tenant_id}/ai-requeue").status_code == 403


def test_analysis_leaves_calls_for_the_reports(make_user, custom_plan):
    assert [budget.reserve(x) for x in (None, 0, 40, 100, 3000, 100_000)] == [0, 0, 0, 2, 50, 50]
    api = make_user()
    custom_plan(api, max_ai_calls_per_month=1000)            # 20 kept for the reports
    _blocked(api, 3)
    _usage(api, 1000 - 20 - budget.cost_per_mention())       # room for one mention
    with session_scope() as db:
        set_context(db, tenant_id=uuid.UUID(api.tenant_id), user_id=None)
        assert budget.requeue(db, uuid.UUID(api.tenant_id)) == 1


def test_daily_requeue_and_operator_alerts(make_user, custom_plan, owner_engine, monkeypatch):
    monkeypatch.setattr(get_settings(), "platform_notify_emails", ["ops@aynpulse.example"])
    api = make_user()
    custom_plan(api, max_ai_calls_per_month=100)
    _blocked(api, 2)
    now = datetime(2026, 6, 20, 12, tzinfo=UTC)
    _usage(api, 70, datetime(2026, 6, 10, tzinfo=UTC))
    _usage(api, 35, datetime(2026, 6, 20, 10, tzinfo=UTC))
    tenant = uuid.UUID(api.tenant_id)
    with session_scope() as db:
        set_context(db, tenant_id=tenant, user_id=None)
        assert budget.crossed(db, tenant, now) == [0.8, 1.0]
        assert budget.crossed(db, tenant, datetime(2026, 6, 21, 13, tzinfo=UTC)) == []
        assert budget.crossed(db, tenant, datetime(2026, 7, 1, 1, tzinfo=UTC)) == []
        before = len(outbox().outbox)
        out = budget.daily(db, tenant, now)
    assert out["notified"] == 1
    # the June usage is not this month's (real clock): room again, both mentions re-queued
    assert out["requeued"] == 2
    from tests.conftest import drain
    drain()
    mails = outbox().outbox[before:]
    assert any(m.to_email == "ops@aynpulse.example" and "100 %" in m.subject for m in mails)
    assert all(m.to_email == "ops@aynpulse.example" for m in mails if "Budget IA" in m.subject)
