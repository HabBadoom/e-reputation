"""How stories spread (Analytics, tab "Crise & temps réel").

A story starts with its first known publication. It is then relayed by
- exact copies (`duplicate_of`, set when the mentions are stored), and
- close texts: another site or account publishing nearly the same title within a week.
Every publication carries what the public did with it: comments, reactions and shares.

Who copied whom is not known and is never claimed: relays are ordered by date, all after the
first publication. Nothing is invented: a count the network does not give is 0 and not shown.

Zone: a post whose text gives no sign of a country has an unknown zone. It still belongs to the
story it relays, so such relays are kept when the story has a publication in the chosen zone.
Publications known to be from elsewhere stay out.
"""

import re
import uuid
from collections import defaultdict
from dataclasses import replace
from datetime import timedelta
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.analytics import filters as af
from app.collection.text import normalize_for_match
from app.modules.mentions.present import INTERNAL_HOST

MAX_POSTS = 3000            # latest publications read for one answer
MAX_STORIES = 10
MAX_RELAYS = 60             # per story
MAX_CONVERSATIONS = 10
WINDOW = timedelta(days=7)  # a close text later than that is another story
SIMILAR = 0.5               # share of the words two titles have in common
MIN_SHARED = 4              # and at least this many
NONE: tuple[int, set[str]] = (0, set())


def _scan(key: str) -> str:
    return f"(m.raw->'scanner'->>'{key}')"


def _num(key: str) -> str:
    return f"coalesce((m.engagement->>'{key}')::numeric, {_scan(key)}::numeric)"


COLS = f"""m.id, m.title, left(m.original_text, 400) AS body, m.url, m.domain, m.publisher,
    m.duplicate_of, {af.ZONE} AS zone,
    {af.SOURCE} AS source, {af.CHANNEL} AS channel, {af.TIME} AS at,
    {_scan('entry_id')} AS entry,
    coalesce({_num('reactions')}, (m.engagement->>'likes')::numeric,
             (m.engagement->>'score')::numeric, 0)::bigint AS reactions,
    coalesce({_num('comments')}, (m.engagement->>'replies')::numeric, 0)::bigint AS said,
    coalesce({_num('shares')}, 0)::bigint AS shares"""


def _public_url(url: str | None) -> str:
    return url if url and url.startswith("http") and INTERNAL_HOST not in url else ""


def label(r: Any) -> str:
    if r.channel in ("web", "rss"):
        return r.domain or r.source or ""
    domain = r.domain if r.domain != INTERNAL_HOST else ""
    source = r.source or ""
    return r.publisher or (source[5:] if source.startswith("name:") else domain) or ""


def _excerpt(r: Any) -> str:
    """The title of an article; the words of a post (its stored title may only name its
    author)."""
    body = " ".join((r.body or "").split())
    chosen = (r.title or body) if r.channel in ("web", "rss") else (body or r.title)
    return (chosen or "")[:160]


def _words(s: str, skip: set[str]) -> frozenset[str]:
    return frozenset(w for w in re.split(r"[\W_]+", normalize_for_match(s))
                     if len(w) >= 4 and w not in skip)


def _comments_seen(db: Session, tenant_id: uuid.UUID) -> tuple[dict, dict]:
    """Comments stored under each publication, with their zones: by mention, and by Scanner
    entry."""
    by_mention = {k: (n, set(zones)) for k, n, zones in db.execute(text("""
        SELECT parent_mention_id, count(*), array_agg(DISTINCT geo) FROM mentions
        WHERE tenant_id = :t AND parent_mention_id IS NOT NULL AND duplicate_of IS NULL
        GROUP BY 1"""), {"t": tenant_id})}
    by_entry = {k: (n, set(zones)) for k, n, zones in db.execute(text("""
        SELECT raw->'scanner'->>'parent_entry_id', count(*), array_agg(DISTINCT geo)
        FROM mentions
        WHERE tenant_id = :t AND collection_method = 'scanner' AND duplicate_of IS NULL
          AND raw->'scanner'->>'parent_entry_id' IS NOT NULL
        GROUP BY 1"""), {"t": tenant_id})}
    return by_mention, by_entry


