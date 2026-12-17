"""Crisis & real time: emerging themes and crises found on the period shown (docs/analytics.md).

The background detector (`app.alerts.engine`) only tests "today" against the usual level: it
misses a crisis that already lasts (criticism of a product for weeks has a high "usual"
level), a period that was collected late, and the subjects people talk about in their own
words ("huile") rather than the AI's topics. So the tab also scans the period itself, with the
page's filters:

- subjects: the AI's topics, the products, and the most frequent words of the mentions;
- emerging theme: a subject that is new or grows by half against the previous period of the
  same length (≥ 5 mentions), or that draws mostly criticism (≥ 5 negative, ≥ 50 %);
- crisis, "spike": days of the period on which negative mentions surge far above the 28 days
  before them and dominate the conversation (`assess_crisis`, the detector's own test, run on
  every day of the period); consecutive days make one episode;
- crisis, "sustained": a subject with ≥ 10 negative mentions, ≥ 50 % negative, that carries at
  least 15 % of the period's criticism (the oil of a food brand under fire).

Every item carries its drill-down. Nothing is stored: the numbers are those of the page.
"""

from dataclasses import replace
from datetime import date, timedelta
from typing import Any, Literal

from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.analytics import filters as af
from app.analytics import metrics as mx
from app.analytics.stats import assess_crisis

