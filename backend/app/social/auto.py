"""Autonomous monitoring: the project's keywords drive social collection by themselves.

1. **Automatic searches** (`reconcile`): the brand's main terms — and competitor names when the
   project includes competitors — become YouTube searches (region DZ), TikTok searches /
   hashtags and Instagram hashtags. Re-run on project creation and update and at every
   monitoring run, so a new alias or competitor is picked up; a term removed from the brand
   disables its automatic sources. Created only for providers that are configured. A source
   deleted from the console is remembered (`auto_excluded`) and never recreated.
2. **Discovery** (`discover`): Google searches limited to facebook.com and instagram.com,
   country DZ, in the project's languages, find public Facebook Pages and groups and Instagram
   accounts talking about the terms. In `auto` mode (default) public groups are followed
   automatically; Pages and Instagram accounts go to the platform agents' review queue (admin
   console): their address cannot be told apart from a personal profile's, and personal
   profiles are never followed automatically. In `suggest` mode everything goes to the agents.
   The client never sees or decides any of this (product-owner decision 2026-12-03).
"""

import logging
import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.connectors.apify import ApifyConnector
from app.connectors.base import ConnectorError
from app.connectors.serper import HL, SerperConnector
from app.connectors.youtube import YouTubeConnector
from app.core.config import get_settings
from app.core.errors import AppError
from app.db.models import MonitoringProject, Source, SourceSuggestion
from app.modules.monitoring.query_plan import QueryGroup, load_query_plan
from app.social.sources import normalize

log = logging.getLogger("repintel.social.auto")

HASHTAG = re.compile(r"^[\w؀-ۿ]{2,100}$")


# ------------------------------------------------------------------------------ terms
NOISY_MIN = 10           # social mentions of a name in 30 days before judging it
NOISY_SHARE = 0.6        # share set aside (abroad, no context…) that makes a name "noisy"
LOCAL_HINT = "Algérie"


def noisy_names(db: Session, project: MonitoringProject) -> set[str]:
    """Names whose social searches bring mostly set-aside mentions: a common word ("Burn"),
    a first name ("Afia"). Their searches are narrowed to Algeria (relevance.py)."""
    rows = db.execute(text("""
        SELECT lower(entity_name) AS name, count(*) AS n,
               count(*) FILTER (WHERE relevance <> 'ok') AS aside
          FROM mentions
         WHERE tenant_id = :t AND brand_id = :b AND parent_mention_id IS NULL
           AND collection_method IN ('third_party_provider', 'platform_api')
           AND collected_at > now() - interval '30 days'
         GROUP BY 1"""), {"t": project.tenant_id, "b": project.brand_id})
    return {r.name for r in rows if r.n >= NOISY_MIN and r.aside / r.n >= NOISY_SHARE}


def auto_terms(groups: list[QueryGroup], *, include_competitors: bool,
               noisy: set[str] = frozenset()) -> list[str]:  # type: ignore[assignment]
    """Brand terms first (the name, then aliases), then one name per competitor. A noisy
    name is searched as "<name> Algérie"."""
    s = get_settings()
    out: list[str] = []
    seen: set[str] = set()

    def add(t: str) -> None:
        t = " ".join(t.split())
        if t.casefold() in noisy:
            t = f"{t} {LOCAL_HINT}"
        if len(t) >= 2 and t.casefold() not in seen:
            seen.add(t.casefold())
            out.append(t)

    brand = next((g for g in groups if g.entity_type == "brand"), None)
    for t in (brand.terms if brand else [])[: s.auto_social_brand_terms]:
        add(t)
    if include_competitors:
        for g in [g for g in groups if g.entity_type == "competitor"][
                : s.auto_social_competitors]:
            add(g.entity_name)
    return out


def _key(kind: str, query: str) -> str:
    return f"{kind}:{query.casefold()}"


@dataclass
class ReconcileResult:
    created: list[str] = field(default_factory=list)
    disabled: list[str] = field(default_factory=list)


