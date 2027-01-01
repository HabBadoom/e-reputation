"""Reporting & Analytics API (docs/analytics.md): one endpoint per tab and a drill-down that
lists exactly the mentions a chart point counts. Every query goes through
`app.analytics.filters`, the shared filter layer; formulas live in `app.analytics.metrics`.
"""

import re
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.analytics import filters as af
from app.analytics import metrics as mx
from app.api.deps import AuthContext, require
from app.core.config import get_settings
from app.core.errors import AppError, NotFound
from app.db.models import (
    AnalyticsEvent,
    Brand,
    CrisisEvent,
    Mention,
    MentionAnalysis,
    MentionTag,
    MentionTagLink,
    TrendEvent,
)
from app.db.session import get_db
from app.modules.admin.roles import in_team
from app.modules.analytics import watch
from app.modules.mentions.router import MentionOut, _out

router = APIRouter(prefix="/analytics", tags=["analytics"])

Period = Literal["24h", "7d", "30d", "90d"]
PERIODS = {"24h": timedelta(hours=24), "7d": timedelta(days=7), "30d": timedelta(days=30),
           "90d": timedelta(days=90)}
MAX_SPAN = timedelta(days=366)
SENTIMENTS = ("positive", "negative", "neutral", "mixed", "uncertain", "unanalysed")


# --- query parameters -----------------------------------------------------------------------


class Params:
    """Global filters of the page, as query parameters (lists repeat the key)."""

    def __init__(self, period: Period | None = "30d", start: datetime | None = None,
                 end: datetime | None = None, brand_id: uuid.UUID | None = None,
                 project_id: uuid.UUID | None = None,
                 entity_type: list[Literal["brand", "product", "competitor"]] = Query(
                     default=[]),
                 entity: list[str] = Query(default=[], max_length=20),
                 channel: list[str] = Query(default=[], max_length=20),
                 sentiment: list[str] = Query(default=[], max_length=6),
                 language: list[str] = Query(default=[], max_length=10),
                 content: list[Literal["post", "comment", "article"]] = Query(default=[]),
                 emotion: list[str] = Query(default=[], max_length=20),
                 topic: list[str] = Query(default=[], max_length=20),
                 intent: list[str] = Query(default=[], max_length=20),
                 tag: list[uuid.UUID] = Query(default=[], max_length=20),
                 zone: list[Literal["dz", "unknown", "foreign"]] = Query(default=[]),
                 sector: list[uuid.UUID] | uuid.UUID | None = Query(default=[],
                                                                      max_length=20)) -> None:
        self.period, self.start, self.end = period, start, end
        # One or several sectors of the brand (Reports may tick several).
        self.sectors = [sector] if isinstance(sector, uuid.UUID) else list(sector or [])
        self.brand_id, self.project_id = brand_id, project_id
        self.entity_type = tuple(entity_type)
        self.lists = {"entities": entity, "channels": channel, "sentiments": sentiment,
                      "languages": language, "contents": content, "emotions": emotion,
                      "topics": topic, "intents": intent, "tags": [str(x) for x in tag],
                      "zones": zone}


class PointParams:
    """The clicked point's filter (`d_*`), combined with the global filters."""

    def __init__(self, d_channel: list[str] = Query(default=[], max_length=20),
                 d_sentiment: list[str] = Query(default=[], max_length=6),
                 d_language: list[str] = Query(default=[], max_length=10),
                 d_content: list[str] = Query(default=[], max_length=3),
                 d_emotion: list[str] = Query(default=[], max_length=20),
                 d_topic: list[str] = Query(default=[], max_length=20),
                 d_intent: list[str] = Query(default=[], max_length=20),
                 d_hashtag: list[str] = Query(default=[], max_length=20),
                 d_emoji: list[str] = Query(default=[], max_length=20),
                 d_tag: list[uuid.UUID] = Query(default=[], max_length=20),
                 d_word: list[str] = Query(default=[], max_length=5),
                 d_wilaya: list[str] = Query(default=[], max_length=69),
                 d_demand: list[str] = Query(default=[], max_length=7),
                 d_zone: list[Literal["dz", "unknown", "foreign"]] = Query(default=[]),
                 d_entity: str | None = Query(default=None, max_length=200),
                 d_entity_type: Literal["brand", "product", "competitor"] | None = None,
                 d_source: str | None = Query(default=None, max_length=500),
                 d_day: date | None = None,
                 d_hour: int | None = Query(default=None, ge=0, le=23),
                 d_weekday: int | None = Query(default=None, ge=1, le=7)) -> None:
        self.value = af.Drilldown(
            channels=tuple(d_channel), sentiments=tuple(d_sentiment),
            languages=tuple(d_language), contents=tuple(d_content),
            emotions=tuple(d_emotion), topics=tuple(d_topic), intents=tuple(d_intent),
            hashtags=tuple(h.lower() for h in d_hashtag), emojis=tuple(d_emoji),
            tags=tuple(str(x) for x in d_tag), words=tuple(w.lower() for w in d_word),
            wilayas=tuple(w.zfill(2) for w in d_wilaya), zones=tuple(d_zone),
            demands=tuple(d_demand),
            entity=d_entity, entity_type=d_entity_type, source=d_source, day=d_day,
            hour=d_hour, weekday=d_weekday)


def _resolve(db: Session, ctx: AuthContext, p: Params) -> af.AnalyticsFilters:
    if p.brand_id and db.scalar(select(Brand.id).where(
            Brand.id == p.brand_id, Brand.tenant_id == ctx.tenant_id)) is None:
        raise NotFound("Brand not found")
    if p.start or p.end:
        if not (p.start and p.end):
            raise AppError("start and end go together", code="invalid_period")
        tz = ZoneInfo(get_settings().analytics_timezone)
        start, end = (d if d.tzinfo else d.replace(tzinfo=tz) for d in (p.start, p.end))
        if end <= start or end - start > MAX_SPAN:
            raise AppError("The period must be positive and at most 366 days",
                           code="invalid_period")
    else:
        # Rounded to the minute so repeated calls hit the same buckets (and cache).
        end = datetime.now(UTC).replace(second=0, microsecond=0) + timedelta(minutes=1)
        start = end - PERIODS[p.period or "30d"]
    lists = {k: tuple(v) for k, v in p.lists.items()}
    if getattr(p, "sectors", None):
        lists["entities"] = _sector_names(db, ctx, p, lists["entities"])
    return af.AnalyticsFilters(
        tenant_id=ctx.tenant_id, start=start, end=end, brand_id=p.brand_id,
        project_id=p.project_id, entity_types=p.entity_type or af.OWN, **lists)


def _sector_names(db: Session, ctx: AuthContext, p: Params,
                  chosen: tuple[str, ...]) -> tuple[str, ...]:
    """A sector = its products and its competitors (plus the brand's competitors that have no
    sector: they compete in every line); several sectors add up. Combined with any entities
    already chosen. The brand itself belongs to no sector in particular: its own mentions are
    left out, unless every sector of the brand is chosen, which is the whole brand."""
    from app.db.models import Competitor, Product, Sector
    names: set[str] = set()
    brands: set[uuid.UUID] = set()
    for sid in dict.fromkeys(p.sectors):
        sector = db.get(Sector, sid)
        if sector is None or sector.tenant_id != ctx.tenant_id or (
                p.brand_id and sector.brand_id != p.brand_id):
            raise NotFound("Sector not found")
        brands.add(sector.brand_id)
        names |= set(db.scalars(select(Product.name).where(Product.sector_id == sector.id)))
        names |= set(db.scalars(select(Competitor.name).where(
            Competitor.brand_id == sector.brand_id,
            (Competitor.sector_id == sector.id) | Competitor.sector_id.is_(None))))
    for b in brands:
        if set(db.scalars(select(Sector.id).where(Sector.brand_id == b))) <= set(p.sectors):
            for model in (Product, Competitor):
                names |= set(db.scalars(select(model.name).where(model.brand_id == b)))
            names |= set(db.scalars(select(Brand.name).where(Brand.id == b)))
    if chosen:
        names &= set(chosen)
    return tuple(sorted(names)) or (" ",)   # empty: a name no entity has (names are trimmed)


