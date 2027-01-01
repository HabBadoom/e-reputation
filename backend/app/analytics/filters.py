"""One filter layer for the Reporting & Analytics module (docs/analytics.md).

Every chart, every drill-down list and every export builds its SQL `WHERE` here, so a point
in a chart and the drill-down opened from it count exactly the same mentions.

- `AnalyticsFilters`: the global filters of the page (period, brand, entities, channels…).
- `Drilldown`: the extra filter carried by a clicked point (a channel, a day, an hour…),
  always combined with the global filters (AND).
- Dimensions (`DIMENSIONS`): the SQL expression of each breakdown key, the same expression
  the drill-down uses to filter on that key.

Shared counting rules (docs/REPUTATION_METHODOLOGY.md): reposts (`duplicate_of`) count once,
mentions judged not about the target are excluded (human correction first), the effective
sentiment is the correction if any, a mention's time is its publication time, else its
collection time. Raw SQL with bound parameters only; RLS applies on top of the explicit
tenant filter. Collection providers never appear: channels are what the client recognises.
"""

import uuid
from dataclasses import dataclass, fields
from datetime import date, datetime
from typing import Any, Literal

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.analytics import demand as _demand
from app.collection.networks import sql_network
from app.core.config import get_settings

SOCIAL_METHODS = ("scanner", "third_party_provider", "platform_api")
_SOCIAL = "m.collection_method IN ('scanner','third_party_provider','platform_api')"

TIME = "coalesce(m.published_at, m.collected_at)"
LOCAL = f"timezone(:tz, {TIME})"
# Social networks by name (Scanner deliveries carry theirs in their provenance), web
# articles as "web", feed items as "rss". Never a provider name. A page of a network found by
# the web search counts for its network.
NETWORK = sql_network("m.domain")
CHANNEL = (f"CASE WHEN {_SOCIAL} THEN coalesce(m.platform, m.raw->'scanner'->>'platform',"
           f" 'social') WHEN {NETWORK} IS NOT NULL THEN {NETWORK}"
           " WHEN m.connector = 'rss' THEN 'rss' ELSE 'web' END")
SENTIMENT = ("CASE WHEN a.status IS DISTINCT FROM 'done' THEN 'unanalysed' "
             "ELSE lower(coalesce(a.corrected_sentiment, a.sentiment, 'unanalysed')) END")
LANGUAGE = "coalesce(a.language, a.heuristic_language, m.language, 'unknown')"
# Comments and replies (YouTube, TikTok, Facebook…) are comments, whatever their source;
# Scanner deliveries say so in raw.scanner.kind (before 0036 they had no content_type).
CONTENT = ("CASE WHEN m.content_type IN ('comment', 'reply') OR m.parent_mention_id IS NOT NULL"
           " OR m.raw -> 'scanner' ->> 'kind' IN ('comment', 'reply') THEN 'comment'"
           f" WHEN {_SOCIAL} OR {NETWORK} IS NOT NULL THEN 'post' ELSE 'article' END")
# Name of the author or page. The web search writes it after the network's ("Facebook · Page"),
# or gives the network alone, which is nobody's name.
NAME = (f"CASE WHEN {_SOCIAL} OR {NETWORK} IS NULL THEN m.publisher ELSE nullif(trim("
        r"regexp_replace(m.publisher, '^(facebook|youtube|tiktok|instagram|linkedin|reddit|x"
        r"|twitter)([.]com)?(\s*[·•|]\s*|\s*$)', '', 'i')), '') END")
# Who published: the account on social networks, the site on the web.
# Scanner deliveries carry no site of their own (an internal host): their author's name stands
# in, and the internal host never appears.
SOURCE = (f"CASE WHEN {_SOCIAL} THEN coalesce(m.author_external_id, m.author_url, "
          "'name:' || m.publisher, nullif(m.domain, 'scanner.aynpulse'))"
          f" WHEN {NETWORK} IS NOT NULL THEN coalesce(m.author_external_id, m.author_url,"
          f" 'name:' || {NAME}, m.domain) ELSE m.domain END")