def desired_sources(terms: list[str], *, youtube: bool, tiktok: bool, instagram: bool
                    ) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for t in terms:
        tag = t.replace(" ", "")
        if t.endswith(f" {LOCAL_HINT}"):
            if youtube:
                out.append(("youtube_search", t))
            if tiktok:
                out.append(("tiktok_search", t))
            continue                         # no "#BurnAlgérie" hashtag
        if youtube:
            out.append(("youtube_search", t))
        if tiktok:
            out.append(("tiktok_search", t))
            if HASHTAG.match(tag):
                out.append(("tiktok_hashtag", tag))
        if instagram and HASHTAG.match(tag):
            out.append(("instagram_hashtag", tag))
    return out


def _has_actor(apify: ApifyConnector, key: str) -> bool:
    if not apify.configured:
        return False
    try:
        return bool(apify.actor_for(key))
    except ConnectorError:
        return False


def reconcile(db: Session, project: MonitoringProject) -> ReconcileResult:
    res = ReconcileResult()
    autos = list(db.scalars(select(Source).where(
        Source.tenant_id == project.tenant_id, Source.project_id == project.id,
        Source.auto_term.is_not(None))))
    if not project.auto_social:
        for src in autos:
            if src.enabled:
                src.enabled = False
                src.sync_state = {**(src.sync_state or {}), "auto_disabled": True}
                res.disabled.append(_key(src.kind, src.query))
        return res
    groups = load_query_plan(db, project)
    terms = auto_terms(groups, include_competitors=project.include_competitors,
                       noisy=noisy_names(db, project))
    yt, apify = YouTubeConnector(), ApifyConnector()
    wanted = desired_sources(terms, youtube=yt.configured, tiktok=_has_actor(apify, "tiktok"),
                             instagram=_has_actor(apify, "instagram_hashtag"))
    wanted_keys = {_key(k, q) for k, q in wanted}
    excluded = set(project.auto_excluded or [])
    have = {_key(s.kind, s.query): s for s in autos}
    # existing sources of the project with the same address (added by hand)
    urls = {(s.kind, s.url.lower()) for s in db.scalars(select(Source).where(
        Source.tenant_id == project.tenant_id, Source.project_id == project.id))}
    now = datetime.now(UTC)
    for kind, query in wanted:
        key = _key(kind, query)
        if key in have or key in excluded:
            continue
        try:
            url, q = normalize(kind, "", query)
        except AppError:
            continue                         # term not usable for this kind
        if (kind, url.lower()) in urls:
            continue
        youtube = kind.startswith("youtube")
        db.add(Source(
            id=uuid.uuid4(), tenant_id=project.tenant_id, kind=kind, url=url,
            domain=(urlsplit(url).hostname or "").removeprefix("www."), name="",
            category="social" if kind.startswith("instagram") else "video",
            connector="youtube" if youtube else "apify",
            discovered_via="auto", coverage_status="PARTIALLY_AVAILABLE",
            project_id=project.id, match_mode="terms", query=q, auto_term=query[:200],
            next_sync_at=now, sync_state={}))
        urls.add((kind, url.lower()))
        res.created.append(key)
    # Disable what no longer matches a term (whatever the providers' state), and turn back on
    # what automation itself had turned off. A source the client disabled stays disabled.
    still = {_key(k, q) for k, q in desired_sources(terms, youtube=True, tiktok=True,
                                                    instagram=True)}
    for key, src in have.items():
        state = dict(src.sync_state or {})
        if key not in still and src.enabled:
            src.enabled = False
            src.sync_state = {**state, "auto_disabled": True}
            res.disabled.append(key)
        elif key in wanted_keys and not src.enabled and state.get("auto_disabled"):
            state.pop("auto_disabled", None)
            src.enabled, src.sync_state, src.next_sync_at = True, state, now
    db.flush()
    return res


