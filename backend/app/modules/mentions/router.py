"""Collected mentions with full provenance and language analysis; human corrections are
stored beside the AI output, never over it."""

import csv
import io
import json
import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import Select, and_, func, not_, or_, select, text
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, require
from app.core.config import get_settings
from app.core.errors import AppError, NotFound
from app.core.rate_limit import get_limiter
from app.db.models import Brand, Mention, MentionAnalysis, MonitoringProject, Source
from app.db.session import get_db
from app.jobs.queue import enqueue
from app.modules.audit.service import record
from app.modules.mentions.present import SOCIAL_VERIFICATIONS, client_view
from app.nlp.prompts import INTENTS
from app.nlp.service import effective

router = APIRouter(prefix="/mentions", tags=["mentions"])

Verification = Literal["verified_on_page", "snippet_only", "not_found_on_page",
                       "page_unavailable", "blocked_by_robots", "feed_item",
                       "pending_render", "blocked_by_challenge",
                       "scanner_validated", "scanner_unvalidated", "social_record",
                       "provider_record", "platform_api_record"]


class MentionOut(BaseModel):
    id: uuid.UUID
    brand_id: uuid.UUID
    brand_name: str
    project_id: uuid.UUID | None
    entity_type: str
    entity_name: str
    url: str
    domain: str
    title: str
    original_text: str
    matched_terms: list[str]
    publisher: str | None
    published_at: datetime | None
    published_at_source: str | None
    collected_at: datetime
    last_seen_at: datetime
    seen_count: int
    collection_method: str
    verification_status: str
    is_repost: bool
    language: str | None
    analysed: bool          # True only when the AI analysis completed
    connector: str
    platform: str | None = None
    content_type: str | None = None
    parent_mention_id: uuid.UUID | None = None
    engagement: dict[str, int] | None = None     # as returned: interactions, not people
    author_url: str | None = None
    geo: str = "unknown"                 # dz | foreign | unknown
    relevance: str = "ok"                # ok, or why it was set aside (relevance.py)
    set_aside: bool = False              # hidden from counts (rule or human decision)
    analysis: dict[str, Any]
    tags: list[dict[str, str]] = []      # analytics drill-down only (0024)


class MentionDetail(MentionOut):
    snippet: str
    canonical_url: str
    connector_version: str
    content_hash: str
    duplicate_of: uuid.UUID | None
    source: dict[str, Any] | None
    project_name: str | None
    provider_fields: dict[str, Any]
    annotators: list[Any]
    models: dict[str, Any]


class MentionPage(BaseModel):
    items: list[MentionOut]
    total: int
    limit: int
    offset: int


def _base(ctx: AuthContext) -> Select:
    return (select(Mention, Brand.name, MentionAnalysis)
            .join(Brand, Brand.id == Mention.brand_id)
            .outerjoin(MentionAnalysis, MentionAnalysis.mention_id == Mention.id)
            .where(Mention.tenant_id == ctx.tenant_id))


_sent = func.coalesce(MentionAnalysis.corrected_sentiment, MentionAnalysis.sentiment)
_about = func.coalesce(MentionAnalysis.corrected_about_target, MentionAnalysis.about_target)
# Set aside by relevance.py unless a human restored it, hidden by a human, or judged not about
# the brand by the AI: exactly what the figures leave out (analytics/filters.py, VISIBLE).
_human = func.coalesce(MentionAnalysis.corrected_about_target, "")
_visible = and_(or_(Mention.relevance == "ok", _human == "yes"),
                func.coalesce(_about, "yes") != "no")


