"""Autonomous monitoring per project: Facebook suggestions, discovery on demand, coverage."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, require
from app.connectors.apify import ApifyConnector
from app.connectors.serper import SerperConnector
from app.connectors.youtube import YouTubeConnector
from app.core.errors import Conflict, NotFound
from app.core.rate_limit import get_limiter
from app.db.models import Mention, MonitoringProject, Source, SourceSuggestion
from app.db.session import get_db
from app.modules.audit.service import record
from app.social import auto

router = APIRouter(prefix="/monitoring-projects/{project_id}", tags=["autonomy"])


class SuggestionOut(BaseModel):
    id: uuid.UUID
    kind: str
    url: str
    title: str
    snippet: str
    terms: list[str]
    hits: int
    status: str
    source_id: uuid.UUID | None
    first_seen_at: datetime
    last_seen_at: datetime


class AcceptIn(BaseModel):
    match_mode: Literal["terms", "brand"] = "terms"


class ChannelOut(BaseModel):
    key: str                 # web | rss | facebook | youtube | tiktok | linkedin | reddit | scanner
    provider: str
    status: str              # active | no_source | not_configured | blocked
    sources: int
    auto_sources: int
    pending_suggestions: int
    mentions_30d: int
    last_success_at: datetime | None
    note: str


class CoverageOut(BaseModel):
    project_id: uuid.UUID
    languages: list[str]
    auto_social: bool
    facebook_discovery: str
    discovery_at: datetime | None
    channels: list[ChannelOut]
    not_reachable: list[str]


def _project(db: Session, ctx: AuthContext, project_id: uuid.UUID) -> MonitoringProject:
    p = db.get(MonitoringProject, project_id)
    if p is None or p.tenant_id != ctx.tenant_id:
        raise NotFound("Monitoring project not found")
    return p


def _suggestion(db: Session, p: MonitoringProject, sid: uuid.UUID) -> SourceSuggestion:
    s = db.get(SourceSuggestion, sid)
    if s is None or s.project_id != p.id:
        raise NotFound("Suggestion not found")
    return s


@router.get("/suggestions", response_model=list[SuggestionOut])
def list_suggestions(project_id: uuid.UUID,
                     ctx: AuthContext = Depends(require("sources:read")),
                     db: Session = Depends(get_db),
                     status: Literal["pending", "accepted", "dismissed"] = "pending",
                     limit: int = Query(default=50, ge=1, le=200)) -> list[SuggestionOut]:
    p = _project(db, ctx, project_id)
    rows = db.scalars(select(SourceSuggestion).where(
        SourceSuggestion.project_id == p.id, SourceSuggestion.status == status)
        .order_by(SourceSuggestion.hits.desc(), SourceSuggestion.first_seen_at).limit(limit))
    return [SuggestionOut.model_validate(r, from_attributes=True) for r in rows]


@router.post("/suggestions/{suggestion_id}/accept", response_model=SuggestionOut)
def accept_suggestion(project_id: uuid.UUID, suggestion_id: uuid.UUID, body: AcceptIn,
                      request: Request, ctx: AuthContext = Depends(require("sources:write")),
                      db: Session = Depends(get_db)) -> SuggestionOut:
    from app.modules.billing.entitlements import ensure_active
    p = _project(db, ctx, project_id)
    sug = _suggestion(db, p, suggestion_id)
    if sug.status != "pending":
        raise Conflict("This suggestion was already decided", code="already_decided")
    ensure_active(db, ctx.tenant_id)
    src = auto.accept(db, p, sug, match_mode=body.match_mode, user_id=ctx.user_id)
    record(db, tenant_id=ctx.tenant_id, actor_user_id=ctx.user_id,
           action="social_suggestion.accepted", target_type="source",
           target_id=src.id if src else None,
           meta={"kind": sug.kind, "url": sug.url, "match_mode": body.match_mode},
           request=request)
    db.commit()
    return SuggestionOut.model_validate(sug, from_attributes=True)


@router.post("/suggestions/{suggestion_id}/dismiss", response_model=SuggestionOut)
def dismiss_suggestion(project_id: uuid.UUID, suggestion_id: uuid.UUID, request: Request,
                       ctx: AuthContext = Depends(require("sources:write")),
                       db: Session = Depends(get_db)) -> SuggestionOut:
    p = _project(db, ctx, project_id)
    sug = _suggestion(db, p, suggestion_id)
    if sug.status != "pending":
        raise Conflict("This suggestion was already decided", code="already_decided")
    sug.status, sug.decided_by, sug.decided_at = "dismissed", ctx.user_id, datetime.now(UTC)
    record(db, tenant_id=ctx.tenant_id, actor_user_id=ctx.user_id,
           action="social_suggestion.dismissed", target_type="source_suggestion",
           target_id=sug.id, meta={"url": sug.url}, request=request)
    db.commit()
    return SuggestionOut.model_validate(sug, from_attributes=True)


@router.post("/discover")
def discover_now(project_id: uuid.UUID, request: Request,
                 ctx: AuthContext = Depends(require("sources:write")),
                 db: Session = Depends(get_db)) -> dict:
    from app.modules.billing.entitlements import ensure_active
    p = _project(db, ctx, project_id)
    ensure_active(db, ctx.tenant_id)
    get_limiter().hit(f"discover:{p.id}", 3, 86400)
    res = auto.discover(db, p)
    created = auto.reconcile(db, p)
    record(db, tenant_id=ctx.tenant_id, actor_user_id=ctx.user_id,
           action="monitoring_project.discovery", target_type="monitoring_project",
           target_id=p.id, meta={**res.as_dict(), "auto_sources_created": len(created.created)},
           request=request)
    db.commit()
    return {**res.as_dict(), "auto_sources_created": len(created.created)}


# ------------------------------------------------------------------------------ coverage
SOCIAL = {"facebook": ("apify", ("facebook_page", "facebook_group")),
          "youtube": ("youtube", ("youtube_channel", "youtube_search")),
          "tiktok": ("apify", ("tiktok_profile", "tiktok_hashtag", "tiktok_search")),
          "linkedin": ("apify", ("linkedin_company",)),
          "reddit": ("apify", ("reddit_community", "reddit_search"))}
NOT_REACHABLE = ["facebook_search", "facebook_private_groups", "personal_profiles",
                 "instagram", "x", "tiktok_linkedin_comments", "private_messages"]


@router.get("/coverage", response_model=CoverageOut)
def coverage(project_id: uuid.UUID, ctx: AuthContext = Depends(require("monitoring:read")),
             db: Session = Depends(get_db)) -> CoverageOut:
    p = _project(db, ctx, project_id)
    since = datetime.now(UTC) - timedelta(days=30)
    counts: dict[tuple[str, str | None], int] = {
        (m, pl): n for m, pl, n in db.execute(
            select(Mention.collection_method, Mention.platform, func.count())
            .where(Mention.tenant_id == p.tenant_id, Mention.brand_id == p.brand_id,
                   Mention.collected_at >= since, Mention.duplicate_of.is_(None))
            .group_by(Mention.collection_method, Mention.platform))}
    srcs = list(db.scalars(select(Source).where(Source.tenant_id == p.tenant_id,
                                                Source.project_id == p.id)))
    pending = db.scalar(select(func.count()).select_from(SourceSuggestion).where(
        SourceSuggestion.project_id == p.id, SourceSuggestion.status == "pending")) or 0
    providers = {"serper": SerperConnector(), "apify": ApifyConnector(),
                 "youtube": YouTubeConnector()}

    def state(key: str) -> tuple[str, str]:
        c = providers[key]
        if not c.configured:
            return "not_configured", ""
        perm = c.check_permissions(db)
        return ("blocked", perm.reason) if not perm.allowed else ("active", "")

    out: list[ChannelOut] = []
    st, note = state("serper")
    web_n = sum(n for (m, _), n in counts.items() if m in ("search_api", "news_api",
                                                            "page_fetch"))
    out.append(ChannelOut(key="web", provider="serper", status=st, sources=0, auto_sources=0,
                          pending_suggestions=0, mentions_30d=web_n,
                          last_success_at=p.last_run_at, note=note))
    rss = db.scalar(select(func.count()).select_from(Source).where(
        Source.tenant_id == p.tenant_id, Source.kind == "rss", Source.enabled.is_(True))) or 0
    out.append(ChannelOut(key="rss", provider="rss", status="active" if rss else "no_source",
                          sources=rss, auto_sources=0, pending_suggestions=0,
                          mentions_30d=sum(n for (m, _), n in counts.items() if m == "rss"),
                          last_success_at=None, note=""))
    for key, (prov, kinds) in SOCIAL.items():
        mine = [s for s in srcs if s.kind in kinds and s.enabled]
        st, note = state(prov)
        if st == "active" and not mine:
            st = "no_source"
        last = max((s.last_synced_at for s in mine if s.last_synced_at), default=None)
        out.append(ChannelOut(
            key=key, provider=prov, status=st, sources=len(mine),
            auto_sources=sum(1 for s in mine if s.auto_term is not None),
            pending_suggestions=pending if key == "facebook" else 0,
            mentions_30d=sum(n for (m, pl), n in counts.items()
                             if pl == key and m != "scanner"),
            last_success_at=last, note=note))
    scanner_n = sum(n for (m, _), n in counts.items() if m == "scanner")
    out.append(ChannelOut(key="scanner", provider="scanner",
                          status="active" if scanner_n else "no_source", sources=0,
                          auto_sources=0, pending_suggestions=0, mentions_30d=scanner_n,
                          last_success_at=None, note=""))
    return CoverageOut(project_id=p.id, languages=list(p.languages), auto_social=p.auto_social,
                       facebook_discovery=p.facebook_discovery, discovery_at=p.discovery_at,
                       channels=out, not_reachable=NOT_REACHABLE)