INTENTS = "coalesce(a.corrected_intents, a.intents, '{}')"
# A mention counts unless it was set aside (relevance.py: not the brand, or from abroad) or
# judged not about the target. A human decision wins both ways.
VISIBLE = ("(m.relevance = 'ok' OR a.corrected_about_target = 'yes')"
           " AND coalesce(a.corrected_about_target, a.about_target, 'yes') <> 'no'")
# Where a mention is from (relevance.py): dz, foreign or unknown.
ZONE = "m.geo"


def _n(key: str) -> str:
    return f"(m.engagement->>'{key}')::numeric"


# Engagement as metrics.engagement() counts it: reactions (or likes, or score) + comments (or
# replies) + shares; NULL when the source reports none of them (unknown, not zero).
ENGAGEMENT = (
    "CASE WHEN m.engagement ?| array['reactions','likes','score','comments','replies','shares']"
    f" THEN (coalesce({_n('reactions')}, {_n('likes')}, {_n('score')}, 0)"
    f" + coalesce({_n('comments')}, {_n('replies')}, 0) + coalesce({_n('shares')}, 0))::bigint"
    " END")
VIEWS = _n("views")
# Estimated reach (0024): views when the source reports them, else the author's followers.
REACH = f"coalesce({VIEWS}, m.author_followers::numeric)::bigint"
TAGS = "ARRAY(SELECT l.tag_id::text FROM mention_tag_links l WHERE l.mention_id = m.id)"
# Words of a mention (title + text), lower-cased, once each: letters of any script (Arabic
# letters and diacritics included), 3 characters or more, numbers alone dropped. Used by the
# word cloud and its drill-down, so both split the text the same way.
# Words of the text. Scanner titles are made up ("Commentaire de <name>"), so they are left
# out, and so are the words of the author's or page's name: a cloud of first names says
# nothing and shows people's names.
WORDS = (r"ARRAY(SELECT DISTINCT w FROM regexp_split_to_table(lower("
         r"CASE WHEN m.collection_method = 'scanner' THEN '' ELSE coalesce(m.title, '') END"
         r" || ' ' || coalesce(m.original_text, '')), '[^[:alnum:]_ء-ٟٮ-ۓ]+') AS w "
         r"WHERE length(w) >= 3 AND w !~ '^[0-9_]+$' AND w <> ALL(regexp_split_to_array("
         r"lower(coalesce(m.publisher, '')), '[^[:alnum:]_ء-ٟٮ-ۓ]+')))")

# Signals of demand (app/analytics/demand.py): intents + a lexicon on comments, when read.
DEMAND = _demand.sql(CONTENT, INTENTS)

Dimension = Literal["channel", "sentiment", "language", "entity", "entity_type", "content",
                    "source", "day", "hour", "weekday", "emotion", "topic", "intent",
                    "hashtag", "emoji", "tag", "word", "wilaya", "zone", "demand"]
# key → (SQL expression, is an array)
DIMENSIONS: dict[str, tuple[str, bool]] = {
    "channel": (CHANNEL, False),
    "sentiment": (SENTIMENT, False),
    "language": (LANGUAGE, False),
    "entity": ("m.entity_name", False),
    "entity_type": ("m.entity_type", False),
    "content": (CONTENT, False),
    "source": (SOURCE, False),
    "day": (f"({LOCAL})::date", False),
    "hour": (f"extract(hour FROM {LOCAL})::int", False),
    "weekday": (f"extract(isodow FROM {LOCAL})::int", False),     # 1 = Monday … 7 = Sunday
    "emotion": ("coalesce(a.emotions, '{}')", True),
    "topic": ("coalesce(a.topics, '{}')", True),
    "intent": (INTENTS, True),
    "hashtag": ("m.hashtags", True),
    "emoji": ("m.emojis", True),
    "tag": (TAGS, True),                 # tag ids (as text)
    "word": (WORDS, True),
    "wilaya": ("m.wilayas", True),       # codes "01"…"69" of the wilayas named in the text
    "zone": (ZONE, False),               # dz | foreign | unknown (relevance.py)
    "demand": (DEMAND, True),            # price, availability… (demand.py)
}