# --- shapes ---------------------------------------------------------------------------------


class PeriodOut(BaseModel):
    start: datetime
    end: datetime
    previous_start: datetime
    previous_end: datetime
    granularity: Literal["hour", "day"]
    timezone: str


class Kpi(BaseModel):
    value: float | None
    previous: float | None
    change: float | None                # ratio; None = undefined (previous 0) or no value
    available: bool = True
    reason: str | None = None           # why a value is missing: sample_too_small, …
    sample: int | None = None
    coverage: float | None = None       # share of mentions the value is based on
    series: list[float | None] = []


class Bucket(BaseModel):
    t: datetime
    volume: int
    engagement: int
    reach: int = 0


class EventOut(BaseModel):
    t: datetime
    kind: Literal["crisis", "annotation"]
    id: uuid.UUID
    severity: str | None = None         # crisis
    status: str | None = None           # crisis
    label: str | None = None            # annotation


class PresenceOut(BaseModel):
    value: float | None
    previous: float | None
    available: bool
    reason: str | None = None
    entity: str | None = None
    compared: list[dict[str, Any]] = []
    weights: dict[str, float] = mx.PRESENCE_WEIGHTS


class SentimentOut(BaseModel):
    counts: dict[str, int]
    total: int
    analysed: int


class NssOut(BaseModel):
    value: float | None
    previous: float | None
    sample: int
    previous_sample: int
    min_sample: int


class Step(BaseModel):
    key: str
    base: int
    value: int
    delta: int


class Executive(BaseModel):
    period: PeriodOut
    kpis: dict[str, Kpi]
    timeline: list[Bucket]
    events: list[EventOut]
    presence: PresenceOut
    sentiment: SentimentOut
    nss: NssOut
    growth: list[Step]


