"""Sharing the analytics (docs/analytics.md, phase P8):
- CSV export of a tab, with the page filters (UTF-8 with BOM, separator of choice);
- automatic findings ("what to remember"), each linked to the mentions behind it;
- saved views (named page filters, shared within the organization) and their scheduled
  e-mail (weekly or monthly key figures with a link to the view).
"""

import contextlib
import csv
import io
import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from urllib.parse import parse_qs

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, require
from app.core.config import get_settings
from app.core.errors import Conflict, NotFound
from app.db.models import AnalyticsView, Membership, Tenant, User
from app.db.session import get_db
from app.modules.analytics import explore as ex
from app.modules.analytics import insights as ins

router = APIRouter(prefix="/analytics", tags=["analytics"])
Tab = Literal["executive", "insights", "sentiment", "competition", "crisis", "audience",
              "press"]


# --- CSV ------------------------------------------------------------------------------------


def _sections(tab: str, data: Any) -> list[tuple[str, list[str], list[list[Any]]]]:
    """(title, header, rows) of each block of a tab, in the order shown on screen."""
    if tab == "executive":
        k = data.kpis
        return [
            ("KPIs", ["kpi", "value", "previous", "change", "coverage"],
             [[n, v.value, v.previous, v.change, v.coverage] for n, v in k.items()]),
            ("Timeline", ["time", "mentions", "engagement", "reach"],
             [[b.t.isoformat(), b.volume, b.engagement, b.reach] for b in data.timeline]),
            ("Sentiment", ["sentiment", "mentions"],
             [[s, n] for s, n in data.sentiment.counts.items()]),
            ("Presence", ["entity", "score", "mentions", "engagement", "channels", "nss"],
             [[c["entity"], c["score"], c["volume"], c["engagement"], c["channels"], c["nss"]]
              for c in data.presence.compared]),
            ("Growth by channel", ["step", "delta", "value"],
             [[g.key, g.delta, g.value] for g in data.growth]),
        ]
    if tab == "sentiment":
        return [
            ("Sentiment by channel", ["channel", "positive", "neutral", "negative", "other"],
             [[r.channel, r.positive, r.neutral, r.negative, r.other] for r in data.by_channel]),
            ("Sentiment over time", ["time", "positive", "neutral", "negative"],
             [[b.t.isoformat(), b.positive, b.neutral, b.negative] for b in data.timeline]),
            ("Emotions", ["emotion", "mentions", "share"],
             [[e.key, e.count, e.share] for e in data.emotions]),
            ("Intents", ["intent", "mentions", "share"],
             [[e.key, e.count, e.share] for e in data.intents]),
            ("Channel > topic > sentiment", ["from", "to", "mentions"],
             [[lk.source, lk.target, lk.value] for lk in data.sankey_links]),
        ]
    if tab == "competition":
        names = [e.entity for e in data.entities]
        return [
            ("Brands", ["entity", "mentions", "sov_volume", "engagement", "sov_engagement",
                        "positive", "neutral", "negative", "other", "nss"],
             [[e.entity, e.volume, e.sov_volume, e.engagement, e.sov_engagement, e.positive,
               e.neutral, e.negative, e.other, e.nss] for e in data.entities]),
            ("Share of voice over time", ["time", *names],
             [[b.t.isoformat(), *[b.shares.get(n, 0) for n in names]] for b in data.timeline]),
            ("Topics compared", ["topic", *names],
             [[t.topic, *[t.counts.get(n, 0) for n in names]] for t in data.topics]),
        ]
    if tab == "crisis":
        return [
            ("Velocity", ["hour", "mentions", "usual", "threshold", "anomaly"],
             [[v.t.isoformat(), v.value, v.mean, v.upper, v.anomalous] for v in data.velocity]),
            ("Detractors", ["source", "channel", "negative", "mentions", "engagement"],
             [[d.label, d.channel, d.negative, d.total, d.engagement] for d in data.detractors]),
            ("Crises", ["started_at", "severity", "status", "peak_negative"],
             [[c.started_at.isoformat(), c.severity, c.status, c.peak_negative]
              for c in data.crises]),
            ("Emerging topics", ["day", "topic", "mentions", "expected"],
             [[e.day.isoformat(), e.topic, e.count, e.expected] for e in data.emerging]),
        ]
    if tab == "insights":
        return [
            ("Insights", ["rank", "title", "category", "tone", "insight", "implication",
                          "action", "mentions"],
             [[n + 1, i.title, i.category, i.tone, i.insight, i.implication, i.action,
               i.mentions] for n, i in enumerate(data.strategic)]),
            ("Signals", ["rank", "signal", "tone", "impact", "mentions", "numbers", "url"],
             [[n + 1, i.kind, i.tone, i.impact, i.mentions,
               json.dumps(i.params, ensure_ascii=False), i.url or ""]
              for n, i in enumerate(data.signals)]),
        ]
    if tab == "press":
        return [
            ("Summary", ["web_articles", "social_posts"], [[data.articles, data.posts]]),
            ("Sources", ["source", "channel", "items"],
             [[x.label, x.channel, x.count] for x in data.sources]),
            ("Articles and posts", ["published_at", "type", "channel", "source", "title", "url",
                                    "sentiment", "engagement"],
             [[(m.published_at or m.collected_at).isoformat(),
               "post" if m.platform else "article", m.platform or "web",
               m.publisher or m.domain, m.title or m.original_text[:120], m.url,
               (m.analysis or {}).get("sentiment") if m.analysed else "",
               sum((m.engagement or {}).values()) if m.engagement else ""]
              for m in data.page.items]),
        ]
    return [
        ("Topics", ["topic", "mentions", "positive", "negative", "nss"],
         [[c.topic, c.volume, c.positive, c.negative, c.nss] for c in data.topics]),
        ("Words", ["word", "mentions", "positive", "neutral", "negative"],
         [[w.word, w.count, w.positive, w.neutral, w.negative] for w in data.words]),
        ("Hashtags", ["hashtag", "mentions", "avg_engagement"],
         [[h.key, h.count, h.avg_engagement] for h in data.hashtags]),
        ("Emojis", ["emoji", "mentions", "avg_engagement"],
         [[h.key, h.count, h.avg_engagement] for h in data.emojis]),
        ("Day x hour", ["weekday", "hour", "mentions"],
         [[c.weekday, c.hour, c.count] for c in data.heatmap]),
        ("Sources", ["source", "channel", "mentions", "engagement", "nss"],
         [[s.label, s.channel, s.volume, s.engagement, s.nss] for s in data.sources]),
        ("Influencers", ["account", "channel", "followers", "mentions", "engagement", "rate"],
         [[i.label, i.channel, i.followers, i.mentions, i.engagement, i.rate]
          for i in data.influencers]),
    ]


