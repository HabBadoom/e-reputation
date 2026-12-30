"""Monthly AI budget of an organization, for the platform operators only.

When the plan's `max_ai_calls_per_month` is used up, analysis stops and mentions stay
`pending` with the reason `ai_quota_reached` (app/nlp/service.py). Clients only ever see
"pending": the reason is removed from everything they receive. This module:
- reports the budget (used, limit, blocked mentions) to the admin console;
- puts blocked mentions back in the analysis queue as soon as there is room again (new month
  or raised limit), from the daily maintenance or on demand from the console;
- tells the platform notification addresses when an organization crosses 80 % and 100 %.
"""

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import MentionAnalysis, Tenant

log = logging.getLogger("repintel.nlp.budget")
QUOTA = "ai_quota_reached"
# Analysis stopped for a reason that passes: our budget, or the provider refusing calls (too
# many this minute, or no credit left). These mentions are analysed later, never dropped.
PAUSED = (QUOTA, "rate_limited", "quota_exceeded")
REQUEUE_MAX = 2000                      # per organization and run
THRESHOLDS = (0.8, 1.0)


def cost_per_mention() -> int:
    """AI calls one analysis uses at most: every annotator plus the arbiter."""
    return get_settings().nlp_annotators + 1


def reserve(limit: int | None) -> int:
    """Calls the analysis of mentions leaves for the reports and the insights (2 % of the
    budget, 50 at most): a month of heavy collection must not leave the reports without AI."""
    return min(50, limit // 50) if limit else 0


# Same month as usage_this_month() and the plan limit: calendar month in Algiers time.
USED_SQL = text("""
    SELECT coalesce(sum(quantity), 0) FROM usage_events
    WHERE tenant_id = :t AND metric = 'ai_calls'
      AND occurred_at >= date_trunc('month', CAST(:now AS timestamptz) AT TIME ZONE
                                    'Africa/Algiers') AT TIME ZONE 'Africa/Algiers'
      AND (CAST(:until AS timestamptz) IS NULL OR occurred_at < CAST(:until AS timestamptz))""")


def _used(db: Session, tenant_id: uuid.UUID, now: datetime,
          until: datetime | None = None) -> int:
    """AI calls of the month of `now`, optionally only those before `until`."""
    db.flush()
    return int(db.scalar(USED_SQL, {"t": tenant_id, "now": now, "until": until}) or 0)


def summary(db: Session, tenant_id: uuid.UUID, now: datetime | None = None) -> dict[str, Any]:
    """Budget of the organization in the current RLS context (the caller sets it)."""
    from app.modules.billing.entitlements import _limit
    now = now or datetime.now(UTC)
    limit = _limit(db, tenant_id, "max_ai_calls_per_month")
    used = _used(db, tenant_id, now)
    blocked = db.scalar(select(func.count()).select_from(MentionAnalysis).where(
        MentionAnalysis.tenant_id == tenant_id,
        MentionAnalysis.status.in_(("pending", "failed")), MentionAnalysis.error.in_(PAUSED))) or 0
    return {"used": used, "limit": limit, "blocked": int(blocked),
            "cost_per_mention": cost_per_mention(),
            "share": round(used / limit, 4) if limit else None}


def requeue(db: Session, tenant_id: uuid.UUID) -> int:
    """Queue as many budget-blocked mentions as the remaining budget allows (newest first).
    They keep their reason until analysed."""
    from app.jobs.queue import enqueue
    from app.modules.billing.entitlements import _limit, remaining_this_month
    left = remaining_this_month(db, tenant_id, "max_ai_calls_per_month")
    if left is not None:
        left -= reserve(_limit(db, tenant_id, "max_ai_calls_per_month"))
    room = REQUEUE_MAX if left is None else min(REQUEUE_MAX, left // cost_per_mention())
    if room <= 0:
        return 0
    ids = [str(i) for i in db.scalars(
        select(MentionAnalysis.mention_id).where(
            MentionAnalysis.tenant_id == tenant_id,
            MentionAnalysis.status.in_(("pending", "failed")),
            MentionAnalysis.error.in_(PAUSED))
        .order_by(MentionAnalysis.mention_id).limit(room))]
    size = get_settings().nlp_batch_size
    for i in range(0, len(ids), size):
        enqueue(db, "nlp.analyze", {"mention_ids": ids[i:i + size]}, tenant_id=tenant_id,
                max_attempts=3)
    return len(ids)


def crossed(db: Session, tenant_id: uuid.UUID, now: datetime) -> list[float]:
    """Thresholds crossed during the last 24 h (stateless: the daily run looks back one day,
    so each crossing is reported once)."""
    from app.modules.billing.entitlements import _limit
    limit = _limit(db, tenant_id, "max_ai_calls_per_month")
    if not limit:
        return []
    before = _used(db, tenant_id, now, until=now - timedelta(days=1))
    after = _used(db, tenant_id, now)
    # 100 %: no room left for one more mention, the reports' reserve set aside.
    full = max(1, limit - reserve(limit) - cost_per_mention() + 1)
    return [t for t in THRESHOLDS if before < min(t * limit, full) <= after]


def notify(db: Session, tenant_id: uuid.UUID, thresholds: list[float], used: int,
           limit: int) -> int:
    """E-mail the platform notification addresses (never the organization's members)."""
    from app.modules.notifications.email import EmailMessage, queue_email
    s = get_settings()
    if not thresholds or not s.platform_notify_emails:
        return 0
    t = db.get(Tenant, tenant_id)
    pct = int(max(thresholds) * 100)
    body = (f"Organisation : {t.name if t else tenant_id}\nBudget IA du mois : {used} / {limit} "
            f"appels ({pct} % atteint)\n"
            + ("Les nouvelles mentions ne sont plus analysées jusqu'au mois prochain ou à "
               "l'augmentation de la limite ; elles seront relancées automatiquement.\n"
               if max(thresholds) >= 1 else "")
            + f"\nConsole : {s.app_base_url.rstrip('/')}/admin/organizations/{tenant_id}")
    for to in s.platform_notify_emails:
        queue_email(db, EmailMessage(
            to_email=to, to_name="", subject=f"[{s.email_from_name}] Budget IA {pct} % — "
            f"{t.name if t else tenant_id}",
            html="<pre>" + body.replace("&", "&amp;").replace("<", "&lt;") + "</pre>",
            text=body, tags=("ai_budget",)))
    return len(s.platform_notify_emails)


def daily(db: Session, tenant_id: uuid.UUID, now: datetime) -> dict[str, int]:
    """Daily maintenance step for one organization (RLS context already set)."""
    from app.modules.billing.entitlements import _limit
    out = {"requeued": requeue(db, tenant_id), "notified": 0}
    hits = crossed(db, tenant_id, now)
    if hits:
        limit = _limit(db, tenant_id, "max_ai_calls_per_month") or 0
        out["notified"] = notify(db, tenant_id, hits, _used(db, tenant_id, now), limit)
    return out


def retry_soon(db: Session, tenant_id: uuid.UUID, mention_ids: list[uuid.UUID],
               tries: int) -> int:
    """After "too many calls this minute": the mentions of the batch left aside are tried again
    a few minutes later, five times at most; the nightly run takes over afterwards."""
    from app.jobs.queue import enqueue
    if tries >= 5:
        return 0
    db.flush()                       # the session does not flush by itself
    left = [str(i) for i in db.scalars(select(MentionAnalysis.mention_id).where(
        MentionAnalysis.tenant_id == tenant_id, MentionAnalysis.mention_id.in_(mention_ids),
        MentionAnalysis.status == "pending", MentionAnalysis.error == "rate_limited"))]
    if left:
        enqueue(db, "nlp.analyze", {"mention_ids": left, "tries": tries + 1},
                tenant_id=tenant_id, max_attempts=3,
                run_after=datetime.now(UTC) + timedelta(minutes=5 * (tries + 1)))
    return len(left)