def remember_deleted(project: MonitoringProject, src: Source) -> None:
    if src.auto_term is not None:
        project.auto_excluded = list(dict.fromkeys(
            [*(project.auto_excluded or []), _key(src.kind, src.query)]))[-200:]


# --------------------------------------------------------------------- Facebook discovery
RESERVED = {
    "watch", "events", "marketplace", "gaming", "hashtag", "search", "login", "help",
    "policies", "privacy", "share", "sharer", "sharer.php", "photo", "photo.php", "story.php",
    "permalink.php", "profile.php", "people", "pages", "reel", "reels", "stories", "notes",
    "media", "business", "ads", "l.php", "dialog", "plugins", "home.php", "friends",
    "messages", "settings", "video.php", "videos", "live", "fundraisers", "public", "places",
    "legal", "terms", "about", "careers", "directory", "recover", "checkpoint", "r.php",
}
GROUP_RESERVED = {"feed", "discover", "joins", "create", "search"}


def instagram_candidate(url: str) -> tuple[str, str] | None:
    """(kind, address) of the public Instagram account a Google result points to."""
    from app.social.sources import instagram_url
    try:
        p = urlsplit(url)
    except ValueError:
        return None
    host = (p.hostname or "").lower()
    if not (host == "instagram.com" or host.endswith(".instagram.com")):
        return None
    try:
        return "instagram_profile", instagram_url(url)
    except AppError:
        return None


TIKTOK_RESERVED = {"tag", "discover", "music", "search", "explore", "live", "foryou"}


def tiktok_candidate(url: str) -> tuple[str, str] | None:
    """(kind, address) of the public TikTok account a Google result points to (/@name…)."""
    try:
        p = urlsplit(url)
    except ValueError:
        return None
    host = (p.hostname or "").lower()
    if not (host == "tiktok.com" or host.endswith(".tiktok.com")):
        return None
    m = re.match(r"^/@([\w.]{2,24})(?:/|$)", p.path or "")
    if not m or m.group(1).lower() in TIKTOK_RESERVED:
        return None
    return "tiktok_profile", f"https://www.tiktok.com/@{m.group(1)}"


def youtube_candidate(url: str) -> tuple[str, str] | None:
    """(kind, address) of the YouTube channel a Google result points to (/@name, /channel/UC…).
    A video link (/watch) does not name its channel: ignored."""
    try:
        p = urlsplit(url)
    except ValueError:
        return None
    host = (p.hostname or "").lower()
    if host not in ("youtube.com", "www.youtube.com", "m.youtube.com"):
        return None
    if m := re.match(r"^/channel/(UC[\w-]{20,})(?:/|$)", p.path or ""):
        return "youtube_channel", f"https://www.youtube.com/channel/{m.group(1)}"
    if m := re.match(r"^/(@[\w.\-]{3,})(?:/|$)", p.path or ""):
        return "youtube_channel", f"https://www.youtube.com/{m.group(1)}"
    return None


def candidate(url: str) -> tuple[str, str] | None:
    return (facebook_candidate(url) or instagram_candidate(url) or tiktok_candidate(url)
            or youtube_candidate(url))


def facebook_candidate(url: str) -> tuple[str, str] | None:
    """(kind, normalised address) of the public Page or group a Google result points to."""
    try:
        p = urlsplit(url)
    except ValueError:
        return None
    host = (p.hostname or "").lower()
    if not (host == "facebook.com" or host.endswith(".facebook.com")):
        return None
    parts = [x for x in p.path.split("/") if x]
    if not parts:
        return None
    head = parts[0].lower()
    if head == "groups":
        if len(parts) < 2 or parts[1].lower() in GROUP_RESERVED:
            return None
        return "facebook_group", f"https://www.facebook.com/groups/{parts[1]}/"
    if head in RESERVED or "." in head and not head.replace(".", "").isalnum():
        return None
    if not re.fullmatch(r"[\w.\-]{2,100}", parts[0]):
        return None
    return "facebook_page", f"https://www.facebook.com/{parts[0]}/"