MIN_THEME = 5
TOP_WORDS = 40
BASELINE_DAYS = 28
Severity = Literal["MEDIUM", "HIGH", "CRITICAL"]
_RANK = {"MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}


class Theme(BaseModel):
    label: str
    kind: Literal["topic", "product", "word"]
    status: Literal["new", "rising", "critical"]
    count: int
    previous: int
    negative: int
    negative_share: int                # %
    drill: dict[str, Any]


class DetectedCrisis(BaseModel):
    kind: Literal["spike", "sustained"]
    subject: str | None                # sustained: the subject under fire
    severity: Severity
    started: date
    ended: date
    negative: int
    negative_share: int                # % of the subject's (or the day's) mentions
    sources: int
    threats: int                       # boycott / escalation intents
    drill: dict[str, Any]


def _subjects(db: Session, f: af.AnalyticsFilters, stop: list[str],
              topics_merged: dict[str, dict[str, int]]) -> dict[tuple[str, str], dict]:
    """(kind, label) → counts by sentiment, for topics, products and frequent words."""
    out: dict[tuple[str, str], dict] = {}
    for label, c in topics_merged.items():
        out[("topic", label)] = dict(c)
    pf = replace(f, entity_types=("product",))
    for e, s, n in af.cross(db, pf, ["entity", "sentiment"]):
        if e:
            out.setdefault(("product", e), {}).setdefault(s, 0)
            out[("product", e)][s] += int(n)
    sql, params = af.where(f)
    for r in db.execute(text(f"""
            SELECT k, s, count(*) AS n
            FROM (SELECT unnest({af.WORDS}) AS k, {af.SENTIMENT} AS s {sql}) x
            WHERE k <> ALL(CAST(:stop AS text[])) AND length(k) >= 3
              AND k IN (SELECT k FROM (SELECT unnest({af.WORDS}) AS k {sql}) y
                        WHERE k <> ALL(CAST(:stop AS text[]))
                        GROUP BY k ORDER BY count(*) DESC LIMIT :top)
            GROUP BY k, s"""), {**params, "stop": stop, "top": TOP_WORDS}):  # noqa: S608
        out.setdefault(("word", r.k), {}).setdefault(r.s, 0)
        out[("word", r.k)][r.s] += int(r.n)
    return out


KIND_ORDER = {"product": 0, "topic": 1, "word": 2}   # the clearest name first


def _dd(kind: str, label: str, negative: bool = False) -> af.Drilldown:
    d = af.Drilldown(entity=label, entity_type="product") if kind == "product" \
        else af.Drilldown.of(kind, label)
    return replace(d, sentiments=("negative",)) if negative else d


def _ids(db: Session, f: af.AnalyticsFilters, kind: str, label: str,
         negative: bool) -> set[str]:
    sql, params = af.where(f, _dd(kind, label, negative))
    return {str(r[0]) for r in db.execute(text(f"SELECT m.id {sql} LIMIT 500"), params)}


def _distinct(db: Session, f: af.AnalyticsFilters, items: list, key, limit: int):  # noqa: ANN001,ANN201
    """Keep items whose mentions are not mostly those of an item already kept: "huile",
    "elio" and "introuvable" in the same posts are one subject."""
    kept, sets = [], []
    for it in items:
        kind, label, negative = key(it)
        ids = _ids(db, f, kind, label, negative)
        if ids and any(len(ids & o) >= 0.6 * min(len(ids), len(o)) for o in sets):
            continue
        kept.append(it)
        sets.append(ids)
        if len(kept) == limit:
            break
    return kept


def _drill(kind: str, label: str, **extra: Any) -> dict[str, Any]:
    if kind == "product":
        return {"entity": label, "entity_type": "product", **extra}
    return {kind: label, **extra}


def themes(now: dict, before: dict) -> list[Theme]:
    """Candidate themes, most important first (`scan` keeps the distinct ones)."""
    out: list[Theme] = []
    for (kind, label), c in now.items():
        n, neg = sum(c.values()), c.get("negative", 0)
        prev = sum(before.get((kind, label), {}).values())
        drawn = sum(c.get(k, 0) for k in ("positive", "neutral", "negative", "mixed"))
        share = neg / drawn if drawn else 0.0
        if n < MIN_THEME:
            continue
        status: str | None = None
        if neg >= MIN_THEME and share >= 0.5:
            status = "critical"
        elif prev == 0 and before:          # nothing to compare with: nothing is "new"
            status = "new"
        elif prev and n - prev >= 3 and (n - prev) / prev >= 0.5:
            status = "rising"
        if status:
            out.append(Theme(label=label, kind=kind, status=status, count=n, previous=prev,
                             negative=neg, negative_share=round(100 * share),
                             drill=_drill(kind, label,
                                          **({"sentiment": "negative"}
                                             if status == "critical" else {}))))
    order = {"critical": 0, "rising": 1, "new": 2}
    out.sort(key=lambda t: (order[t.status], -t.negative if t.status == "critical"
                            else -(t.count - t.previous), KIND_ORDER[t.kind]))
    return out


def _severity(negative: int, sources: int, threats: int) -> Severity:
    if (negative >= 50 and sources >= 10) or threats >= 5:
        return "CRITICAL"
    if negative >= 25 or sources >= 5 or threats >= 2:
        return "HIGH"
    return "MEDIUM"


def sustained(db: Session, f: af.AnalyticsFilters, now: dict) -> list[DetectedCrisis]:
    all_neg = af.breakdown(db, f, "sentiment").get("negative", 0)
    if not all_neg:
        return []
    cands = []
    for (kind, label), c in now.items():
        neg = c.get("negative", 0)
        drawn = sum(c.get(k, 0) for k in ("positive", "neutral", "negative", "mixed"))
        if neg >= 10 and drawn and neg / drawn >= 0.5 and neg / all_neg >= 0.15:
            cands.append((neg, kind, label, round(100 * neg / drawn)))
    out: list[DetectedCrisis] = []
    cands.sort(key=lambda c: (-c[0], KIND_ORDER[c[1]]))
    for neg, kind, label, share in _distinct(db, f, cands[:15], lambda c: (c[1], c[2], True),
                                             3):
        sql, params = af.where(f, _dd(kind, label, True))
        r = db.execute(text(f"""
            SELECT count(DISTINCT {af.SOURCE}) AS sources,
                   count(*) FILTER (WHERE {af.INTENTS} && ARRAY['boycott_intent',
                                    'escalation_threat']::text[]) AS threats,
                   min({af.LOCAL})::date AS first, max({af.LOCAL})::date AS last
            {sql}"""), params).one()
        out.append(DetectedCrisis(
            kind="sustained", subject=label, severity=_severity(neg, int(r.sources),
                                                                int(r.threats)),
            started=r.first or f.start.date(), ended=r.last or f.end.date(), negative=neg,
            negative_share=share, sources=int(r.sources), threats=int(r.threats),
            drill=_drill(kind, label, sentiment="negative")))
    return out


def spikes(db: Session, f: af.AnalyticsFilters) -> list[DetectedCrisis]:
    """`assess_crisis` on every day of the period, each against the 28 days before it."""
    hist = replace(f, start=f.start - timedelta(days=BASELINE_DAYS))
    sql, params = af.where(hist)
    rows = db.execute(text(f"""
        SELECT ({af.LOCAL})::date AS day, count(*) AS total,
               count(*) FILTER (WHERE {af.SENTIMENT} = 'negative') AS negative,
               count(DISTINCT {af.SOURCE}) FILTER (WHERE {af.SENTIMENT} = 'negative')
                 AS sources,
               count(*) FILTER (WHERE {af.SENTIMENT} = 'negative' AND {af.INTENTS}
                 && ARRAY['boycott_intent', 'escalation_threat']::text[]) AS threats
        {sql} GROUP BY 1"""), params).all()
    by_day = {r.day: r for r in rows}
    tz_start = f.start.astimezone(_tz()).date()
    tz_end = f.end.astimezone(_tz()).date()
    first = tz_start - timedelta(days=BASELINE_DAYS)
    days = [first + timedelta(days=i) for i in range((tz_end - first).days + 1)]
    neg = [int(by_day[d].negative) if d in by_day else 0 for d in days]
    hits: list[tuple[date, Severity, int, int, int, int]] = []
    for i, d in enumerate(days):
        if d < tz_start or d not in by_day:
            continue
        r = by_day[d]
        a = assess_crisis(neg[max(0, i - BASELINE_DAYS):i + 1], int(r.total),
                          domains=int(r.sources),
                          escalation_share=(int(r.threats) / int(r.negative))
                          if r.negative else 0.0)
        if a:
            hits.append((d, a.severity, int(r.negative), round(100 * a.negative_share),
                         int(r.sources), int(r.threats)))
    out: list[DetectedCrisis] = []
    for d, sev, n, share, src, thr in hits:
        last = out[-1] if out else None
        if last and (d - last.ended).days <= 1:
            last.ended = d
            last.negative += n
            last.sources = max(last.sources, src)
            last.threats += thr
            last.negative_share = max(last.negative_share, share)
            if _RANK[sev] > _RANK[last.severity]:
                last.severity = sev
            continue
        out.append(DetectedCrisis(kind="spike", subject=None, severity=sev, started=d, ended=d,
                                  negative=n, negative_share=share, sources=src, threats=thr,
                                  drill={"sentiment": "negative", "day": d.isoformat()}))
    return sorted(out, key=lambda c: c.started, reverse=True)[:5]


def _tz():  # noqa: ANN202
    from zoneinfo import ZoneInfo

    from app.core.config import get_settings
    return ZoneInfo(get_settings().analytics_timezone)


def scan(db: Session, f: af.AnalyticsFilters, stop: list[str],
         merged_topics: Any) -> tuple[list[Theme], list[DetectedCrisis]]:
    ps, pe = mx.previous_period(f.start, f.end)
    g = f.shifted(ps, pe)
    names = set(stop)
    now = _subjects(db, f, stop, merged_topics(af.cross(db, f, ["topic", "sentiment"]), names))
    before = _subjects(db, g, stop, merged_topics(af.cross(db, g, ["topic", "sentiment"]),
                                                  names))
    found = _distinct(db, f, themes(now, before)[:30],
                      lambda t: (t.kind, t.label, t.status == "critical"), 10)
    return found, sustained(db, f, now) + spikes(db, f)