def _filtered(ctx: AuthContext, brand_id, project_id, entity_type, verification, domain,  # noqa: ANN001
              since, until, q, include_reposts, sentiment=None, language=None,
              status="kept", zone=None) -> Select:
    stmt = _base(ctx)
    if status == "kept":
        stmt = stmt.where(_visible)
    elif status == "set_aside":
        stmt = stmt.where(not_(_visible))
    if zone:                    # one or several zones (none: every zone)
        stmt = stmt.where(Mention.geo.in_(list(zone)))
    if sentiment:
        stmt = stmt.where(_sent == sentiment)
    if language:
        stmt = stmt.where(or_(MentionAnalysis.language == language,
                              (MentionAnalysis.language.is_(None))
                              & (MentionAnalysis.heuristic_language == language)))
    if brand_id:
        stmt = stmt.where(Mention.brand_id == brand_id)
    if project_id:
        stmt = stmt.where(Mention.project_id == project_id)
    if entity_type:
        stmt = stmt.where(Mention.entity_type == entity_type)
    if verification == "social_record":         # what the client sees for social posts
        stmt = stmt.where(Mention.verification_status.in_(SOCIAL_VERIFICATIONS))
    elif verification:
        stmt = stmt.where(Mention.verification_status == verification)
    if domain:
        stmt = stmt.where(Mention.domain == domain.lower())
    if since:
        stmt = stmt.where(func.coalesce(Mention.published_at, Mention.collected_at) >= since)
    if until:
        stmt = stmt.where(func.coalesce(Mention.published_at, Mention.collected_at) < until)
    if q:
        like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        stmt = stmt.where(Mention.title.ilike(like) | Mention.original_text.ilike(like))
    if not include_reposts:
        stmt = stmt.where(Mention.duplicate_of.is_(None))
    return stmt


def _out(m: Mention, brand_name: str, a: MentionAnalysis | None = None, *,
         team: bool = False) -> MentionOut:
    """`team`: for the console. A client is never told that the AynPulse team corrected or
    restored something: it only sees the result (decision of 2027-01-01)."""
    v = client_view(m)
    labels = effective(a)
    if not team:
        labels.pop("corrected", None)
    return MentionOut(
        id=m.id, brand_id=m.brand_id, brand_name=brand_name, project_id=m.project_id,
        entity_type=m.entity_type, entity_name=m.entity_name, url=v["url"], domain=v["domain"],
        title=m.title, original_text=m.original_text, matched_terms=list(m.matched_terms or []),
        publisher=m.publisher, published_at=m.published_at,
        published_at_source=v["published_at_source"], collected_at=m.collected_at,
        last_seen_at=m.last_seen_at, seen_count=m.seen_count,
        collection_method=v["collection_method"], verification_status=v["verification_status"],
        is_repost=m.duplicate_of is not None,
        language=(a.language or a.heuristic_language) if a else None,
        analysed=bool(a and a.status == "done"), analysis=labels,
        connector=v["connector"], platform=v["platform"], content_type=m.content_type,
        parent_mention_id=m.parent_mention_id, engagement=m.engagement,
        author_url=m.author_url, geo=m.geo,
        relevance=m.relevance if team else "ok",
        set_aside=_is_set_aside(m, a))


def _is_set_aside(m: Mention, a: MentionAnalysis | None) -> bool:
    human = a.corrected_about_target if a else None
    about = (human or a.about_target) if a else None
    return (m.relevance != "ok" and human != "yes") or about == "no"


Status = Literal["kept", "set_aside", "all"]


class Filters:
    """What a client may ask for. Mentions set aside are for the AynPulse team only: the client
    has no way to list, open or export them (decision of 2027-01-01)."""

    def __init__(self, brand_id: uuid.UUID | None = None, project_id: uuid.UUID | None = None,
                 entity_type: Literal["brand", "product", "competitor"] | None = None,
                 verification: Verification | None = None,
                 domain: str | None = Query(default=None, max_length=255),
                 since: datetime | None = None, until: datetime | None = None,
                 q: str | None = Query(default=None, max_length=200),
                 include_reposts: bool = False,
                 sentiment: Literal["positive", "negative", "neutral", "mixed",
                                    "UNCERTAIN"] | None = None,
                 language: Literal["ar-DZ", "ar", "fr", "en", "kab", "mixed", "other",
                                   "UNCERTAIN"] | None = None,
                 zone: list[Literal["dz", "unknown", "foreign"]] | None = Query(default=None)
                 ) -> None:
        self.args = (brand_id, project_id, entity_type, verification, domain, since, until, q,
                     include_reposts, sentiment, language)
        self.zone = zone