def _cell(v: Any) -> Any:
    """Neutralise spreadsheet formulas in text cells (a mention can start with "=")."""
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + v
    return "" if v is None else v


TABS = {"executive": ex.executive, "sentiment": ex.sentiment_tab,
        "competition": ex.competition_tab, "crisis": ex.crisis_tab, "audience": ex.audience_tab,
        "press": lambda **kw: ex.press_review(**kw, sort="recent", limit=200, offset=0),
        "insights": lambda **kw: ins.top_insights(**kw, lang="fr")}


@router.get("/export.csv")
def export_csv(tab: Tab = "executive", sep: Literal[";", ",", "tab"] = ";",
               ctx: AuthContext = Depends(require("mentions:read")),
               db: Session = Depends(get_db), p: ex.Params = Depends()) -> Response:
    data = TABS[tab](ctx=ctx, db=db, p=p)
    buf = io.StringIO()
    w = csv.writer(buf, delimiter="\t" if sep == "tab" else sep, lineterminator="\r\n")
    f = ex._resolve(db, ctx, p)
    w.writerow(["AynPulse analytics", tab, f.start.isoformat(), f.end.isoformat()])
    for title, head, rows in _sections(tab, data):
        w.writerow([])
        w.writerow([title])
        w.writerow(head)
        for r in rows:
            w.writerow([_cell(v) for v in r])
    name = f"analytics-{tab}-{f.start.date()}-{f.end.date()}.csv"
    return Response("﻿" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


# --- findings -------------------------------------------------------------------------------


class Finding(BaseModel):
    key: str                        # an.ins.<key> in the interface
    tone: Literal["good", "bad", "info"]
    params: dict[str, Any] = {}
    drill: dict[str, Any] | None = None     # the mentions behind it (drill-down parameters)


MIN_BASE = 10                       # no "+200 %" on 2 → 6 mentions


def findings(ctx: Any, db: Session, p: ex.Params) -> list[Finding]:
    """Rule-based, from the same aggregates as the charts: every number can be checked by
    clicking through. Ordered by importance."""
    x = ex.executive(ctx=ctx, db=db, p=p)
    s = ex.sentiment_tab(ctx=ctx, db=db, p=p)
    c = ex.crisis_tab(ctx=ctx, db=db, p=p)
    out: list[Finding] = []
    if c.anomalies:
        out.append(Finding(key="anomalies", tone="bad", params={"n": c.anomalies}))
    vol = x.kpis["volume"]
    if vol.previous and vol.previous >= MIN_BASE and vol.change is not None \
            and abs(vol.change) >= 0.3:
        out.append(Finding(key="volume_up" if vol.change > 0 else "volume_down", tone="info",
                           params={"pct": round(abs(vol.change) * 100), "n": vol.value,
                                   "prev": vol.previous}))
    if x.nss.value is not None and x.nss.previous is not None:
        d = round(x.nss.value - x.nss.previous, 1)
        if abs(d) >= 10:
            out.append(Finding(key="nss_up" if d > 0 else "nss_down",
                               tone="good" if d > 0 else "bad",
                               params={"points": abs(d), "nss": x.nss.value}))
    steps = [g for g in x.growth if g.key not in ("previous", "current")]
    if steps and abs(steps[0].delta) >= 5:
        g = steps[0]
        out.append(Finding(key="channel_growth" if g.delta > 0 else "channel_drop", tone="info",
                           params={"channel": g.key, "n": abs(g.delta)},
                           drill={"channel": g.key}))
    worst = None
    for r in s.by_channel:
        drawn = r.positive + r.neutral + r.negative
        if drawn >= MIN_BASE and (worst is None or r.negative / drawn > worst[1]):
            worst = (r.channel, r.negative / drawn)
    if worst and worst[1] >= 0.4:
        out.append(Finding(key="negative_channel", tone="bad",
                           params={"channel": worst[0], "pct": round(worst[1] * 100)},
                           drill={"channel": worst[0], "sentiment": "negative"}))
    risky = [i for i in s.intents if i.key in ("boycott_intent", "escalation_threat")]
    if risky:
        n = sum(i.count for i in risky)
        out.append(Finding(key="boycott", tone="bad", params={"n": n},
                           drill={"intent": risky[0].key}))
    complaints = next((i for i in s.intents if i.key == "complaint"), None)
    if complaints and complaints.count >= 5 and (complaints.share or 0) >= 0.2:
        out.append(Finding(key="complaints", tone="bad",
                           params={"pct": round((complaints.share or 0) * 100),
                                   "n": complaints.count}, drill={"intent": "complaint"}))
    if c.emerging:
        e = max(c.emerging, key=lambda e: e.count - e.expected)
        out.append(Finding(key="emerging", tone="info", params={"topic": e.topic, "n": e.count},
                           drill={"topic": e.topic}))
    if s.emotions:
        top = s.emotions[0]
        if top.count >= 5:
            out.append(Finding(key="emotion", tone="info",
                               params={"emotion": top.key, "pct": round((top.share or 0) * 100)},
                               drill={"emotion": top.key}))
    if not out and vol.value:
        out.append(Finding(key="stable", tone="good", params={"n": vol.value}))
    return out[:6]


@router.get("/insights", response_model=list[Finding])
def insights(ctx: AuthContext = Depends(require("mentions:read")), db: Session = Depends(get_db),
             p: ex.Params = Depends()) -> list[Finding]:
    return findings(ctx, db, p)


# --- saved views ----------------------------------------------------------------------------


class ViewIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    query: str = Field(default="", max_length=2000)
    schedule: Literal["none", "weekly", "monthly"] = "none"
    recipients: list[uuid.UUID] = Field(default_factory=list, max_length=20)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("empty name")
        return v

    @field_validator("query")
    @classmethod
    def _query(cls, v: str) -> str:
        return v.lstrip("?")


class ViewOut(BaseModel):
    id: uuid.UUID
    name: str
    query: str
    schedule: str
    recipients: list[uuid.UUID]
    last_sent_at: datetime | None
    created_by: uuid.UUID | None


def _out(v: AnalyticsView) -> ViewOut:
    return ViewOut(id=v.id, name=v.name, query=v.query, schedule=v.schedule,
                   recipients=list(v.recipients or []), last_sent_at=v.last_sent_at,
                   created_by=v.created_by)


def _members(db: Session, tenant_id: uuid.UUID, ids: list[uuid.UUID]) -> list[uuid.UUID]:
    if not ids:
        return []
    ok = set(db.scalars(select(Membership.user_id).where(
        Membership.tenant_id == tenant_id, Membership.status == "active",
        Membership.user_id.in_(ids))))
    missing = [i for i in ids if i not in ok]
    if missing:
        raise NotFound("Recipients must be members of the organization")
    return list(dict.fromkeys(ids))


@router.get("/views", response_model=list[ViewOut])
def list_views(ctx: AuthContext = Depends(require("mentions:read")),
               db: Session = Depends(get_db)) -> list[ViewOut]:
    return [_out(v) for v in db.scalars(select(AnalyticsView).where(
        AnalyticsView.tenant_id == ctx.tenant_id).order_by(func.lower(AnalyticsView.name)))]


@router.post("/views", response_model=ViewOut, status_code=201)
def create_view(body: ViewIn, ctx: AuthContext = Depends(require("nlp:correct")),
                db: Session = Depends(get_db)) -> ViewOut:
    if (db.scalar(select(func.count()).select_from(AnalyticsView)
                  .where(AnalyticsView.tenant_id == ctx.tenant_id)) or 0) >= 50:
        raise Conflict("At most 50 saved views")
    v = AnalyticsView(id=uuid.uuid4(), tenant_id=ctx.tenant_id, name=body.name, query=body.query,
                      schedule=body.schedule,
                      recipients=_members(db, ctx.tenant_id, body.recipients),
                      created_by=ctx.user_id)
    db.add(v)
    try:
        db.flush()
    except IntegrityError as e:
        raise Conflict("A view with this name already exists") from e
    db.commit()
    return _out(v)


@router.put("/views/{view_id}", response_model=ViewOut)
def update_view(view_id: uuid.UUID, body: ViewIn,
                ctx: AuthContext = Depends(require("nlp:correct")),
                db: Session = Depends(get_db)) -> ViewOut:
    v = db.get(AnalyticsView, view_id)
    if v is None or v.tenant_id != ctx.tenant_id:
        raise NotFound("View not found")
    v.name, v.query, v.schedule = body.name, body.query, body.schedule
    v.recipients = _members(db, ctx.tenant_id, body.recipients)
    v.updated_at = datetime.now(UTC)
    try:
        db.flush()
    except IntegrityError as e:
        raise Conflict("A view with this name already exists") from e
    db.commit()
    return _out(v)


@router.delete("/views/{view_id}", status_code=204)
def delete_view(view_id: uuid.UUID, ctx: AuthContext = Depends(require("nlp:correct")),
                db: Session = Depends(get_db)) -> Response:
    v = db.get(AnalyticsView, view_id)
    if v is None or v.tenant_id != ctx.tenant_id:
        raise NotFound("View not found")
    db.delete(v)
    db.commit()
    return Response(status_code=204)


# --- scheduled e-mail -----------------------------------------------------------------------


@dataclass
class _Ctx:
    """The parts of an auth context the analytics need, for the maintenance run."""
    tenant_id: uuid.UUID


def params_from_query(query: str, period: str) -> ex.Params:
    """A saved /analytics query string as API parameters, over `period` (7d or 30d for the
    scheduled e-mail)."""
    q = parse_qs(query)
    brand = (q.get("brand") or [None])[0]
    try:
        brand_id = uuid.UUID(brand) if brand else None
    except ValueError:
        brand_id = None

    def ids(key: str) -> list[uuid.UUID]:
        out = []
        for v in q.get(key, []):
            with contextlib.suppress(ValueError):
                out.append(uuid.UUID(v))
        return out
    return ex.Params(period=period, start=None, end=None, brand_id=brand_id, project_id=None,
                     entity_type=[], entity=[], channel=q.get("channel", []),
                     sentiment=q.get("sentiment", []), language=q.get("language", []),
                     content=[c for c in q.get("content", [])
                              if c in ("post", "comment", "article")],
                     emotion=[], topic=[], intent=[], tag=ids("tag"),
                     zone=[z for z in q.get("zone", []) if z in ("dz", "unknown", "foreign")],
                     sector=(ids("sector") or [None])[0])


def due(v: AnalyticsView, now: datetime) -> bool:
    if v.schedule == "weekly":
        return v.last_sent_at is None or now - v.last_sent_at >= timedelta(days=7, hours=-2)
    if v.schedule == "monthly":
        return v.last_sent_at is None or (now.year, now.month) != (v.last_sent_at.year,
                                                                   v.last_sent_at.month)
    return False


def _fmt(v: float | int | None, suffix: str = "") -> str:
    if v is None:
        return "—"
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return f"{v}{suffix}"


def send_due_views(db: Session, tenant_id: uuid.UUID, now: datetime) -> int:
    """Daily maintenance: e-mail the views whose schedule is due (RLS context set)."""
    from html import escape

    from app.modules.notifications.email import EmailMessage, queue_email
    s = get_settings()
    sent = 0
    tenant = db.get(Tenant, tenant_id)
    for v in db.scalars(select(AnalyticsView).where(AnalyticsView.tenant_id == tenant_id,
                                                    AnalyticsView.schedule != "none")):
        if not due(v, now) or not v.recipients:
            continue
        period = "7d" if v.schedule == "weekly" else "30d"
        x = ex.executive(ctx=_Ctx(tenant_id), db=db, p=params_from_query(v.query, period))
        k = x.kpis
        neg = x.sentiment.counts.get("negative", 0)
        drawn = sum(x.sentiment.counts.get(c, 0) for c in ("positive", "neutral", "negative"))
        def pct(change: float | None) -> str:
            return _fmt(round(change * 100) if change is not None else None, " %")
        lines = [
            ("Mentions", _fmt(k["volume"].value), pct(k["volume"].change)),
            ("Engagement", _fmt(k["engagement"].value), pct(k["engagement"].change)),
            ("NSS", _fmt(k["nss"].value), _fmt(k["nss"].previous)),
            ("Négatives", _fmt(round(neg / drawn * 100) if drawn else None, " %"), ""),
        ]
        link = f"{s.app_base_url.rstrip('/')}/analytics?{v.query}".rstrip("?")
        title = f"{v.name} — {'7 derniers jours' if period == '7d' else '30 derniers jours'}"
        text = (f"{tenant.name if tenant else ''}\n{title}\n\n"
                + "\n".join(f"{a} : {b}" + (f" (période précédente / variation : {c})" if c else "")
                            for a, b, c in lines)
                + f"\n\nVoir la vue : {link}\n")
        html = ("<div style='font-family:sans-serif'>"
                f"<p style='color:#6b7d79'>{escape(tenant.name if tenant else '')}</p>"
                f"<h2 style='margin:0 0 12px'>{escape(title)}</h2><table cellpadding='6'>"
                + "".join(f"<tr><td>{escape(a)}</td><td><b>{escape(b)}</b></td>"
                          f"<td style='color:#6b7d79'>{escape(c)}</td></tr>" for a, b, c in lines)
                + f"</table><p><a href='{escape(link)}'>Ouvrir la vue dans AynPulse</a></p></div>")
        users = db.execute(select(User.email, User.full_name)
                           .where(User.id.in_(v.recipients))).all()
        for email, name in users:
            queue_email(db, EmailMessage(to_email=email, to_name=name or "", subject=title,
                                         html=html, text=text, tags=("analytics_view",)),
                        tenant_id=tenant_id)
            sent += 1
        v.last_sent_at = now
    return sent
