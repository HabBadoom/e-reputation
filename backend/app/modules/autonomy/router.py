"""Autonomous monitoring: what the client sees (coverage) and what the platform agents do.

Product-owner decision (2026-12-03): the client chooses nothing. Discovery, the review of
Facebook Pages and Instagram accounts, automation settings and source management belong to the
platform's agents (administration console). The client sees one search: the coverage of each
project, per network, whatever collected it (Apify, YouTube API, Scanner, web search).
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, require
from app.connectors.apify import ApifyConnector
from app.connectors.serper import SerperConnector
from app.connectors.youtube import YouTubeConnector
from app.core.errors import Conflict, NotFound
from app.core.rate_limit import get_limiter
from app.db.models import Mention, MonitoringProject, Source, SourceSuggestion
from app.db.session import get_db
from app.modules.admin.roles import require_platform
from app.modules.admin.scope import platform_tenant
from app.modules.audit.service import record
from app.social import auto

router = APIRouter(tags=["coverage"])
admin_router = APIRouter(prefix="/admin", tags=["admin-social"])


# ------------------------------------------------------------------------------ coverage
class ChannelOut(BaseModel):
    key: str                 # web, rss, facebook, instagram, youtube, tiktok, linkedin, reddit
    status: str              # client: active | no_source; agents: + not_configured | blocked
    sources: int
    mentions_30d: int
    last_success_at: datetime | None


class AdminChannelOut(ChannelOut):
    provider: str
    auto_sources: int
    pending_suggestions: int
    scanner_30d: int         # of mentions_30d, delivered by Scanner
    note: str


class CoverageOut(BaseModel):
    project_id: uuid.UUID
    languages: list[str]
    channels: list[ChannelOut]
    not_reachable: list[str]


class AdminCoverageOut(BaseModel):
    project_id: uuid.UUID
    languages: list[str]
    auto_social: bool
    facebook_discovery: str
    discovery_at: datetime | None
    channels: list[AdminChannelOut]
    not_reachable: list[str]


SOCIAL = {"facebook": ("apify", ("facebook_page", "facebook_group")),
          "instagram": ("apify", ("instagram_hashtag", "instagram_profile")),
          "youtube": ("youtube", ("youtube_channel", "youtube_search")),
          "tiktok": ("apify", ("tiktok_profile", "tiktok_hashtag", "tiktok_search")),
          "linkedin": ("apify", ("linkedin_company",)),
          "reddit": ("apify", ("reddit_community", "reddit_search"))}
NOT_REACHABLE = ["facebook_search", "private_groups", "personal_profiles", "stories", "x",
                 "tiktok_linkedin_comments", "private_messages"]
WEB_METHODS = ("search_api", "news_api", "page_fetch")


def _project(db: Session, tenant_id: uuid.UUID, project_id: uuid.UUID) -> MonitoringProject:
    p = db.get(MonitoringProject, project_id)
    if p is None or p.tenant_id != tenant_id:
        raise NotFound("Monitoring project not found")
    return p


def _coverage(db: Session, p: MonitoringProject) -> AdminCoverageOut:
    since = datetime.now(UTC) - timedelta(days=30)
    # Scanner deliveries carry their network in their provenance record.
    platform = func.coalesce(Mention.platform, Mention.raw["scanner"]["platform"].astext)
    counts: dict[tuple[str, str | None], int] = {
        (m, pl): n for m, pl, n in db.execute(
            select(Mention.collection_method, platform, func.count())
            .where(Mention.tenant_id == p.tenant_id, Mention.brand_id == p.brand_id,
                   Mention.collected_at >= since, Mention.duplicate_of.is_(None),
                   Mention.relevance == "ok")
            .group_by(Mention.collection_method, platform))}
    srcs = list(db.scalars(select(Source).where(Source.tenant_id == p.tenant_id,
                                                Source.project_id == p.id)))
    pending = dict(db.execute(select(SourceSuggestion.kind, func.count()).where(
        SourceSuggestion.tenant_id == p.tenant_id, SourceSuggestion.project_id == p.id,
        SourceSuggestion.status == "pending").group_by(SourceSuggestion.kind)).all())
    providers = {"serper": SerperConnector(), "apify": ApifyConnector(),
                 "youtube": YouTubeConnector()}

    def state(key: str) -> tuple[str, str]:
        c = providers[key]
        if not c.configured:
            return "not_configured", ""
        perm = c.check_permissions(db)
        return ("blocked", perm.reason) if not perm.allowed else ("active", "")

    out: list[AdminChannelOut] = []
    st, note = state("serper")
    out.append(AdminChannelOut(
        key="web", provider="serper", status=st, sources=0, auto_sources=0,
        pending_suggestions=0, scanner_30d=0, note=note, last_success_at=p.last_run_at,
        mentions_30d=sum(n for (m, _), n in counts.items() if m in WEB_METHODS)))
    rss = db.scalar(select(func.count()).select_from(Source).where(
        Source.tenant_id == p.tenant_id, Source.kind == "rss", Source.enabled.is_(True))) or 0
    out.append(AdminChannelOut(
        key="rss", provider="rss", status="active" if rss else "no_source", sources=rss,
        auto_sources=0, pending_suggestions=0, scanner_30d=0, note="", last_success_at=None,
        mentions_30d=sum(n for (m, _), n in counts.items() if m == "rss")))
    for key, (prov, kinds) in SOCIAL.items():
        mine = [s for s in srcs if s.kind in kinds and s.enabled]
        st, note = state(prov)
        if st == "active" and not mine:
            st = "no_source"
        out.append(AdminChannelOut(
            key=key, provider=prov, status=st, sources=len(mine),
            auto_sources=sum(1 for s in mine if s.auto_term is not None),
            pending_suggestions=sum(n for k, n in pending.items() if k.startswith(key)),
            scanner_30d=counts.get(("scanner", key), 0),
            mentions_30d=sum(n for (m, pl), n in counts.items() if pl == key),
            last_success_at=max((s.last_synced_at for s in mine if s.last_synced_at),
                                default=None), note=note))
    return AdminCoverageOut(project_id=p.id, languages=list(p.languages),
                            auto_social=p.auto_social, facebook_discovery=p.facebook_discovery,
                            discovery_at=p.discovery_at, channels=out,
                            not_reachable=NOT_REACHABLE)


def client_coverage(c: AdminCoverageOut) -> CoverageOut:
    """One search for the client: a network counts as covered when mentions arrive from it,
    whoever collected them; providers, agents and review states are not shown."""
    chans = []
    for ch in c.channels:
        status = "active" if ch.status == "active" or ch.mentions_30d else "no_source"
        chans.append(ChannelOut(key=ch.key, status=status, sources=ch.sources,
                                mentions_30d=ch.mentions_30d,
                                last_success_at=ch.last_success_at))
    return CoverageOut(project_id=c.project_id, languages=c.languages, channels=chans,
                       not_reachable=c.not_reachable)


@router.get("/monitoring-projects/{project_id}/coverage", response_model=CoverageOut)
def coverage(project_id: uuid.UUID, ctx: AuthContext = Depends(require("monitoring:read")),
             db: Session = Depends(get_db)) -> CoverageOut:
    return client_coverage(_coverage(db, _project(db, ctx.tenant_id, project_id)))


# --------------------------------------------------------------------- platform agents
class SuggestionOut(BaseModel):
    id: uuid.UUID
    tenant_id: uuid.UUID
    tenant_name: str
    project_id: uuid.UUID
    project_name: str
    brand_name: str
    kind: str
    url: str
    title: str
    snippet: str
    terms: list[str]
    hits: int
    status: str
    first_seen_at: datetime
    last_seen_at: datetime


class AcceptIn(BaseModel):
    match_mode: Literal["terms", "brand"] = "terms"


class AutomationIn(BaseModel):
    auto_social: bool | None = None
    facebook_discovery: Literal["off", "suggest", "auto"] | None = None


class AdminProjectOut(BaseModel):
    id: uuid.UUID
    name: str
    brand_id: uuid.UUID
    status: str
    languages: list[str]
    auto_social: bool
    facebook_discovery: str
    discovery_at: datetime | None


def _admin_project(p: MonitoringProject) -> AdminProjectOut:
    return AdminProjectOut(id=p.id, name=p.name, brand_id=p.brand_id, status=p.status,
                           languages=list(p.languages), auto_social=p.auto_social,
                           facebook_discovery=p.facebook_discovery, discovery_at=p.discovery_at)


@admin_router.get("/social/suggestions", response_model=list[SuggestionOut])
def review_queue(ctx: AuthContext = Depends(require_platform("social:manage")),
                 db: Session = Depends(get_db),
                 status: Literal["pending", "accepted", "dismissed"] = "pending",
                 limit: int = Query(default=100, ge=1, le=500)) -> list[SuggestionOut]:
    rows = db.execute(text("SELECT * FROM admin_source_suggestions(:s, :n)"),
                      {"s": status, "n": limit}).mappings()
    return [SuggestionOut(**r) for r in rows]


def _suggestion(db: Session, tenant_id: uuid.UUID, sid: uuid.UUID) -> SourceSuggestion:
    s = db.get(SourceSuggestion, sid)
    if s is None or s.tenant_id != tenant_id:
        raise NotFound("Suggestion not found")
    if s.status != "pending":
        raise Conflict("This suggestion was already decided", code="already_decided")
    return s


@admin_router.post("/tenants/{tenant_id}/suggestions/{suggestion_id}/accept")
def accept_suggestion(suggestion_id: uuid.UUID, body: AcceptIn, request: Request,
                      ctx: AuthContext = Depends(platform_tenant),
                      db: Session = Depends(get_db)) -> dict[str, Any]:
    sug = _suggestion(db, ctx.tenant_id, suggestion_id)
    p = _project(db, ctx.tenant_id, sug.project_id)
    src = auto.accept(db, p, sug, match_mode=body.match_mode, user_id=ctx.user_id)
    record(db, tenant_id=ctx.tenant_id, actor_user_id=ctx.user_id,
           action="platform.social_source_added", target_type="source",
           target_id=src.id if src else None,
           meta={"kind": sug.kind, "url": sug.url, "match_mode": body.match_mode,
                 "via": "discovery"}, request=request)
    db.commit()
    return {"status": sug.status, "source_id": str(sug.source_id)}


@admin_router.post("/tenants/{tenant_id}/suggestions/{suggestion_id}/dismiss")
def dismiss_suggestion(suggestion_id: uuid.UUID, request: Request,
                       ctx: AuthContext = Depends(platform_tenant),
                       db: Session = Depends(get_db)) -> dict[str, Any]:
    sug = _suggestion(db, ctx.tenant_id, suggestion_id)
    sug.status, sug.decided_by, sug.decided_at = "dismissed", ctx.user_id, datetime.now(UTC)
    record(db, tenant_id=ctx.tenant_id, actor_user_id=ctx.user_id,
           action="platform.social_suggestion_dismissed", target_type="source_suggestion",
           target_id=sug.id, meta={"url": sug.url}, request=request)
    db.commit()
    return {"status": sug.status}


@admin_router.get("/tenants/{tenant_id}/websites")
def tenant_websites(ctx: AuthContext = Depends(platform_tenant),
                    db: Session = Depends(get_db),
                    limit: int = Query(default=200, ge=1, le=500)) -> list[dict[str, Any]]:
    """Websites the web search registered on its own (a mention was found there): the list is
    kept up to date by every collection. Operator console only."""
    from app.modules.sources.router import AUTOMATIC, _out
    rows = db.scalars(select(Source).where(
        Source.tenant_id == ctx.tenant_id, Source.project_id.is_(None),
        Source.discovered_via == AUTOMATIC)
        .order_by(Source.mentions_count.desc(), Source.domain).limit(limit))
    return [_out(s).model_dump(mode="json") for s in rows]


@admin_router.get("/tenants/{tenant_id}/monitoring-projects",
                  response_model=list[AdminProjectOut])
def tenant_projects(ctx: AuthContext = Depends(platform_tenant),
                    db: Session = Depends(get_db)) -> list[AdminProjectOut]:
    return [_admin_project(p) for p in db.scalars(
        select(MonitoringProject).where(MonitoringProject.tenant_id == ctx.tenant_id)
        .order_by(MonitoringProject.created_at))]


@admin_router.patch("/tenants/{tenant_id}/monitoring-projects/{project_id}/automation",
                    response_model=AdminProjectOut)
def set_automation(project_id: uuid.UUID, body: AutomationIn, request: Request,
                   ctx: AuthContext = Depends(platform_tenant),
                   db: Session = Depends(get_db)) -> AdminProjectOut:
    p = _project(db, ctx.tenant_id, project_id)
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    for k, v in changes.items():
        setattr(p, k, v)
    if "auto_social" in changes:
        auto.reconcile(db, p)
    record(db, tenant_id=ctx.tenant_id, actor_user_id=ctx.user_id,
           action="platform.automation_updated", target_type="monitoring_project",
           target_id=p.id, meta=changes, request=request)
    db.commit()
    return _admin_project(p)


@admin_router.get("/tenants/{tenant_id}/monitoring-projects/{project_id}/coverage",
                  response_model=AdminCoverageOut)
def admin_coverage(project_id: uuid.UUID, ctx: AuthContext = Depends(platform_tenant),
                   db: Session = Depends(get_db)) -> AdminCoverageOut:
    return _coverage(db, _project(db, ctx.tenant_id, project_id))


@admin_router.post("/tenants/{tenant_id}/monitoring-projects/{project_id}/discover")
def discover_now(project_id: uuid.UUID, request: Request,
                 ctx: AuthContext = Depends(platform_tenant),
                 db: Session = Depends(get_db)) -> dict[str, Any]:
    p = _project(db, ctx.tenant_id, project_id)
    get_limiter().hit(f"discover:{p.id}", 3, 86400)
    res = auto.discover(db, p)
    created = auto.reconcile(db, p)
    out = {**res.as_dict(), "auto_sources_created": len(created.created)}
    record(db, tenant_id=ctx.tenant_id, actor_user_id=ctx.user_id,
           action="platform.discovery", target_type="monitoring_project", target_id=p.id,
           meta=out, request=request)
    db.commit()
    return out