@router.get("", response_model=MentionPage)
def list_mentions(ctx: AuthContext = Depends(require("mentions:read")),
                  db: Session = Depends(get_db), f: Filters = Depends(),
                  limit: int = Query(default=25, ge=1, le=100),
                  offset: int = Query(default=0, ge=0, le=100_000)) -> MentionPage:
    return page_of(db, filtered(ctx, f), limit, offset)


def filtered(ctx: AuthContext, f: Filters, status: Status = "kept") -> Select:
    return _filtered(ctx, *f.args, status=status, zone=f.zone)


def page_of(db: Session, stmt: Select, limit: int, offset: int, *,
            team: bool = False) -> MentionPage:
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(stmt.order_by(
        func.coalesce(Mention.published_at, Mention.collected_at).desc(), Mention.id)
        .limit(limit).offset(offset)).all()
    return MentionPage(items=[_out(m, bn, a, team=team) for m, bn, a in rows], total=total,
                       limit=limit, offset=offset)


def _cell(v: object) -> str:
    """Neutralise spreadsheet formulas (CSV injection): third-party text is untrusted."""
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


@router.get("/export.csv")
def export_mentions(ctx: AuthContext = Depends(require("mentions:read")),
                    db: Session = Depends(get_db), f: Filters = Depends()) -> Response:
    rows = db.execute(filtered(ctx, f).order_by(Mention.collected_at.desc())
                      .limit(5000)).all()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["collected_at", "published_at", "brand", "entity_type",
                "entity", "domain", "url", "title", "excerpt", "matched_terms",
                "is_repost", "language", "sentiment", "sarcasm",
                "intents"])
    for m, bn, a in rows:
        e = effective(a)
        v = client_view(m)
        w.writerow([_cell(x) for x in (
            m.collected_at.isoformat(), m.published_at.isoformat() if m.published_at else "",
            bn, m.entity_type, m.entity_name, v["domain"],
            v["url"], m.title, m.original_text, "; ".join(m.matched_terms or []),
            "yes" if m.duplicate_of else "no",
            (a.language or a.heuristic_language) if a else "", e.get("sentiment") or "",
            e.get("sarcasm") or "", "; ".join(e.get("intents") or []))])
    return Response("﻿" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"content-disposition": 'attachment; filename="mentions.csv"'})


@router.get("/{mention_id}", response_model=MentionDetail)
def get_mention(mention_id: uuid.UUID, ctx: AuthContext = Depends(require("mentions:read")),
                db: Session = Depends(get_db)) -> MentionDetail:
    return detail(db, _base(ctx).where(Mention.id == mention_id, _visible))


def detail(db: Session, stmt: Select, *, team: bool = False) -> MentionDetail:
    row = db.execute(stmt).one_or_none()
    if row is None:
        raise NotFound("Mention not found")
    m, bn, a = row
    src = db.get(Source, m.source_id) if m.source_id else None
    proj = db.get(MonitoringProject, m.project_id) if m.project_id else None
    v = client_view(m)
    return MentionDetail(
        **_out(m, bn, a, team=team).model_dump(), snippet=m.snippet,
        canonical_url=v["canonical_url"],
        connector_version=v["connector_version"],
        content_hash=m.content_hash, duplicate_of=m.duplicate_of,
        source={"id": str(src.id), "kind": src.kind, "domain": src.domain, "name": src.name,
                "coverage_status": src.coverage_status} if src else None,
        project_name=proj.name if proj else None, provider_fields=v["raw"],
        annotators=list(a.annotators or []) if a and team else [],
        models=dict(a.models or {}) if a and team else {})


class CorrectionIn(BaseModel):
    sentiment: Literal["positive", "negative", "neutral", "mixed"] | None = None
    sarcasm: Literal["yes", "no"] | None = None
    about_target: Literal["yes", "no"] | None = None
    intents: list[str] | None = Field(default=None, max_length=10)