EntityType = Literal["brand", "product", "competitor"]
OWN: tuple[EntityType, ...] = ("brand", "product")


@dataclass(frozen=True)
class AnalyticsFilters:
    tenant_id: uuid.UUID
    start: datetime                      # inclusive, timezone-aware
    end: datetime                        # exclusive
    brand_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    entity_types: tuple[EntityType, ...] = OWN       # competitors only when asked
    entities: tuple[str, ...] = ()
    channels: tuple[str, ...] = ()
    sentiments: tuple[str, ...] = ()
    languages: tuple[str, ...] = ()
    contents: tuple[str, ...] = ()
    emotions: tuple[str, ...] = ()
    topics: tuple[str, ...] = ()
    intents: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()           # tag ids
    zones: tuple[str, ...] = ()          # dz | unknown | foreign

    def __post_init__(self) -> None:
        if self.start.tzinfo is None or self.end.tzinfo is None:
            raise ValueError("start and end must be timezone-aware")
        if self.end <= self.start:
            raise ValueError("end must be after start")

    def shifted(self, start: datetime, end: datetime) -> "AnalyticsFilters":
        """Same filters on another period (e.g. the previous one, for N-1)."""
        values = {f.name: getattr(self, f.name) for f in fields(self)}
        return AnalyticsFilters(**{**values, "start": start, "end": end})


@dataclass(frozen=True)
class Drilldown:
    """The filter carried by a clicked point. Empty fields filter nothing."""
    channels: tuple[str, ...] = ()
    sentiments: tuple[str, ...] = ()
    languages: tuple[str, ...] = ()
    contents: tuple[str, ...] = ()
    emotions: tuple[str, ...] = ()
    topics: tuple[str, ...] = ()
    intents: tuple[str, ...] = ()
    hashtags: tuple[str, ...] = ()
    emojis: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()
    words: tuple[str, ...] = ()
    wilayas: tuple[str, ...] = ()
    zones: tuple[str, ...] = ()
    demands: tuple[str, ...] = ()
    entity: str | None = None
    entity_type: str | None = None
    source: str | None = None
    day: date | None = None
    hour: int | None = None
    weekday: int | None = None

    @classmethod
    def of(cls, dimension: str, key: Any) -> "Drilldown":
        """The drill-down of one breakdown key: `Drilldown.of("channel", "tiktok")`."""
        plural = {"channel": "channels", "sentiment": "sentiments", "language": "languages",
                  "content": "contents", "emotion": "emotions", "topic": "topics",
                  "intent": "intents", "hashtag": "hashtags", "emoji": "emojis", "tag": "tags",
                  "word": "words", "wilaya": "wilayas",
                  "zone": "zones", "demand": "demands"}
        if dimension in plural:
            return cls(**{plural[dimension]: (key,)})
        if dimension in ("entity", "entity_type", "source", "day", "hour", "weekday"):
            return cls(**{dimension: key})
        raise ValueError(f"unknown dimension {dimension!r}")


def _in(expr: str, name: str, values: tuple[str, ...], is_array: bool,
        where: list[str], params: dict[str, Any]) -> None:
    if not values:
        return
    params[name] = list(values)
    where.append(f"{expr} && CAST(:{name} AS text[])" if is_array
                 else f"{expr} = ANY(CAST(:{name} AS text[]))")