@dataclass
class DiscoveryResult:
    status: str = "ok"                  # ok | not_configured | blocked | off | error
    queries: int = 0
    results: int = 0
    new: int = 0
    seen_again: int = 0
    auto_added: list[str] = field(default_factory=list)
    reason: str = ""

    def as_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


def discovery_due(project: MonitoringProject) -> bool:
    if project.facebook_discovery == "off":
        return False
    days = get_settings().facebook_discovery_days
    return project.discovery_at is None or \
        datetime.now(UTC) - project.discovery_at >= timedelta(days=days)


def discover(db: Session, project: MonitoringProject) -> DiscoveryResult:
    from app.billing import usage
    from app.collection.pipeline import plain_search_only, remember_plain_search
    from app.connectors import health
    s = get_settings()
    res = DiscoveryResult()
    if project.facebook_discovery == "off":
        res.status = "off"
        return res
    conn = SerperConnector()
    if not conn.configured:
        res.status = "not_configured"
        return res
    perm = conn.check_permissions(db)
    if not perm.allowed:
        res.status, res.reason = "blocked", perm.reason
        return res
    terms = auto_terms(load_query_plan(db, project),
                       include_competitors=project.include_competitors)
    hls = list(dict.fromkeys(HL[lang] for lang in project.languages if lang in HL))[:2] \
        or [None]

    def advanced() -> list[tuple[str, str | None, str]]:
        out = []                       # every term in the first language, then the second
        for hl in hls:
            for t in terms:
                out.append((f'site:facebook.com/groups "{t}"', hl, t))
                out.append((f'site:instagram.com "{t}"', hl, t))
                out.append((f'site:facebook.com "{t}"', hl, t))
                out.append((f'site:tiktok.com "{t}"', hl, t))
                out.append((f'site:youtube.com "{t}"', hl, t))
        return out

    def plain() -> list[tuple[str, str | None, str]]:
        # A free Serper account refuses `site:`: plain words, only the Facebook / Instagram
        # links of the results are kept (`candidate`).
        return [(f"{t} {w}", hls[0], t) for t in terms
                for w in ("groupe facebook", "instagram", "page facebook", "tiktok", "youtube")]

    mode = "plain" if plain_search_only() else "advanced"
    queries = plain() if mode == "plain" else advanced()
    found: dict[tuple[str, str], dict[str, Any]] = {}
    sent, i = 0, 0
    while i < len(queries) and sent < s.facebook_discovery_queries:
        q, hl, term = queries[i]
        i += 1
        sent += 1
        try:
            items = conn.search(q, hl=hl)
        except ConnectorError as e:
            res.status, res.reason = "error", e.reason
            if e.reason == "plan_restricted" and mode == "advanced":
                remember_plain_search()
                health.note(db, conn.key, ok=False, problem=str(e))
                mode, queries, i = "plain", plain(), 0
                continue
            if e.fatal:
                health.note(db, conn.key, ok=False, problem=str(e))
                break
            continue
        res.queries += 1
        res.results += len(items)
        for it in items:
            cand = candidate(it.url)
            if cand is None:
                continue
            f = found.setdefault(cand, {"title": it.title, "snippet": it.snippet,
                                        "terms": set(), "hits": 0})
            f["terms"].add(term)
            f["hits"] += 1
    if res.queries:
        res.status, res.reason = "ok", ""
        usage.record(db, project.tenant_id, "search_queries", res.queries, project=project.id)
    now = datetime.now(UTC)
    for (kind, url), f in found.items():
        sug = db.scalars(select(SourceSuggestion).where(
            SourceSuggestion.tenant_id == project.tenant_id,
            SourceSuggestion.project_id == project.id, SourceSuggestion.kind == kind,
            func.lower(SourceSuggestion.url) == url.lower())).one_or_none()
        if sug is None:
            sug = SourceSuggestion(id=uuid.uuid4(), tenant_id=project.tenant_id,
                                   project_id=project.id, kind=kind, url=url,
                                   title=(f["title"] or "")[:500],
                                   snippet=(f["snippet"] or "")[:1000],
                                   terms=sorted(f["terms"]), hits=f["hits"])
            db.add(sug)
            res.new += 1
        else:
            sug.hits += f["hits"]
            sug.terms = sorted(set(sug.terms or []) | f["terms"])
            sug.last_seen_at = now
            res.seen_again += 1
    db.flush()
    if res.queries:
        project.discovery_at = now
    else:   # nothing answered (refused, no credits): try again tomorrow, not in a week
        project.discovery_at = now - timedelta(days=max(s.facebook_discovery_days - 1, 0))
    if project.facebook_discovery == "auto":
        res.auto_added = _auto_accept(db, project)
    return res