def correct_analysis(mention_id: uuid.UUID, body: CorrectionIn, request: Request,
                     ctx: AuthContext, db: Session) -> MentionDetail:
    """Human correction. Stored beside the AI output (never overwrites it); feeds the training
    corpus if the organization opted in. Never feeds the gold test set.

    `about_target` sets a mention aside or restores it. AynPulse team only: reached from the
    console (`app/modules/admin/mentions.py`), never from the client's space."""
    row = db.execute(_base(ctx).where(Mention.id == mention_id)).one_or_none()
    if row is None:
        raise NotFound("Mention not found")
    m, _, a = row
    if body.intents is not None and not set(body.intents) <= set(INTENTS):
        raise AppError("Unknown intent", code="validation_error", status_code=422)
    if a is None:
        a = MentionAnalysis(mention_id=m.id, tenant_id=ctx.tenant_id, status="pending")
        db.add(a)
    changes = body.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(a, f"corrected_{k}", v)
    a.corrected_by, a.corrected_at = ctx.user_id, datetime.now(UTC)
    db.flush()
    if body.about_target is not None:
        # Its comments follow the post (relevance.py: "parent").
        from app.collection.relevance import assess
        # Its whole thread: comments, then their replies.
        children: list[uuid.UUID] = []
        level = [m.id]
        for _ in range(4):
            level = list(db.scalars(select(Mention.id).where(
                Mention.tenant_id == ctx.tenant_id, Mention.parent_mention_id.in_(level))))
            if not level:
                break
            children += level
        if children:
            db.flush()
            assess(db, ctx.tenant_id, m.brand_id, children)
    if body.about_target == "yes" and a.status != "done":
        # Restored by a human: analyse it now (it was skipped while set aside).
        enqueue(db, "nlp.analyze", {"mention_ids": [str(m.id)]}, tenant_id=ctx.tenant_id,
                max_attempts=3)
    eff = effective(a)
    labels = {k: eff[k] for k in ("sentiment", "sarcasm", "about_target", "intents")}
    db.execute(text("SELECT corpus_add_correction(:m, CAST(:l AS jsonb))"),
               {"m": m.id, "l": json.dumps(labels)})
    record(db, tenant_id=ctx.tenant_id, actor_user_id=ctx.user_id,
           action="platform.mention_corrected",
           target_type="mention", target_id=m.id, meta={"fields": sorted(changes)},
           request=request)
    db.commit()
    return detail(db, _base(ctx).where(Mention.id == mention_id), team=True)


def analyze_backlog(request: Request, ctx: AuthContext, db: Session) -> dict[str, int]:
    get_limiter().hit(f"nlp:backlog:{ctx.tenant_id}", 6, 3600)
    queued = queue_backlog(db, ctx.tenant_id)
    record(db, tenant_id=ctx.tenant_id, actor_user_id=ctx.user_id,
           action="platform.analysis_queued", target_type="tenant", target_id=ctx.tenant_id,
           meta={"queued": queued}, request=request)
    db.commit()
    return {"queued": queued}


def queue_backlog(db: Session, tenant_id: uuid.UUID) -> int:
    """Mentions without an analysis, or whose analysis failed or was blocked (500 at most)."""
    ids = [str(i) for i in db.scalars(
        select(Mention.id).outerjoin(MentionAnalysis, MentionAnalysis.mention_id == Mention.id)
        .where(Mention.tenant_id == tenant_id,
               or_(MentionAnalysis.mention_id.is_(None),
                   MentionAnalysis.status.in_(["pending", "failed", "not_configured",
                                               "blocked_by_policy"])))
        .order_by(Mention.collected_at.desc()).limit(500))]
    size = get_settings().nlp_batch_size
    for i in range(0, len(ids), size):
        enqueue(db, "nlp.analyze", {"mention_ids": ids[i:i + size]}, tenant_id=tenant_id,
                max_attempts=3)
    return len(ids)