def where(f: AnalyticsFilters, d: Drilldown | None = None) -> tuple[str, dict[str, Any]]:
    """`FROM … WHERE …` for mentions (alias m) joined to their analysis (alias a)."""
    params: dict[str, Any] = {
        "tenant": f.tenant_id, "start": f.start, "end": f.end,
        "tz": get_settings().analytics_timezone, "etypes": list(f.entity_types),
    }
    w = [
        "m.tenant_id = :tenant",
        "m.duplicate_of IS NULL",
        VISIBLE,
        f"{TIME} >= :start", f"{TIME} < :end",
        "m.entity_type = ANY(CAST(:etypes AS text[]))",
    ]
    if f.brand_id:
        params["brand"] = f.brand_id
        w.append("m.brand_id = :brand")
    if f.project_id:
        params["project"] = f.project_id
        w.append("m.project_id = :project")
    _in("m.entity_name", "entities", f.entities, False, w, params)
    for key, values in (("channel", f.channels), ("sentiment", f.sentiments),
                        ("language", f.languages), ("content", f.contents),
                        ("emotion", f.emotions), ("topic", f.topics), ("intent", f.intents),
                        ("tag", f.tags), ("zone", f.zones)):
        expr, arr = DIMENSIONS[key]
        _in(expr, f"f_{key}", values, arr, w, params)
    if d:
        for key, values in (("channel", d.channels), ("sentiment", d.sentiments),
                            ("language", d.languages), ("content", d.contents),
                            ("emotion", d.emotions), ("topic", d.topics),
                            ("intent", d.intents), ("hashtag", d.hashtags),
                            ("emoji", d.emojis), ("tag", d.tags), ("word", d.words),
                            ("wilaya", d.wilayas), ("zone", d.zones),
                            ("demand", d.demands)):
            expr, arr = DIMENSIONS[key]
            _in(expr, f"d_{key}", values, arr, w, params)
        for key in ("entity", "entity_type", "source", "day", "hour", "weekday"):
            value = getattr(d, key)
            if value is not None:
                params[f"d_{key}"] = value
                w.append(f"{DIMENSIONS[key][0]} = :d_{key}")
    sql = ("FROM mentions m LEFT JOIN mention_analysis a ON a.mention_id = m.id "
           "WHERE " + " AND ".join(w))
    return sql, params


def count(db: Session, f: AnalyticsFilters, d: Drilldown | None = None) -> int:
    """Number of mentions matching the global filters and the drill-down."""
    sql, params = where(f, d)
    return int(db.scalar(text(f"SELECT count(*) {sql}"), params) or 0)


def breakdown(db: Session, f: AnalyticsFilters, dimension: str,
              d: Drilldown | None = None) -> dict[Any, int]:
    """Mentions per key of one dimension. For list dimensions (emotion, topic, intent) a
    mention counts once under each of its values, exactly like `Drilldown.of` filters."""
    expr, is_array = DIMENSIONS[dimension]
    sql, params = where(f, d)
    key = f"unnest({expr})" if is_array else expr
    rows = db.execute(text(f"SELECT {key} AS k, count(*) AS n {sql} GROUP BY 1"), params)
    return {r.k: int(r.n) for r in rows}


def cross(db: Session, f: AnalyticsFilters, dims: list[str],
          d: Drilldown | None = None) -> list[tuple[Any, ...]]:
    """Mentions per combination of several dimensions: rows (key1, key2, …, count). List
    dimensions are unnested, as in `breakdown`, so each cell drills down to its count."""
    sql, params = where(f, d)
    keys = []
    for i, dim in enumerate(dims):
        expr, is_array = DIMENSIONS[dim]
        keys.append(f"{'unnest(' + expr + ')' if is_array else expr} AS k{i}")
    if sum(DIMENSIONS[x][1] for x in dims) > 1:
        raise ValueError("at most one list dimension per cross-tab")
    group = ", ".join(str(i + 1) for i in range(len(dims)))
    rows = db.execute(text(f"SELECT {', '.join(keys)}, count(*) AS n {sql} GROUP BY {group}"),
                      params)
    return [tuple(r) for r in rows]


def mention_ids(db: Session, f: AnalyticsFilters, d: Drilldown | None = None, *,
                sort: Literal["recent", "engagement"] = "recent", limit: int = 25,
                offset: int = 0) -> list[uuid.UUID]:
    """The drill-down page: ids of the matching mentions, newest (or most engaging) first.
    The caller loads them and shows them through `client_view`."""
    sql, params = where(f, d)
    order = f"coalesce({ENGAGEMENT}, 0) DESC, {TIME} DESC" if sort == "engagement" \
        else f"{TIME} DESC"
    params.update(limit=limit, offset=offset)
    rows = db.execute(text(f"SELECT m.id {sql} ORDER BY {order}, m.id "
                           "LIMIT :limit OFFSET :offset"), params)
    return [r.id for r in rows]