def _auto_accept(db: Session, project: MonitoringProject) -> list[str]:
    limit = get_settings().facebook_discovery_auto_max
    pending = db.scalars(select(SourceSuggestion).where(
        SourceSuggestion.tenant_id == project.tenant_id,
        SourceSuggestion.project_id == project.id, SourceSuggestion.status == "pending",
        SourceSuggestion.kind == "facebook_group")
        .order_by(SourceSuggestion.hits.desc(), SourceSuggestion.first_seen_at)
        .limit(limit))
    added = []
    for sug in pending:
        if accept(db, project, sug, match_mode="terms", user_id=None) is not None:
            added.append(sug.url)
    return added


# Suggestion kind → (domain, connector) of the source it becomes.
SUGGESTION_TARGET = {
    "facebook_page": ("facebook.com", "apify"), "facebook_group": ("facebook.com", "apify"),
    "instagram_profile": ("instagram.com", "apify"), "tiktok_profile": ("tiktok.com", "apify"),
    "youtube_channel": ("youtube.com", "youtube"),
}


def accept(db: Session, project: MonitoringProject, sug: SourceSuggestion, *,
           match_mode: str, user_id: uuid.UUID | None) -> Source | None:
    """Create the social source of a suggestion (or link the existing one)."""
    query = sug.url.rsplit("@", 1)[-1] if sug.kind == "tiktok_profile" else ""
    url, query = normalize(sug.kind, sug.url, query)
    domain, connector = SUGGESTION_TARGET[sug.kind]
    existing = db.scalars(select(Source).where(
        Source.tenant_id == project.tenant_id, Source.project_id == project.id,
        Source.kind == sug.kind, func.lower(Source.url) == url.lower())).one_or_none()
    src = existing or Source(
        id=uuid.uuid4(), tenant_id=project.tenant_id, kind=sug.kind, url=url,
        domain=domain, name=(sug.title or "")[:200], category="social",
        connector=connector, discovered_via="facebook_discovery",
        coverage_status="PARTIALLY_AVAILABLE", project_id=project.id, match_mode=match_mode,
        query=query, next_sync_at=datetime.now(UTC), sync_state={})
    if existing is None:
        db.add(src)
    sug.status, sug.source_id = "accepted", src.id
    sug.decided_by, sug.decided_at = user_id, datetime.now(UTC)
    db.flush()
    return src


def on_run(db: Session, project: MonitoringProject) -> dict[str, Any]:
    """Called at every monitoring run: keep automatic sources in step, discover weekly."""
    out: dict[str, Any] = {}
    try:
        with db.begin_nested():
            r = reconcile(db, project)
            out["auto_sources"] = {"created": len(r.created), "disabled": len(r.disabled)}
    except Exception:  # noqa: BLE001 — never fail the web collection because of this
        log.exception("auto_sources_failed", extra={"project_id": str(project.id)})
        out["auto_sources"] = {"error": "internal"}
    if discovery_due(project):
        try:
            with db.begin_nested():
                out["facebook_discovery"] = discover(db, project).as_dict()
        except Exception:  # noqa: BLE001
            log.exception("facebook_discovery_failed", extra={"project_id": str(project.id)})
            out["facebook_discovery"] = {"status": "error", "reason": "internal"}
    return out