class DrilldownPage(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[MentionOut]


# --- helpers --------------------------------------------------------------------------------


def _totals(db: Session, f: af.AnalyticsFilters) -> dict[str, int]:
    sql, params = af.where(f)
    r = db.execute(text(f"""
        SELECT count(*) AS volume,
               coalesce(sum({af.ENGAGEMENT}), 0) AS engagement,
               count({af.ENGAGEMENT}) AS with_engagement,
               coalesce(sum({af.REACH}), 0) AS reach, count({af.REACH}) AS with_reach
        {sql}"""), params).one()
    return {"volume": int(r.volume), "engagement": int(r.engagement),
            "with_engagement": int(r.with_engagement), "reach": int(r.reach),
            "with_reach": int(r.with_reach)}


def _timeline(db: Session, f: af.AnalyticsFilters, unit: str) -> list[Bucket]:
    """Zero-filled buckets in the analytics timezone."""
    sql, params = af.where(f)
    rows = db.execute(text(f"""
        SELECT date_trunc('{unit}', {af.LOCAL}) AS b, count(*) AS volume,
               coalesce(sum({af.ENGAGEMENT}), 0) AS engagement,
               coalesce(sum({af.REACH}), 0) AS reach
        {sql} GROUP BY 1"""), params)
    got = {r.b: (int(r.volume), int(r.engagement), int(r.reach)) for r in rows}
    tz = ZoneInfo(params["tz"])
    step = timedelta(hours=1) if unit == "hour" else timedelta(days=1)
    local = f.start.astimezone(tz).replace(tzinfo=None, minute=0, second=0, microsecond=0)
    if unit == "day":
        local = local.replace(hour=0)
    last = f.end.astimezone(tz).replace(tzinfo=None)
    out = []
    while local < last:
        v, e, rc = got.get(local, (0, 0, 0))
        out.append(Bucket(t=local.replace(tzinfo=tz), volume=v, engagement=e, reach=rc))
        local += step
    return out


def _sentiment(db: Session, f: af.AnalyticsFilters) -> dict[str, int]:
    got = af.breakdown(db, f, "sentiment")
    return {k: got.get(k, 0) for k in SENTIMENTS}


def _nss(counts: dict[str, int]) -> float | None:
    return mx.nss(counts["positive"], counts["negative"], mx.analysed(counts),
                  get_settings().reputation_min_sample)


def _presence(db: Session, f: af.AnalyticsFilters, brand_name: str | None
              ) -> tuple[dict[str, float | None], list[dict[str, Any]]]:
    """Presence of the brand and of its followed competitors (entity types brand and
    competitor, products apart so the comparison is like for like)."""
    g = af.AnalyticsFilters(**{**f.__dict__, "entity_types": ("brand", "competitor")})
    sql, params = af.where(g)
    rows = db.execute(text(f"""
        SELECT m.entity_name AS e, count(*) AS volume,
               coalesce(sum({af.ENGAGEMENT}), 0) AS engagement,
               count(DISTINCT {af.CHANNEL}) AS channels,
               count(*) FILTER (WHERE {af.SENTIMENT} = 'positive') AS pos,
               count(*) FILTER (WHERE {af.SENTIMENT} = 'negative') AS neg,
               count(*) FILTER (WHERE {af.SENTIMENT} IN ('positive','negative','neutral','mixed'))
                 AS analysed
        {sql} GROUP BY 1"""), params).all()
    channels = len(af.breakdown(db, g, "channel"))   # channels where any of them appears
    m = get_settings().reputation_min_sample
    inputs = {r.e: mx.PresenceInput(int(r.volume), int(r.engagement), int(r.channels),
                                    mx.nss(int(r.pos), int(r.neg), int(r.analysed), m))
              for r in rows}
    scores = mx.presence_scores(inputs, channels)
    compared = [{"entity": e, "score": scores[e], "volume": i.volume,
                 "engagement": i.engagement, "channels": i.channels, "nss": i.nss,
                 "is_brand": e == brand_name} for e, i in inputs.items()]
    return scores, sorted(compared, key=lambda c: (c["score"] is None, -(c["score"] or 0)))


def _brand(db: Session, ctx: AuthContext, f: af.AnalyticsFilters) -> Brand | None:
    if f.brand_id:
        return db.get(Brand, f.brand_id)
    brands = db.scalars(select(Brand).where(Brand.tenant_id == ctx.tenant_id).limit(2)).all()
    return brands[0] if len(brands) == 1 else None


def _kpi(cur: float | None, prev: float | None, **kw: Any) -> Kpi:
    ch = mx.change(cur, prev) if cur is not None and prev is not None else None
    return Kpi(value=cur, previous=prev, change=ch, **kw)


# --- endpoints ------------------------------------------------------------------------------


@router.get("/executive", response_model=Executive)
def executive(ctx: AuthContext = Depends(require("mentions:read")),
              db: Session = Depends(get_db), p: Params = Depends()) -> Executive:
    f = _resolve(db, ctx, p)
    ps, pe = mx.previous_period(f.start, f.end)
    prev = f.shifted(ps, pe)
    unit = mx.granularity(f.start, f.end)
    s = get_settings()

    cur_t, prev_t = _totals(db, f), _totals(db, prev)
    timeline = _timeline(db, f, unit)
    sent, prev_sent = _sentiment(db, f), _sentiment(db, prev)
    nss, prev_nss = _nss(sent), _nss(prev_sent)

    brand = _brand(db, ctx, f)
    if brand is None:
        presence = PresenceOut(value=None, previous=None, available=False,
                               reason="choose_brand")
    else:
        scores, compared = _presence(db, f, brand.name)
        prev_scores, _ = _presence(db, prev, brand.name)
        value = scores.get(brand.name)
        presence = PresenceOut(
            value=value, previous=prev_scores.get(brand.name), available=value is not None,
            reason=None if value is not None else "sample_too_small", entity=brand.name,
            compared=compared)

    growth = mx.waterfall(af.breakdown(db, prev, "channel"), af.breakdown(db, f, "channel"))
    crises = db.scalars(select(CrisisEvent).where(
        CrisisEvent.tenant_id == ctx.tenant_id, CrisisEvent.started_at >= f.start,
        CrisisEvent.started_at < f.end,
        *([CrisisEvent.brand_id == f.brand_id] if f.brand_id else []))
        .order_by(CrisisEvent.started_at).limit(50)).all()
    notes = db.scalars(select(AnalyticsEvent).where(
        AnalyticsEvent.tenant_id == ctx.tenant_id, AnalyticsEvent.occurred_at >= f.start,
        AnalyticsEvent.occurred_at < f.end,
        *([(AnalyticsEvent.brand_id == f.brand_id) | AnalyticsEvent.brand_id.is_(None)]
          if f.brand_id else []))
        .order_by(AnalyticsEvent.occurred_at).limit(50)).all()

    coverage = round(cur_t["with_engagement"] / cur_t["volume"], 3) if cur_t["volume"] else None
    kpis = {
        "volume": _kpi(cur_t["volume"], prev_t["volume"],
                       series=[b.volume for b in timeline]),
        "engagement": _kpi(cur_t["engagement"], prev_t["engagement"], coverage=coverage,
                           series=[b.engagement for b in timeline]),
        "nss": _kpi(nss, prev_nss, available=nss is not None,
                    reason=None if nss is not None else "sample_too_small",
                    sample=mx.analysed(sent)),
        "presence": _kpi(presence.value, presence.previous, available=presence.available,
                         reason=presence.reason),
        "reach": (_kpi(cur_t["reach"], prev_t["reach"],
                       coverage=round(cur_t["with_reach"] / cur_t["volume"], 3),
                       series=[b.reach for b in timeline])
                  if cur_t["with_reach"] else
                  Kpi(value=None, previous=None, change=None, available=False,
                      reason="not_collected_yet")),
    }
    return Executive(
        period=PeriodOut(start=f.start, end=f.end, previous_start=ps, previous_end=pe,
                         granularity=unit, timezone=s.analytics_timezone),
        kpis=kpis, timeline=timeline,
        events=sorted([EventOut(t=c.started_at, kind="crisis", severity=c.severity,
                                status=c.status, id=c.id) for c in crises]
                      + [EventOut(t=n.occurred_at, kind="annotation", label=n.label, id=n.id)
                         for n in notes], key=lambda e: e.t),
        presence=presence,
        sentiment=SentimentOut(counts=sent, total=cur_t["volume"], analysed=mx.analysed(sent)),
        nss=NssOut(value=nss, previous=prev_nss, sample=mx.analysed(sent),
                   previous_sample=mx.analysed(prev_sent), min_sample=s.reputation_min_sample),
        growth=[Step(key=g.key, base=g.base, value=g.value, delta=g.delta) for g in growth])


# --- tab 2: sentiment & emotions -----------------------------------------------------------

MAIN = ("positive", "neutral", "negative")          # what the charts draw (product decision)
TOP_TOPICS = 8


class ChannelSentiment(BaseModel):
    channel: str
    positive: int
    neutral: int
    negative: int
    other: int                      # mixed, uncertain, not analysed: counted, not drawn


class SentimentBucket(BaseModel):
    t: datetime
    positive: int
    neutral: int
    negative: int


class Share(BaseModel):
    key: str
    count: int
    share: float | None             # of the analysed mentions


class SankeyNode(BaseModel):
    id: str                         # "channel:facebook", "topic:prix", "sentiment:negative"
    level: Literal["channel", "topic", "sentiment"]
    key: str
    value: int


class SankeyLink(BaseModel):
    source: str
    target: str
    value: int


class SentimentTab(BaseModel):
    period: PeriodOut
    total: int
    analysed: int                   # with a sentiment produced by the analysis
    others: dict[str, int]          # mixed, uncertain, unanalysed
    by_channel: list[ChannelSentiment]
    timeline: list[SentimentBucket]
    emotions: list[Share]
    intents: list[Share]
    sankey_nodes: list[SankeyNode]
    sankey_links: list[SankeyLink]
    topics_shown: int
    topics_total: int


@router.get("/sentiment", response_model=SentimentTab)
def sentiment_tab(ctx: AuthContext = Depends(require("mentions:read")),
                  db: Session = Depends(get_db), p: Params = Depends()) -> SentimentTab:
    f = _resolve(db, ctx, p)
    ps, pe = mx.previous_period(f.start, f.end)
    unit = mx.granularity(f.start, f.end)
    counts = _sentiment(db, f)
    total = sum(counts.values())
    analysed = sum(v for k, v in counts.items() if k != "unanalysed")

    chans: dict[str, dict[str, int]] = {}
    for ch, sent, n in af.cross(db, f, ["channel", "sentiment"]):
        row = chans.setdefault(ch, {"positive": 0, "neutral": 0, "negative": 0, "other": 0})
        row[sent if sent in MAIN else "other"] += int(n)
    by_channel = sorted((ChannelSentiment(channel=c, **v) for c, v in chans.items()),
                        key=lambda r: -(r.positive + r.neutral + r.negative + r.other))

    # sentiment over time, on the same zero-filled buckets as the executive timeline
    buckets = _timeline(db, f, unit)
    cells: dict[tuple, dict[str, int]] = {}
    dims = ["day", "hour", "sentiment"] if unit == "hour" else ["day", "sentiment"]
    for row in af.cross(db, f, dims):
        *key, sent, n = row
        if sent in MAIN:
            cells.setdefault(tuple(key), {}).setdefault(sent, 0)
            cells[tuple(key)][sent] += int(n)
    timeline = []
    for b in buckets:
        local = b.t
        key = (local.date(), local.hour) if unit == "hour" else (local.date(),)
        c = cells.get(key, {})
        timeline.append(SentimentBucket(t=b.t, **{k: c.get(k, 0) for k in MAIN}))

    def shares(dim: str) -> list[Share]:
        got = af.breakdown(db, f, dim)
        return sorted((Share(key=k, count=v, share=round(v / analysed, 4) if analysed else None)
                       for k, v in got.items() if k), key=lambda s: -s.count)

    # Sankey channel → topic → sentiment, on the most frequent topics
    topic_counts = af.breakdown(db, f, "topic")
    top = [k for k, _ in sorted(topic_counts.items(), key=lambda kv: -kv[1])[:TOP_TOPICS] if k]
    links: list[SankeyLink] = []
    nodes: dict[str, SankeyNode] = {}

    def node(level: str, key: str, n: int) -> str:
        nid = f"{level}:{key}"
        if nid in nodes:
            nodes[nid].value += n
        else:
            nodes[nid] = SankeyNode(id=nid, level=level, key=key, value=n)  # type: ignore[arg-type]
        return nid

    if top:
        g = af.AnalyticsFilters(**{**f.__dict__, "topics": tuple(top)})
        for ch, topic, n in af.cross(db, g, ["channel", "topic"]):
            if topic in top:
                links.append(SankeyLink(source=node("channel", ch, int(n)),
                                        target=f"topic:{topic}", value=int(n)))
        for topic, sent, n in af.cross(db, g, ["topic", "sentiment"]):
            if topic in top and sent in MAIN:
                links.append(SankeyLink(source=node("topic", topic, int(n)),
                                        target=node("sentiment", sent, int(n)), value=int(n)))
    return SentimentTab(
        period=PeriodOut(start=f.start, end=f.end, previous_start=ps, previous_end=pe,
                         granularity=unit, timezone=get_settings().analytics_timezone),
        total=total, analysed=analysed,
        others={k: counts[k] for k in ("mixed", "uncertain", "unanalysed")},
        by_channel=by_channel, timeline=timeline, emotions=shares("emotion"),
        intents=shares("intent"), sankey_nodes=list(nodes.values()), sankey_links=links,
        topics_shown=len(top), topics_total=len([k for k in topic_counts if k]))


# --- tab 3: competition ---------------------------------------------------------------------

RIVALS: tuple[af.EntityType, ...] = ("brand", "competitor")    # products apart: like for like


class EntityRow(BaseModel):
    entity: str
    is_brand: bool
    volume: int
    engagement: int
    sov_volume: float
    sov_engagement: float
    positive: int
    neutral: int
    negative: int
    other: int
    analysed: int
    nss: float | None                  # None under the minimum sample (KPIs, rankings)
    # Positioning matrix: placed with whatever was analysed (≥ 1); `analysed` tells how sure.
    matrix_nss: float | None = None


class SovBucket(BaseModel):
    t: datetime
    counts: dict[str, int]
    shares: dict[str, float]


class TopicCompared(BaseModel):
    topic: str
    counts: dict[str, int]
    shares: dict[str, float | None]     # of each entity's mentions


class CompetitionTab(BaseModel):
    period: PeriodOut
    available: bool
    reason: str | None = None
    brand: str | None = None
    entities: list[EntityRow] = []
    timeline: list[SovBucket] = []
    medians: dict[str, float | None] = {}
    topics: list[TopicCompared] = []


def _median(values: list[float]) -> float | None:
    v = sorted(values)
    if not v:
        return None
    mid = len(v) // 2
    return float(v[mid]) if len(v) % 2 else (v[mid - 1] + v[mid]) / 2


@router.get("/competition", response_model=CompetitionTab)
def competition_tab(ctx: AuthContext = Depends(require("mentions:read")),
                    db: Session = Depends(get_db), p: Params = Depends()) -> CompetitionTab:
    f0 = _resolve(db, ctx, p)
    f = af.AnalyticsFilters(**{**f0.__dict__, "entity_types": RIVALS})
    ps, pe = mx.previous_period(f.start, f.end)
    unit = mx.granularity(f.start, f.end)
    period = PeriodOut(start=f.start, end=f.end, previous_start=ps, previous_end=pe,
                       granularity=unit, timezone=get_settings().analytics_timezone)
    brand = _brand(db, ctx, f)
    if brand is None:
        return CompetitionTab(period=period, available=False, reason="choose_brand")
    sql, params = af.where(f)
    rows = db.execute(text(f"""
        SELECT m.entity_name AS e, bool_or(m.entity_type = 'brand') AS is_brand,
               count(*) AS volume, coalesce(sum({af.ENGAGEMENT}), 0) AS engagement
        {sql} GROUP BY 1"""), params).all()
    if not rows:
        return CompetitionTab(period=period, available=True, brand=brand.name)
    sent: dict[str, dict[str, int]] = {}
    for e, s, n in af.cross(db, f, ["entity", "sentiment"]):
        sent.setdefault(e, {})[s] = int(n)
    sov_v = mx.share_of_voice({r.e: int(r.volume) for r in rows})
    sov_e = mx.share_of_voice({r.e: int(r.engagement) for r in rows})
    m = get_settings().reputation_min_sample
    entities = []
    for r in rows:
        c = {k: sent.get(r.e, {}).get(k, 0) for k in SENTIMENTS}
        entities.append(EntityRow(
            entity=r.e, is_brand=bool(r.is_brand), volume=int(r.volume),
            engagement=int(r.engagement), sov_volume=sov_v[r.e], sov_engagement=sov_e[r.e],
            positive=c["positive"], neutral=c["neutral"], negative=c["negative"],
            other=c["mixed"] + c["uncertain"] + c["unanalysed"], analysed=mx.analysed(c),
            nss=mx.nss(c["positive"], c["negative"], mx.analysed(c), m),
            matrix_nss=mx.nss(c["positive"], c["negative"], mx.analysed(c), 1)))
    entities.sort(key=lambda x: (not x.is_brand, -x.volume))
    names = [x.entity for x in entities]

    buckets = _timeline(db, f, unit)
    cells: dict[tuple, dict[str, int]] = {}
    dims = ["day", "hour", "entity"] if unit == "hour" else ["day", "entity"]
    for row in af.cross(db, f, dims):
        *key, e, n = row
        cells.setdefault(tuple(key), {})[e] = int(n)
    timeline = []
    for b in buckets:
        key = (b.t.date(), b.t.hour) if unit == "hour" else (b.t.date(),)
        c = {e: cells.get(key, {}).get(e, 0) for e in names}
        timeline.append(SovBucket(t=b.t, counts=c, shares=mx.share_of_voice(c)))

    tc: dict[str, dict[str, int]] = {}
    for topic, e, n in af.cross(db, f, ["topic", "entity"]):
        if topic:
            tc.setdefault(topic, {})[e] = int(n)
    top = sorted(tc, key=lambda k: -sum(tc[k].values()))[:TOP_TOPICS]
    vol = {x.entity: x.volume for x in entities}
    topics = [TopicCompared(
        topic=k, counts={e: tc[k].get(e, 0) for e in names},
        shares={e: round(tc[k].get(e, 0) / vol[e], 4) if vol[e] else None for e in names})
        for k in top]
    placed = [x for x in entities if x.matrix_nss is not None]
    return CompetitionTab(
        period=period, available=True, brand=brand.name, entities=entities, timeline=timeline,
        medians={"volume": _median([float(x.volume) for x in placed]),
                 "nss": _median([x.matrix_nss for x in placed if x.matrix_nss is not None])},
        topics=topics)


# --- tab 4: crisis & real time --------------------------------------------------------------

VELOCITY_WINDOW = timedelta(hours=72)
BASELINE_DAYS = 7
TOP_DETRACTORS = 15


class VelocityPoint(BaseModel):
    t: datetime
    value: int
    mean: float
    upper: float
    anomalous: bool


class Detractor(BaseModel):
    source: str                 # the drill-down key
    label: str                  # account name or site
    channel: str
    negative: int
    total: int
    engagement: int
    url: str | None


class CrisisOut(BaseModel):
    id: uuid.UUID
    started_at: datetime
    last_detected_at: datetime
    resolved_at: datetime | None
    severity: str
    status: str
    peak_negative: int


class EmergingOut(BaseModel):
    day: date
    topic: str
    count: int
    expected: float


class CrisisTab(BaseModel):
    period: PeriodOut
    window_start: datetime
    window_end: datetime
    velocity: list[VelocityPoint]
    anomalies: int
    sigmas: float
    min_count: int
    detractors: list[Detractor]
    crises: list[CrisisOut]
    emerging: list[EmergingOut] = []
    # Found on the period itself (app/modules/analytics/watch.py).
    themes: list[watch.Theme] = []
    detected: list[watch.DetectedCrisis] = []


@router.get("/crisis", response_model=CrisisTab)
def crisis_tab(ctx: AuthContext = Depends(require("mentions:read")),
               db: Session = Depends(get_db), p: Params = Depends()) -> CrisisTab:
    f = _resolve(db, ctx, p)
    ps, pe = mx.previous_period(f.start, f.end)
    tz = ZoneInfo(get_settings().analytics_timezone)
    # Velocity: the last 72 h of the period, hour by hour, each hour against the same hour of
    # the 7 previous days (docs/analytics.md, hourly anomaly).
    end_local = f.end.astimezone(tz)
    we = (end_local.replace(minute=0, second=0, microsecond=0)
          + (timedelta(hours=1) if end_local.minute or end_local.second else timedelta()))
    start_local = f.start.astimezone(tz)
    first = (start_local.replace(minute=0, second=0, microsecond=0)
             + (timedelta(hours=1) if start_local.minute or start_local.second
                or start_local.microsecond else timedelta()))      # whole hours only
    ws = max(first, we - VELOCITY_WINDOW)
    hist = af.AnalyticsFilters(**{**f.__dict__, "start": ws - timedelta(days=BASELINE_DAYS),
                                  "end": we})
    sql, params = af.where(hist)
    got = {r.b: int(r.n) for r in db.execute(text(
        f"SELECT date_trunc('hour', {af.LOCAL}) AS b, count(*) AS n {sql} GROUP BY 1"), params)}
    velocity, anomalies = [], 0
    hour = ws.replace(tzinfo=None)
    while hour < we.replace(tzinfo=None):
        history = [got.get(hour - timedelta(days=i), 0) for i in range(1, BASELINE_DAYS + 1)]
        a = mx.hourly_anomaly(got.get(hour, 0), history)
        anomalies += a.anomalous
        velocity.append(VelocityPoint(t=hour.replace(tzinfo=tz), value=a.value, mean=a.mean,
                                      upper=a.upper, anomalous=a.anomalous))
        hour += timedelta(hours=1)

    sql, params = af.where(f)
    rows = db.execute(text(f"""
        SELECT {af.SOURCE} AS source, max(m.publisher) AS name, max(m.domain) AS domain,
               max({af.CHANNEL}) AS channel, max(m.author_url) AS url,
               count(*) FILTER (WHERE {af.SENTIMENT} = 'negative') AS negative,
               count(*) AS total, coalesce(sum({af.ENGAGEMENT}), 0) AS engagement
        {sql} GROUP BY 1
        HAVING count(*) FILTER (WHERE {af.SENTIMENT} = 'negative') > 0
        ORDER BY negative DESC, engagement DESC LIMIT {TOP_DETRACTORS}"""), params).all()
    detractors = [Detractor(
        source=r.source, channel=r.channel, negative=int(r.negative), total=int(r.total),
        engagement=int(r.engagement),
        label=(r.name or r.domain or r.source) if r.channel not in ("web", "rss")
        else (r.domain or r.source),
        url=r.url if r.channel not in ("web", "rss") else f"https://{r.domain}" if r.domain
        else None) for r in rows if r.source and r.source != "scanner.aynpulse"]
    themes, detected = watch.scan(db, f, _excluded_words(db, f), _merged_topics)
    crises = db.scalars(select(CrisisEvent).where(
        CrisisEvent.tenant_id == ctx.tenant_id, CrisisEvent.last_detected_at >= f.start,
        CrisisEvent.started_at < f.end,
        *([CrisisEvent.brand_id == f.brand_id] if f.brand_id else []))
        .order_by(CrisisEvent.started_at.desc()).limit(20)).all()
    return CrisisTab(
        period=PeriodOut(start=f.start, end=f.end, previous_start=ps, previous_end=pe,
                         granularity=mx.granularity(f.start, f.end),
                         timezone=get_settings().analytics_timezone),
        window_start=ws, window_end=we, velocity=velocity, anomalies=anomalies, sigmas=2.0,
        min_count=5, detractors=detractors,
        crises=[CrisisOut(id=c.id, started_at=c.started_at, last_detected_at=c.last_detected_at,
                          resolved_at=c.resolved_at, severity=c.severity, status=c.status,
                          peak_negative=c.peak_negative) for c in crises],
        emerging=[EmergingOut(day=e.day, topic=e.topic, count=e.count, expected=e.expected)
                  for e in _emerging(db, ctx.tenant_id, f)],
        themes=themes, detected=detected)


def _emerging(db: Session, tenant_id: uuid.UUID, f: af.AnalyticsFilters) -> list[TrendEvent]:
    """Topics detected as unusually frequent (trend detector) during the period."""
    tz = ZoneInfo(get_settings().analytics_timezone)
    q = select(TrendEvent).where(TrendEvent.tenant_id == tenant_id,
                                 TrendEvent.day >= f.start.astimezone(tz).date(),
                                 TrendEvent.day <= f.end.astimezone(tz).date())
    if f.brand_id:
        q = q.where(TrendEvent.brand_id == f.brand_id)
    return list(db.scalars(q.order_by(TrendEvent.day.desc(), TrendEvent.z.desc()).limit(20)))


# --- tab 5: influence, topics & audience ----------------------------------------------------

TOP_WORDS = 100            # word cloud (Talkwalker-like, 0.32.0)
TOP_CLOUD_TAGS = 60        # hashtag and emoji clouds, and each "Tendances" cloud
TREND_MIN = 2              # mentions in the period for a term to count as rising
TOP_TAGS = 10
TOP_SOURCES = 15
TOP_INFLUENCERS = 50
MIN_ALONE = 3                   # messages without any reaction before their author counts


class TopicCell(BaseModel):
    topic: str
    volume: int
    positive: int
    negative: int
    nss: float | None


class WordOut(BaseModel):
    word: str
    count: int
    positive: int
    negative: int
    neutral: int


class TrendTerm(WordOut):
    previous: int                    # mentions using it in the previous period of same length


class CloudTrends(BaseModel):
    """Word cloud, "Tendances" mode: terms used more than in the previous period."""
    comparable: bool                 # collection covers the previous period
    words: list[TrendTerm] = []
    hashtags: list[TrendTerm] = []
    emojis: list[TrendTerm] = []


class TagStat(BaseModel):
    key: str
    count: int
    avg_engagement: float | None


class HeatCell(BaseModel):
    weekday: int
    hour: int
    count: int


class SourceRow(BaseModel):
    source: str
    label: str
    channel: str
    volume: int
    engagement: int
    positive: int
    negative: int
    nss: float | None


class Influencer(BaseModel):
    """Someone who drives the discussion on social networks."""
    source: str
    label: str
    channel: str
    followers: int | None       # only some networks give it
    mentions: int
    engagement: int             # reactions, comments and shares their messages received
    rate: float | None          # average engagement per mention / followers
    sentiment: str              # dominant sentiment, "mixed" on a tie, or "none"


class AudienceTab(BaseModel):
    period: PeriodOut
    total: int
    topics: list[TopicCell]
    words: list[WordOut]
    hashtag_cloud: list[WordOut] = []     # word cloud tabs "Hashtags" and "Emojis"
    emoji_cloud: list[WordOut] = []
    trends: CloudTrends | None = None
    hashtags: list[TagStat]
    emojis: list[TagStat]
    heatmap: list[HeatCell]
    sources: list[SourceRow]
    influencers: list[Influencer]


def _excluded_words(db: Session, f: af.AnalyticsFilters) -> list[str]:
    """Stop words plus the names and spellings of the brands shown: a cloud of "Djezzy" says
    nothing."""
    from app.analytics.stopwords import STOPWORDS
    from app.db.models import BrandAlias, Competitor, Product
    names: set[str] = set()
    q = [select(Brand.name, func.array_agg(BrandAlias.alias))
         .outerjoin(BrandAlias, BrandAlias.brand_id == Brand.id)
         .where(Brand.tenant_id == f.tenant_id).group_by(Brand.id),
         select(Product.name, Product.aliases).where(Product.tenant_id == f.tenant_id),
         select(Competitor.name, Competitor.aliases).where(Competitor.tenant_id == f.tenant_id)]
    for stmt in q:
        for name, aliases in db.execute(stmt):
            for term in [name, *(a for a in (aliases or []) if a)]:
                names.update(w for w in str(term).lower().split() if w)
    return sorted(STOPWORDS | names)


# Not themes: the country itself (every mention is about Algeria).
_NOT_TOPICS = {"algerie", "algeria", "algerien", "algerienne", "algeriens", "algerian", "dz",
               "الجزاير", "جزاير", "الجزايري"}


def _merged_topics(rows, names: set[str]) -> dict[str, dict[str, int]]:
    """Topics as the AI wrote them, merged when they differ only by case or accents
    ("Algérie", "algerie"), shown under their most frequent spelling. The brands' own names
    and the country are dropped: they are what is watched, not themes."""
    from app.collection.text import normalize_for_match
    merged: dict[str, dict[str, int]] = {}
    spellings: dict[str, dict[str, int]] = {}
    for topic, sent, n in rows:
        if not topic:
            continue
        key = " ".join(re.sub(r"[\W_]+", " ", normalize_for_match(topic)).split())
        if not key or key in _NOT_TOPICS or key in names or topic.lower() in names:
            continue
        merged.setdefault(key, {}).setdefault(sent, 0)
        merged[key][sent] += int(n)
        spellings.setdefault(key, {}).setdefault(topic, 0)
        spellings[key][topic] += int(n)
    return {max(spellings[k].items(), key=lambda kv: kv[1])[0]: v for k, v in merged.items()}


def _label(name: str | None, domain: str | None, source: str, channel: str) -> str:
    if channel in ("web", "rss"):
        return domain or source
    if name:
        return name
    return source[5:] if source.startswith("name:") else (domain or source)


# Names that hide the person: they would add strangers together.
_NO_NAME = re.compile(r"anonym|مجهول|^\W*$"
                      r"|^(utilisateur|user|membre|member)( (facebook|youtube|tiktok))?$"
                      r"|^(facebook|youtube|tiktok) user$", re.IGNORECASE)
# The name Facebook gives to anonymous members of a group: "WarmBlueberry9058".
_NICKNAME = re.compile(r"[A-Z][a-z]+[A-Z][a-z]+\d{3,5}")
# What an official page adds to the name of its brand ("Djezzy Algérie", "Djezzy Officiel").
_OFFICIAL = {"algerie", "algeria", "dz", "officiel", "officielle", "official", "page",
             "الجزاير", "الرسميه", "الرسمية"}


def _own_names(db: Session, f: af.AnalyticsFilters) -> set[str]:
    """Names and spellings of the organisation's brands and products, normalised."""
    from app.collection.text import normalize_for_match
    from app.db.models import BrandAlias, Product
    names = [*db.scalars(select(Brand.name).where(Brand.tenant_id == f.tenant_id)),
             *db.scalars(select(BrandAlias.alias).join(Brand, Brand.id == BrandAlias.brand_id)
                         .where(Brand.tenant_id == f.tenant_id))]
    for name, aliases in db.execute(select(Product.name, Product.aliases).where(
            Product.tenant_id == f.tenant_id)):
        names += [name, *(aliases or [])]
    return {_bare(normalize_for_match(n)) for n in names if n} - {""}


def _bare(name: str) -> str:
    return " ".join(w for w in re.sub(r"[\W_]+", " ", name).split() if w not in _OFFICIAL)


def _drivers(db: Session, f: af.AnalyticsFilters) -> list[Influencer]:
    """Who drives the discussion: authors on social networks ranked by what their messages
    brought (reactions, comments, shares) plus the messages themselves. Followers are a detail:
    Facebook and YouTube do not give them. Messages nobody answered drive nothing, unless
    they keep coming (MIN_ALONE). The organisation's own pages, unnamed and anonymous authors
    are left out."""
    from app.collection.text import normalize_for_match
    sql, params = af.where(f)
    scan = "m.raw->'scanner'->>"
    rows = db.execute(text(f"""
        WITH base AS (
            SELECT m.id, m.parent_mention_id AS parent, {scan}'entry_id' AS entry,
                   {scan}'parent_entry_id' AS parent_entry, {af.SOURCE} AS source,
                   {af.CHANNEL} AS channel, m.publisher, m.author_followers,
                   {af.SENTIMENT} AS s,
                   coalesce({af.ENGAGEMENT}, coalesce(({scan}'reactions')::numeric, 0)
                     + coalesce(({scan}'comments')::numeric, 0)
                     + coalesce(({scan}'shares')::numeric, 0)) AS eng,
                   coalesce((m.engagement->>'comments')::numeric,
                            (m.engagement->>'replies')::numeric,
                            ({scan}'comments')::numeric, 0) AS said
            {sql}),
        answers AS (SELECT parent AS id, count(*) AS n FROM base WHERE parent IS NOT NULL
                    GROUP BY 1),
        scanned AS (SELECT parent_entry AS entry, count(*) AS n FROM base
                    WHERE parent_entry IS NOT NULL GROUP BY 1)
        SELECT b.source, b.channel, max(b.publisher) AS name,
               max(b.author_followers) AS followers, count(*) AS volume,
               -- comments read but not counted by the network are added
               sum(b.eng + greatest(0, coalesce(a.n, 0) + coalesce(c.n, 0) - b.said)) AS eng,
               count(*) FILTER (WHERE b.s = 'positive') AS pos,
               count(*) FILTER (WHERE b.s = 'neutral') AS neu,
               count(*) FILTER (WHERE b.s = 'negative') AS neg,
               count(*) FILTER (WHERE b.s = 'mixed') AS mixed
        FROM base b LEFT JOIN answers a ON a.id = b.id LEFT JOIN scanned c ON c.entry = b.entry
        WHERE b.channel NOT IN ('web', 'rss') AND b.source IS NOT NULL
          AND b.publisher IS NOT NULL
        GROUP BY 1, 2"""), params).all()  # noqa: S608
    own = _own_names(db, f)
    out: list[Influencer] = []
    for r in sorted(rows, key=lambda r: (-(int(r.eng) + int(r.volume)), -int(r.volume), r.name)):
        volume, engagement = int(r.volume), int(r.eng)
        if (not engagement and volume < MIN_ALONE) or _NO_NAME.search(r.name.strip()) \
                or (r.channel == "facebook" and _NICKNAME.fullmatch(r.name.strip())) \
                or _bare(normalize_for_match(r.name)) in own:
            continue
        counts = sorted((("positive", int(r.pos)), ("neutral", int(r.neu)),
                         ("negative", int(r.neg))), key=lambda c: -c[1])
        if not counts[0][1]:
            tone = "mixed" if r.mixed else "none"
        else:
            tone = "mixed" if counts[0][1] == counts[1][1] else counts[0][0]
        followers = int(r.followers) if r.followers else None
        out.append(Influencer(
            source=r.source, label=r.name, channel=r.channel,
            followers=followers, mentions=volume, engagement=engagement,
            rate=round(engagement / volume / followers, 5) if followers else None,
            sentiment=tone))
        if len(out) >= TOP_INFLUENCERS:
            break
    return out


@router.get("/audience", response_model=AudienceTab)
def audience_tab(ctx: AuthContext = Depends(require("mentions:read")),
                 db: Session = Depends(get_db), p: Params = Depends()) -> AudienceTab:
    f = _resolve(db, ctx, p)
    ps, pe = mx.previous_period(f.start, f.end)
    m = get_settings().reputation_min_sample
    sql, params = af.where(f)
    total = int(db.scalar(text(f"SELECT count(*) {sql}"), params) or 0)

    stop = _excluded_words(db, f)
    tc = _merged_topics(af.cross(db, f, ["topic", "sentiment"]), set(stop))
    topics = sorted((TopicCell(
        topic=k, volume=sum(v.values()), positive=v.get("positive", 0),
        negative=v.get("negative", 0),
        nss=mx.nss(v.get("positive", 0), v.get("negative", 0), mx.analysed(v), m))
        for k, v in tc.items()), key=lambda c: -c.volume)[:30]

    def cloud(col: str, top: int, stopped: bool) -> list[WordOut]:
        """Terms with the sentiment of the mentions that use them (one count per mention)."""
        cond = "WHERE k <> ALL(CAST(:stop AS text[]))" if stopped else ""
        return [WordOut(word=r.k, count=int(r.n), positive=int(r.pos), negative=int(r.neg),
                        neutral=int(r.neu)) for r in db.execute(text(f"""
            SELECT k, count(DISTINCT id) AS n,
                   count(DISTINCT id) FILTER (WHERE s = 'positive') AS pos,
                   count(DISTINCT id) FILTER (WHERE s = 'negative') AS neg,
                   count(DISTINCT id) FILTER (WHERE s = 'neutral') AS neu
            FROM (SELECT m.id AS id, unnest({col}) AS k, {af.SENTIMENT} AS s {sql}) x
            {cond}
            GROUP BY k ORDER BY n DESC, k LIMIT :top"""),  # noqa: S608
            {**params, "stop": stop, "top": top})]

    words = cloud(af.WORDS, TOP_WORDS, True)

    # "Tendances": terms used by at least TREND_MIN mentions and more than in the previous
    # period, ranked by the increase. Only when collection already covered that period.
    scope = [Mention.tenant_id == f.tenant_id]
    if f.brand_id:
        scope.append(Mention.brand_id == f.brand_id)
    first = db.scalar(select(func.min(Mention.collected_at)).where(*scope))
    comparable = first is not None and first <= ps
    sql_p, params_p = af.where(f.shifted(ps, pe))

    def rising(col: str, stopped: bool) -> list[TrendTerm]:
        if not comparable:
            return []
        cond = "WHERE k <> ALL(CAST(:stop AS text[]))" if stopped else ""
        now = db.execute(text(f"""
            SELECT k, count(DISTINCT id) AS n,
                   count(DISTINCT id) FILTER (WHERE s = 'positive') AS pos,
                   count(DISTINCT id) FILTER (WHERE s = 'negative') AS neg,
                   count(DISTINCT id) FILTER (WHERE s = 'neutral') AS neu
            FROM (SELECT m.id AS id, unnest({col}) AS k, {af.SENTIMENT} AS s {sql}) x
            {cond}
            GROUP BY k HAVING count(DISTINCT id) >= :min
            ORDER BY n DESC, k LIMIT 3000"""),  # noqa: S608
            {**params, "stop": stop, "min": TREND_MIN}).all()
        if not now:
            return []
        before = dict(db.execute(text(f"""
            SELECT k, count(DISTINCT id) FROM (SELECT m.id AS id, unnest({col}) AS k {sql_p}) x
            WHERE k = ANY(CAST(:keys AS text[])) GROUP BY k"""),  # noqa: S608
            {**params_p, "keys": [r.k for r in now]}).all())
        up = [TrendTerm(word=r.k, count=int(r.n), previous=int(before.get(r.k, 0)),
                        positive=int(r.pos), negative=int(r.neg), neutral=int(r.neu))
              for r in now if int(r.n) > int(before.get(r.k, 0))]
        up.sort(key=lambda t: (-(t.count - t.previous), -t.count, t.word))
        return up[:TOP_CLOUD_TAGS]

    trends = CloudTrends(comparable=comparable, words=rising(af.WORDS, True),
                         hashtags=rising("m.hashtags", False), emojis=rising("m.emojis", False))
    hashtag_cloud = cloud("m.hashtags", TOP_CLOUD_TAGS, False)
    emoji_cloud = cloud("m.emojis", TOP_CLOUD_TAGS, False)

    def tagstats(col: str) -> list[TagStat]:
        rows = db.execute(text(f"""
            SELECT k, count(*) AS n, avg(e) AS e
            FROM (SELECT unnest({col}) AS k, {af.ENGAGEMENT} AS e {sql}) x
            GROUP BY k ORDER BY n DESC, k LIMIT {TOP_TAGS}"""), params)  # noqa: S608
        return [TagStat(key=r.k, count=int(r.n),
                        avg_engagement=round(float(r.e), 1) if r.e is not None else None)
                for r in rows]

    heat = [HeatCell(weekday=int(w), hour=int(h), count=int(n))
            for w, h, n in af.cross(db, f, ["weekday", "hour"])]

    rows = db.execute(text(f"""
        SELECT {af.SOURCE} AS source, max(m.publisher) AS name, max(m.domain) AS domain,
               max({af.CHANNEL}) AS channel, count(*) AS volume,
               coalesce(sum({af.ENGAGEMENT}), 0) AS engagement,
               count(*) FILTER (WHERE {af.SENTIMENT} = 'positive') AS pos,
               count(*) FILTER (WHERE {af.SENTIMENT} = 'negative') AS neg,
               count(*) FILTER (WHERE {af.SENTIMENT} IN ('positive','negative','neutral','mixed'))
                 AS analysed
        {sql} GROUP BY 1"""), params).all()
    rows = [r for r in rows if r.source and r.source != "scanner.aynpulse"]
    sources = [SourceRow(
        source=r.source, label=_label(r.name, r.domain, r.source, r.channel), channel=r.channel,
        volume=int(r.volume), engagement=int(r.engagement), positive=int(r.pos),
        negative=int(r.neg), nss=mx.nss(int(r.pos), int(r.neg), int(r.analysed), m))
        for r in sorted(rows, key=lambda r: (-int(r.volume), -int(r.engagement)))[:TOP_SOURCES]]
    return AudienceTab(
        period=PeriodOut(start=f.start, end=f.end, previous_start=ps, previous_end=pe,
                         granularity=mx.granularity(f.start, f.end),
                         timezone=get_settings().analytics_timezone),
        total=total, topics=topics, words=words, hashtag_cloud=hashtag_cloud,
        emoji_cloud=emoji_cloud, trends=trends, hashtags=tagstats("m.hashtags"),
        emojis=tagstats("m.emojis"), heatmap=heat, sources=sources,
        influencers=_drivers(db, f))


# --- P9: geography and propagation ----------------------------------------------------------


class WilayaRow(BaseModel):
    code: str
    name_fr: str
    name_ar: str
    count: int
    positive: int
    negative: int
    nss: float | None


class Geography(BaseModel):
    period: PeriodOut
    total: int
    located: int                    # mentions naming at least one wilaya
    wilayas: list[WilayaRow]


@router.get("/geography", response_model=Geography)
def geography(ctx: AuthContext = Depends(require("mentions:read")),
              db: Session = Depends(get_db), p: Params = Depends()) -> Geography:
    f = _resolve(db, ctx, p)
    ps, pe = mx.previous_period(f.start, f.end)
    sql, params = af.where(f)
    total, located = db.execute(text(f"""
        SELECT count(*), count(*) FILTER (WHERE cardinality(m.wilayas) > 0) {sql}"""),
        params).one()
    cells: dict[str, dict[str, int]] = {}
    for code, sent, n in af.cross(db, f, ["wilaya", "sentiment"]):
        cells.setdefault(code, {}).setdefault(sent, 0)
        cells[code][sent] += int(n)
    names = {r.code: (r.name_fr, r.name_ar)
             for r in db.execute(text("SELECT code, name_fr, name_ar FROM wilayas"))}
    m = get_settings().reputation_min_sample
    rows = [WilayaRow(code=c, name_fr=names.get(c, (c, c))[0], name_ar=names.get(c, (c, c))[1],
                      count=sum(v.values()), positive=v.get("positive", 0),
                      negative=v.get("negative", 0),
                      nss=mx.nss(v.get("positive", 0), v.get("negative", 0), mx.analysed(v), m))
            for c, v in cells.items()]
    return Geography(
        period=PeriodOut(start=f.start, end=f.end, previous_start=ps, previous_end=pe,
                         granularity=mx.granularity(f.start, f.end),
                         timezone=get_settings().analytics_timezone),
        total=int(total), located=int(located),
        wilayas=sorted(rows, key=lambda r: (-r.count, r.code)))


MAX_NODES = 150


class Spread(BaseModel):
    source: str
    label: str
    channel: str
    published_at: datetime | None
    url: str


class Cascade(BaseModel):
    id: uuid.UUID                   # the original mention
    title: str
    url: str
    origin: Spread                  # "patient zero": the first to publish it
    reposts: list[Spread]
    hours_to_last: float | None     # spread duration


class Conversation(BaseModel):
    id: uuid.UUID
    excerpt: str
    url: str
    channel: str
    label: str
    comments: int


class Propagation(BaseModel):
    cascades: list[Cascade]
    conversations: list[Conversation]


@router.get("/propagation", response_model=Propagation)
def propagation(ctx: AuthContext = Depends(require("mentions:read")),
                db: Session = Depends(get_db), p: Params = Depends()) -> Propagation:
    """How stories spread: articles taken up by other sites (reposts of the same content,
    first publisher first) and the social posts that drew the most comments."""
    f = _resolve(db, ctx, p)
    sql, params = af.where(f)
    cols = (f"m.id, m.title, m.url, m.domain, m.publisher, {af.SOURCE} AS source, "
            f"{af.CHANNEL} AS channel, {af.TIME} AS at")
    origins = {r.id: r for r in db.execute(text(f"""
        SELECT {cols}, (SELECT count(*) FROM mentions d WHERE d.duplicate_of = m.id) AS n
        {sql} AND EXISTS (SELECT 1 FROM mentions d WHERE d.duplicate_of = m.id)
        ORDER BY n DESC, at LIMIT 10"""), params)}  # noqa: S608
    reposts: dict[uuid.UUID, list[Any]] = {}
    if origins:
        for r in db.execute(text(f"""
                SELECT m.duplicate_of AS origin, {cols} FROM mentions m
                LEFT JOIN mention_analysis a ON a.mention_id = m.id
                WHERE m.tenant_id = :tenant AND m.duplicate_of = ANY(CAST(:ids AS uuid[]))
                ORDER BY at LIMIT :cap"""),  # noqa: S608
                {"tenant": ctx.tenant_id, "ids": [str(i) for i in origins], "cap": MAX_NODES,
                 "tz": params["tz"]}):
            reposts.setdefault(r.origin, []).append(r)

    def spread(r: Any) -> Spread:
        lbl = (r.domain or r.source) if r.channel in ("web", "rss") else (
            r.publisher or (r.source[5:] if (r.source or "").startswith("name:") else
                            (r.domain or r.source or "")))
        return Spread(source=r.source or "", label=lbl or "", channel=r.channel,
                      published_at=r.at, url=r.url)

    cascades = []
    for oid, o in origins.items():
        rs = reposts.get(oid, [])
        # patient zero = the earliest publication among the original and its reposts
        everyone = sorted([o, *rs], key=lambda r: (r.at is None, r.at))
        first, others = everyone[0], everyone[1:]
        last = max((r.at for r in everyone if r.at), default=None)
        hours = round((last - first.at).total_seconds() / 3600, 1) if last and first.at else None
        cascades.append(Cascade(id=oid, title=o.title or "", url=o.url, origin=spread(first),
                                reposts=[spread(r) for r in others], hours_to_last=hours))
    conv = db.execute(text(f"""
        SELECT m.id, left(coalesce(nullif(m.title, ''), m.original_text), 160) AS excerpt, m.url,
               {af.CHANNEL} AS channel, m.publisher, m.domain, {af.SOURCE} AS source,
               (SELECT count(*) FROM mentions c WHERE c.parent_mention_id = m.id) AS n
        {sql} AND {af.CONTENT} = 'post'
          AND EXISTS (SELECT 1 FROM mentions c WHERE c.parent_mention_id = m.id)
        ORDER BY n DESC LIMIT 10"""), params)  # noqa: S608
    conversations = [Conversation(
        id=r.id, excerpt=r.excerpt or "", url=r.url, channel=r.channel,
        label=r.publisher or (r.domain if r.domain != "scanner.aynpulse" else "") or "",
        comments=int(r.n)) for r in conv]
    return Propagation(cascades=cascades, conversations=conversations)


class PressSource(BaseModel):
    label: str
    channel: str
    count: int


class PressReview(BaseModel):
    """Tab "Revue de presse": web articles and social-network posts (never comments)."""
    articles: int
    posts: int
    sentiment: dict[str, int]
    sources: list[PressSource]
    page: DrilldownPage


PRESS = ("article", "post")


@router.get("/press", response_model=PressReview)
def press_review(ctx: AuthContext = Depends(require("mentions:read")),
                 db: Session = Depends(get_db), p: Params = Depends(),
                 sort: Literal["recent", "engagement"] = "recent",
                 limit: int = Query(default=30, ge=1, le=200),
                 offset: int = Query(default=0, ge=0, le=10_000)) -> PressReview:
    from dataclasses import replace
    f = _resolve(db, ctx, p)
    # Articles and posts only; a content filter set on the page narrows it further.
    kinds = tuple(k for k in (f.contents or PRESS) if k in PRESS) or ("none",)
    f = replace(f, contents=kinds)
    by_kind = af.breakdown(db, f, "content")
    sentiment = {str(k): int(v) for k, v in af.breakdown(db, f, "sentiment").items() if k}
    sql, params = af.where(f)
    rows = db.execute(text(f"""
        SELECT {af.SOURCE} AS source, max(m.publisher) AS name, max(m.domain) AS domain,
               max({af.CHANNEL}) AS channel, count(*) AS n
        {sql} GROUP BY 1 ORDER BY n DESC LIMIT 12"""), params).all()  # noqa: S608
    sources = [PressSource(label=_label(r.name, r.domain, r.source, r.channel),
                           channel=r.channel, count=int(r.n))
               for r in rows if r.source and r.source != "scanner.aynpulse"][:10]
    page = _page(db, ctx, f, None, sort=sort, limit=limit, offset=offset)
    return PressReview(articles=int(by_kind.get("article", 0)), posts=int(by_kind.get("post", 0)),
                       sentiment=sentiment, sources=sources, page=page)


@router.get("/drilldown", response_model=DrilldownPage)
def drilldown(ctx: AuthContext = Depends(require("mentions:read")),
              db: Session = Depends(get_db), p: Params = Depends(),
              point: PointParams = Depends(),
              sort: Literal["recent", "engagement"] = "recent",
              limit: int = Query(default=25, ge=1, le=100),
              offset: int = Query(default=0, ge=0, le=10_000)) -> DrilldownPage:
    return _page(db, ctx, _resolve(db, ctx, p), point.value, sort=sort, limit=limit,
                 offset=offset)


def _page(db: Session, ctx: AuthContext, f: af.AnalyticsFilters, d: af.Drilldown | None, *,
          sort: Literal["recent", "engagement"], limit: int, offset: int) -> DrilldownPage:
    """A page of mentions as the client sees them (drill-down, press review)."""
    total = af.count(db, f, d)
    ids = af.mention_ids(db, f, d, sort=sort, limit=limit, offset=offset)
    rows = {m.id: (m, bn, a) for m, bn, a in db.execute(
        select(Mention, Brand.name, MentionAnalysis)
        .join(Brand, Brand.id == Mention.brand_id)
        .outerjoin(MentionAnalysis, MentionAnalysis.mention_id == Mention.id)
        .where(Mention.tenant_id == ctx.tenant_id, Mention.id.in_(ids)))}
    tags: dict[uuid.UUID, list[dict[str, str]]] = {}
    for mid, tid, name, color in () if not in_team(db, ctx) else db.execute(
            select(MentionTagLink.mention_id, MentionTag.id, MentionTag.name, MentionTag.color)
            .join(MentionTag, MentionTag.id == MentionTagLink.tag_id)
            .where(MentionTagLink.mention_id.in_(ids)).order_by(MentionTag.name)):
        tags.setdefault(mid, []).append({"id": str(tid), "name": name, "color": color})
    items = []
    for i in ids:
        if i in rows:
            out = _out(*rows[i])
            out.tags = tags.get(i, [])
            items.append(out)
    return DrilldownPage(total=total, limit=limit, offset=offset, items=items)