def propagation(db: Session, f: af.AnalyticsFilters, skip: set[str]
                ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(stories, most commented publications). `skip`: words that say nothing of a story."""
    wanted = set(f.zones)
    zones = wanted | {"unknown"} if wanted else set()
    wide, params = af.where(replace(f, zones=tuple(sorted(zones))))
    posts = db.execute(text(f"""
        SELECT {COLS} {wide} AND {af.CONTENT} <> 'comment'
        ORDER BY {af.TIME} DESC LIMIT :cap"""),  # noqa: S608
        {**params, "cap": MAX_POSTS}).all()
    by_mention, by_entry = _comments_seen(db, f.tenant_id)
    skip = {normalize_for_match(w) for w in skip}

    def comments(r: Any) -> int:
        seen = by_mention.get(r.id, NONE)[0] + by_entry.get(r.entry, NONE)[0]
        return max(int(r.said), int(seen))

    def in_zone(r: Any) -> bool:
        """In the chosen zone, by its own text or by the comments under it."""
        return not wanted or bool(wanted & (
            {r.zone} | by_mention.get(r.id, NONE)[1] | by_entry.get(r.entry, NONE)[1]))

    copies: dict[uuid.UUID, list[Any]] = defaultdict(list)
    if posts:
        for r in db.execute(text(f"""
                SELECT {COLS} FROM mentions m
                LEFT JOIN mention_analysis a ON a.mention_id = m.id
                WHERE m.tenant_id = :tenant AND {af.VISIBLE} AND {af.CONTENT} <> 'comment'
                  AND m.duplicate_of = ANY(CAST(:ids AS uuid[]))"""),  # noqa: S608
                {"tenant": f.tenant_id, "tz": params["tz"], "ids": [str(r.id) for r in posts]}):
            if not zones or r.zone in zones:
                copies[r.duplicate_of].append(r)

    # Close texts: each publication joins the oldest story whose first title it resembles.
    stories: list[list[tuple[Any, bool]]] = []        # [(publication, same text as the first)]
    seeds: list[tuple[frozenset[str], Any]] = []
    index: dict[str, list[int]] = defaultdict(list)
    for r in sorted(posts, key=lambda r: r.at):
        words = _words(_excerpt(r), skip)
        shared: dict[int, int] = defaultdict(int)
        for w in words:
            for i in index[w]:
                shared[i] += 1
        home = next((i for i, n in sorted(shared.items())
                     if n >= MIN_SHARED and r.at - seeds[i][1] <= WINDOW
                     and n / len(words | seeds[i][0]) >= SIMILAR), None)
        if home is None:
            home = len(stories)
            stories.append([])
            seeds.append((words, r.at))
            for w in words:
                index[w].append(home)
            stories[home].append((r, True))
        else:
            stories[home].append((r, False))
        stories[home] += [(c, stories[home][0][0] is r) for c in copies.get(r.id, [])]

    out = []
    shown: set[uuid.UUID] = set()
    for story in stories:
        if not any(in_zone(r) for r, _ in story):
            continue
        shown |= {r.id for r, _ in story}
        story.sort(key=lambda s: s[0].at)
        first = story[0][0]
        nodes, known = [], set()
        for r, same in story:
            who = (r.channel, label(r).lower())
            if who in known:                 # the same site or account again: no new relay
                continue
            known.add(who)
            nodes.append({
                "source": r.source or "", "label": label(r), "channel": r.channel,
                "published_at": r.at, "url": _public_url(r.url), "same_text": same,
                "hours": round((r.at - first.at).total_seconds() / 3600, 1),
                "comments": comments(r), "reactions": int(r.reactions), "shares": int(r.shares)})
        public = sum(n["comments"] + n["reactions"] + n["shares"] for n in nodes)
        if len(nodes) == 1 and not (nodes[0]["comments"] or nodes[0]["shares"]):
            continue                         # published once, nobody passed it on
        out.append({"id": first.id, "title": _excerpt(first), "url": _public_url(first.url),
                    "origin": nodes[0], "reposts": nodes[1:MAX_RELAYS + 1],
                    "hours_to_last": nodes[-1]["hours"], "public": public})
    out.sort(key=lambda s: (-len(s["reposts"]), -s["public"], s["title"]))

    talked = [{"id": r.id, "excerpt": _excerpt(r), "url": _public_url(r.url),
               "channel": r.channel, "label": label(r), "comments": comments(r)}
              for r in posts if r.id in shown and r.channel not in ("web", "rss") and comments(r)]
    sql, params = af.where(f)
    talked += _unseen_posts(db, sql, params, {t["url"] for t in talked})
    talked.sort(key=lambda t: (-t["comments"], t["label"]))
    return out[:MAX_STORIES], talked[:MAX_CONVERSATIONS]


def _unseen_posts(db: Session, sql: str, params: dict[str, Any], known: set[str]
                  ) -> list[dict[str, Any]]:
    """Posts that do not name the brand themselves, while comments under them do: only those
    comments are counted, and the post has no text to show."""
    rows = db.execute(text(f"""
        SELECT coalesce(m.raw->>'parent_url', m.url) AS url, max({af.CHANNEL}) AS channel,
               max(coalesce(nullif(m.raw->>'container', ''),
                            nullif({_scan('page_or_group')}, ''), '')) AS name,
               (array_agg(m.id ORDER BY m.id))[1] AS id, count(*) AS n
        {sql} AND {af.CONTENT} = 'comment' AND m.parent_mention_id IS NULL
          AND NOT EXISTS (SELECT 1 FROM mentions p WHERE p.tenant_id = :tenant
                          AND p.raw->'scanner'->>'entry_id' = {_scan('parent_entry_id')})
        GROUP BY 1 ORDER BY n DESC LIMIT 20"""), params)  # noqa: S608
    return [{"id": r.id, "excerpt": "", "url": _public_url(r.url), "channel": r.channel,
             "label": r.name, "comments": int(r.n)}
            for r in rows if _public_url(r.url) and r.url not in known]
