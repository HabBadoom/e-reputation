"""Social sources: pages, groups, accounts, hashtags and searches collected through Apify
(third-party provider) or the YouTube Data API (official), per monitoring project.

Managed by the platform's agents from the administration console, inside one organisation
(`/admin/tenants/{tenant_id}/social-sources…`): clients do not see or manage sources
(product-owner decision 2026-12-03); they see the coverage of their projects only."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import AuthContext
from app.connectors.apify import ApifyConnector
from app.connectors.youtube import YouTubeConnector
from app.core.config import get_settings
from app.core.errors import AppError, Conflict, NotFound
from app.core.rate_limit import get_limiter
from app.db.models import ConnectorPolicy, MonitoringProject, Source, SourceSync
from app.db.session import get_db
from app.modules.admin.scope import platform_tenant
from app.modules.audit.service import record
from app.social.sources import QUERY_KINDS, normalize
from app.social.sync import PLAN_KEY, SOCIAL_KINDS, YOUTUBE_KINDS, metric_of, platform_of

router = APIRouter(prefix="/admin/tenants/{tenant_id}", tags=["admin-social"])

Kind = Literal["facebook_page", "facebook_group", "tiktok_profile", "tiktok_hashtag",
               "tiktok_search", "linkedin_company", "reddit_community", "reddit_search",
               "youtube_channel", "youtube_search", "instagram_hashtag", "instagram_profile"]


class SocialSourceIn(BaseModel):
    project_id: uuid.UUID
    kind: Kind
    url: str = Field(default="", max_length=1000)
    query: str = Field(default="", max_length=300)
    name: str = Field(default="", max_length=200)
    match_mode: Literal["terms", "brand"] = "terms"
    frequency_minutes: int | None = Field(default=None, ge=15, le=10080)


class SocialSourcePatch(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    enabled: bool | None = None
    match_mode: Literal["terms", "brand"] | None = None
    frequency_minutes: int | None = Field(default=None, ge=15, le=10080)


class SyncOut(BaseModel):
    id: uuid.UUID
    provider: str
    stage: str
    trigger: str
    status: str
    max_items: int | None
    items_fetched: int
    items_unreadable: int
    mentions_new: int
    mentions_known: int
    results_billed: int
    api_units: int
    provider_cost_usd: float | None
    error_category: str | None
    error: str | None
    created_at: datetime
    finished_at: datetime | None


class SocialSourceOut(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    kind: str
    platform: str
    provider: str
    url: str
    query: str
    name: str
    match_mode: str
    enabled: bool
    frequency_minutes: int | None
    coverage_status: str
    mentions_count: int
    last_synced_at: datetime | None
    next_sync_at: datetime | None
    last_error: str | None
    pending_comment_posts: int
    last_sync: SyncOut | None
    discovered_via: str
    auto_term: str | None


class PlatformUsage(BaseModel):
    metric: str
    used: int
    limit: int | None


class ProviderStatus(BaseModel):
    key: str
    configured: bool
    review_status: str
    allowed: bool
    note: str
    problem: str | None = None          # lasting refusal (free account, credits, key)
    problem_at: datetime | None = None


class SocialOverview(BaseModel):
    sources: list[SocialSourceOut]
    usage: list[PlatformUsage]
    providers: list[ProviderStatus]


# ------------------------------------------------------------------------------ output
def _sync_out(s: SourceSync) -> SyncOut:
    return SyncOut.model_validate(s, from_attributes=True)


def _out(db: Session, s: Source) -> SocialSourceOut:
    last = db.scalars(select(SourceSync).where(SourceSync.source_id == s.id,
                                               SourceSync.stage == "items")
                      .order_by(SourceSync.created_at.desc()).limit(1)).first()
    return SocialSourceOut(
        id=s.id, project_id=s.project_id, kind=s.kind, platform=platform_of(s.kind),
        provider="youtube" if s.kind in YOUTUBE_KINDS else "apify", url=s.url, query=s.query,
        name=s.name, match_mode=s.match_mode, enabled=s.enabled,
        frequency_minutes=s.frequency_minutes, coverage_status=s.coverage_status,
        mentions_count=s.mentions_count, last_synced_at=s.last_synced_at,
        next_sync_at=s.next_sync_at, last_error=s.last_error,
        pending_comment_posts=len((s.sync_state or {}).get("pending_comments") or []),
        last_sync=_sync_out(last) if last else None, discovered_via=s.discovered_via,
        auto_term=s.auto_term)


def _get(db: Session, ctx: AuthContext, source_id: uuid.UUID) -> Source:
    s = db.get(Source, source_id)
    if s is None or s.tenant_id != ctx.tenant_id or s.kind not in SOCIAL_KINDS:
        raise NotFound("Source not found")
    return s


def _providers(db: Session) -> list[ProviderStatus]:
    from app.connectors import health
    from app.connectors.serper import SerperConnector
    out = []
    # Serper: Google searches behind discovery and the web collection.
    for conn in (ApifyConnector(), YouTubeConnector(), SerperConnector()):
        perm = conn.check_permissions(db)
        pol = db.get(ConnectorPolicy, conn.key)
        h = health.get(db, conn.key) or {}
        out.append(ProviderStatus(
            key=conn.key, configured=conn.configured,
            review_status=pol.review_status if pol else "missing",
            allowed=perm.allowed and conn.configured,
            note=perm.reason if conn.configured else "not configured on this server",
            problem=h.get("problem"), problem_at=h.get("problem_at")))
    return out


# ------------------------------------------------------------------------------ routes
@router.get("/social-sources", response_model=SocialOverview)
def list_social(ctx: AuthContext = Depends(platform_tenant),
                db: Session = Depends(get_db),
                project_id: uuid.UUID | None = None) -> SocialOverview:
    from app.billing import usage as usage_mod
    from app.modules.billing.entitlements import plan_info
    stmt = select(Source).where(Source.tenant_id == ctx.tenant_id,
                                Source.kind.in_(SOCIAL_KINDS))
    if project_id:
        stmt = stmt.where(Source.project_id == project_id)
    rows = list(db.scalars(stmt.order_by(Source.created_at)))
    limits = plan_info(db, ctx.tenant_id).limits
    usage = [PlatformUsage(metric=m, used=usage_mod.this_month(db, m), limit=limits.get(k))
             for m, k in PLAN_KEY.items()]
    return SocialOverview(sources=[_out(db, s) for s in rows], usage=usage,
                          providers=_providers(db))


@router.post("/social-sources", response_model=SocialSourceOut, status_code=201)
def add_social(body: SocialSourceIn, request: Request,
               ctx: AuthContext = Depends(platform_tenant),
               db: Session = Depends(get_db)) -> SocialSourceOut:
    from app.modules.billing.entitlements import ensure_active, ensure_frequency
    ensure_active(db, ctx.tenant_id)
    project = db.get(MonitoringProject, body.project_id)
    if project is None or project.tenant_id != ctx.tenant_id:
        raise NotFound("Monitoring project not found")
    if body.frequency_minutes is not None:
        ensure_frequency(db, ctx.tenant_id, body.frequency_minutes)
    if body.kind in QUERY_KINDS and not (body.query or body.url).strip():
        raise AppError("A search query or name is required", code="invalid_query",
                       status_code=422)
    get_limiter().hit(f"social:add:{ctx.tenant_id}", 60, 3600)
    url, query = normalize(body.kind, body.url, body.query)
    youtube = body.kind in YOUTUBE_KINDS
    src = Source(id=uuid.uuid4(), tenant_id=ctx.tenant_id, kind=body.kind, url=url,
                 domain=urlsplit(url).hostname.removeprefix("www.") if urlsplit(url).hostname
                 else "", name=body.name.strip(),
                 category="video" if youtube or body.kind.startswith("tiktok") else "social",
                 connector="youtube" if youtube else "apify", discovered_via="manual",
                 coverage_status="PARTIALLY_AVAILABLE", project_id=project.id,
                 match_mode=body.match_mode, query=query,
                 frequency_minutes=body.frequency_minutes, next_sync_at=datetime.now(UTC),
                 sync_state={})
    db.add(src)
    try:
        db.flush()
    except IntegrityError as e:
        db.rollback()
        raise Conflict("This source is already followed by this project",
                       code="duplicate") from e
    record(db, tenant_id=ctx.tenant_id, actor_user_id=ctx.user_id, action="social_source.added",
           target_type="source", target_id=src.id,
           meta={"kind": src.kind, "url": url, "project_id": str(project.id),
                 "match_mode": src.match_mode}, request=request)
    db.commit()
    return _out(db, src)


@router.patch("/social-sources/{source_id}", response_model=SocialSourceOut)
def update_social(source_id: uuid.UUID, body: SocialSourcePatch, request: Request,
                  ctx: AuthContext = Depends(platform_tenant),
                  db: Session = Depends(get_db)) -> SocialSourceOut:
    from app.modules.billing.entitlements import ensure_frequency
    src = _get(db, ctx, source_id)
    changes = body.model_dump(exclude_unset=True)
    if changes.get("frequency_minutes") is not None:
        ensure_frequency(db, ctx.tenant_id, changes["frequency_minutes"])
    for k, v in changes.items():
        setattr(src, k, v.strip() if isinstance(v, str) else v)
    if "enabled" in changes and (src.sync_state or {}).get("auto_disabled"):
        src.sync_state = {k: v for k, v in src.sync_state.items() if k != "auto_disabled"}
    if changes.get("enabled") is True and src.next_sync_at is None:
        src.next_sync_at = datetime.now(UTC)
    src.updated_at = datetime.now(UTC)
    record(db, tenant_id=ctx.tenant_id, actor_user_id=ctx.user_id,
           action="social_source.updated", target_type="source", target_id=src.id,
           meta={"fields": sorted(changes)}, request=request)
    db.commit()
    return _out(db, src)


@router.delete("/social-sources/{source_id}", status_code=204)
def delete_social(source_id: uuid.UUID, request: Request,
                  ctx: AuthContext = Depends(platform_tenant),
                  db: Session = Depends(get_db)) -> Response:
    src = _get(db, ctx, source_id)
    if src.auto_term is not None:           # not recreated by the automatic searches
        from app.social.auto import remember_deleted
        project = db.get(MonitoringProject, src.project_id)
        if project is not None:
            remember_deleted(project, src)
    record(db, tenant_id=ctx.tenant_id, actor_user_id=ctx.user_id,
           action="social_source.deleted", target_type="source", target_id=src.id,
           meta={"kind": src.kind, "url": src.url}, request=request)
    db.delete(src)          # mentions stay (source_id becomes NULL); sync history goes
    db.commit()
    return Response(status_code=204)


@router.post("/social-sources/{source_id}/sync", status_code=202)
def sync_now(source_id: uuid.UUID, request: Request,
             ctx: AuthContext = Depends(platform_tenant),
             db: Session = Depends(get_db)) -> dict[str, str]:
    from app.modules.billing.entitlements import ensure_active
    from app.social.sync import queue_manual
    src = _get(db, ctx, source_id)
    ensure_active(db, ctx.tenant_id)
    if not src.enabled:
        raise AppError("This source is disabled", code="source_disabled", status_code=409)
    # A run that has not answered well past the maximum wait (worker stopped, job lost) is
    # closed as a timeout so it can never block the source.
    now = datetime.now(UTC)
    stale_before = now - timedelta(minutes=get_settings().apify_max_wait_minutes + 15)
    busy = False
    for r in db.scalars(select(SourceSync).where(
            SourceSync.source_id == src.id, SourceSync.status.in_(("queued", "running")))):
        if (r.started_at or r.created_at) < stale_before:
            r.status, r.finished_at, r.error_category = "failed", now, "timeout"
            r.error = "no result from the collection worker; closed"
        else:
            busy = True
    if busy:
        raise Conflict("A synchronisation is already running", code="sync_running")
    get_limiter().hit(f"social:sync:{src.id}", 6, 3600)
    queue_manual(db, src)
    record(db, tenant_id=ctx.tenant_id, actor_user_id=ctx.user_id,
           action="social_source.sync_requested", target_type="source", target_id=src.id,
           meta={"kind": src.kind, "metric": metric_of(src.kind)}, request=request)
    db.commit()
    return {"status": "queued"}


@router.get("/social-sources/{source_id}/syncs", response_model=list[SyncOut])
def list_syncs(source_id: uuid.UUID, ctx: AuthContext = Depends(platform_tenant),
               db: Session = Depends(get_db),
               limit: int = Query(default=20, ge=1, le=100)) -> list[SyncOut]:
    src = _get(db, ctx, source_id)
    rows = db.scalars(select(SourceSync).where(SourceSync.source_id == src.id)
                      .order_by(SourceSync.created_at.desc()).limit(limit))
    return [_sync_out(s) for s in rows]
