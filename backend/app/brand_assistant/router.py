"""Brand assistant API (docs/brand-assistant.md).

draft (generating → ready | failed) → the client edits it → submitted → approved (the catalog
is created) or rejected (back to the client, with a note). Starting a draft uses the plan's
`max_brand_assistant_runs_per_day`, not the monthly AI calls. Approving needs
`catalog:approve` (the organization's owner and administrators) and applies every plan limit
before writing anything: all or nothing.
"""

import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, require
from app.collection.relevance import reassess_later
from app.core.errors import AppError, NotFound
from app.db.models import (
    Brand,
    BrandAlias,
    BrandKeyword,
    CatalogDraft,
    Competitor,
    MonitoringProject,
    Product,
    Sector,
    SectorCatalog,
)
from app.db.session import get_db
from app.jobs.queue import enqueue
from app.modules.audit.service import record
from app.modules.billing.entitlements import ensure_active, ensure_capacity

router = APIRouter(prefix="/brand-assistant", tags=["brand-assistant"])

Status = Literal["generating", "ready", "failed", "submitted", "approved", "rejected"]


# ------------------------------------------------------------------ shapes
class Spelling(BaseModel):
    alias: str = Field(min_length=1, max_length=200)
    script: Literal["latin", "arabic", "arabizi"]
    kind: Literal["transliteration", "misspelling", "abbreviation", "alias"]


class Item(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    sector_id: uuid.UUID | None = None
    aliases: list[Spelling] = Field(default_factory=list, max_length=30)
    confidence: Literal["high", "medium", "low"] = "high"
    sources: list[str] = Field(default_factory=list, max_length=10)
    verify: bool = False
    selected: bool = True

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("empty name")
        return v


class Word(BaseModel):
    word: str = Field(min_length=1, max_length=200)
    reason: str = Field(default="", max_length=300)
    selected: bool = True


class Parent(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    aliases: list[Spelling] = Field(default_factory=list, max_length=30)


class SearchInfo(BaseModel):
    queries: int = 0
    results: int = 0
    state: str = Field(default="ok", max_length=40)   # ok | not_configured | rate_limited…


class Proposal(BaseModel):
    search: SearchInfo | None = None                   # how the web search went (read-only)
    parent: Parent
    sectors: list[uuid.UUID] = Field(default_factory=list, max_length=60)
    products: list[Item] = Field(default_factory=list, max_length=100)
    competitors: list[Item] = Field(default_factory=list, max_length=100)
    context: list[Word] = Field(default_factory=list, max_length=50)
    exclude: list[Word] = Field(default_factory=list, max_length=50)


class DraftIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    own_brands: list[str] = Field(default_factory=list, max_length=30)
    brand_id: uuid.UUID | None = None      # enrich an existing brand instead of creating one


class DraftOut(BaseModel):
    id: uuid.UUID
    brand_id: uuid.UUID | None
    name: str
    own_brands: list[str]
    status: Status
    proposal: Proposal | None
    evidence: list[dict]
    error: str | None
    review_note: str
    created_at: datetime
    submitted_at: datetime | None
    reviewed_at: datetime | None
    monitoring: bool | None = None       # approved: does the brand have an active project?


class ReviewIn(BaseModel):
    note: str = Field(default="", max_length=2000)


def _out(d: CatalogDraft) -> DraftOut:
    return DraftOut(id=d.id, brand_id=d.brand_id, name=d.name, own_brands=list(d.own_brands or []),
                    status=d.status,  # type: ignore[arg-type]
                    proposal=Proposal.model_validate(d.proposal) if d.proposal else None,
                    evidence=list(d.evidence or []), error=d.error, review_note=d.review_note,
                    created_at=d.created_at, submitted_at=d.submitted_at,
                    reviewed_at=d.reviewed_at)


def _with_monitoring(db: Session, d: CatalogDraft) -> DraftOut:
    out = _out(d)
    if d.status == "approved" and d.brand_id:
        out.monitoring = bool(db.scalar(select(MonitoringProject.id).where(
            MonitoringProject.brand_id == d.brand_id, MonitoringProject.status == "active")))
    return out


def _draft(db: Session, ctx: AuthContext, draft_id: uuid.UUID) -> CatalogDraft:
    d = db.get(CatalogDraft, draft_id)
    if d is None or d.tenant_id != ctx.tenant_id:
        raise NotFound("Draft not found")
    return d


def _state(d: CatalogDraft, *allowed: str) -> None:
    if d.status not in allowed:
        raise AppError(f"This draft is {d.status}", code="invalid_state", status_code=409)


# ------------------------------------------------------------------ endpoints
@router.post("/drafts", response_model=DraftOut, status_code=202)
def start(body: DraftIn, request: Request, ctx: AuthContext = Depends(require("brands:write")),
          db: Session = Depends(get_db)) -> DraftOut:
    """Start a draft; the search and the AI run in the background (poll GET /drafts/{id})."""
    ensure_active(db, ctx.tenant_id)
    ensure_capacity(db, ctx.tenant_id, "max_brand_assistant_runs_per_day")
    name = " ".join(body.name.split())
    if body.brand_id is not None:
        b = db.get(Brand, body.brand_id)
        if b is None or b.tenant_id != ctx.tenant_id:
            raise NotFound("Brand not found")
        name = b.name
    own, seen = [], {name.casefold()}
    for x in body.own_brands:
        x = " ".join(x.split())[:200]
        if x and x.casefold() not in seen:
            seen.add(x.casefold())
            own.append(x)
    d = CatalogDraft(tenant_id=ctx.tenant_id, brand_id=body.brand_id, name=name, own_brands=own,
                     created_by=ctx.user_id)
    db.add(d)
    db.flush()
    enqueue(db, "catalog.assist", {"draft_id": str(d.id)}, tenant_id=ctx.tenant_id,
            max_attempts=2)
    record(db, tenant_id=ctx.tenant_id, actor_user_id=ctx.user_id,
           action="brand_assistant.started", target_type="catalog_draft", target_id=d.id,
           meta={"name": name}, request=request)
    db.commit()
    return _out(d)


@router.get("/drafts", response_model=list[DraftOut])
def list_drafts(ctx: AuthContext = Depends(require("brands:read")),
                db: Session = Depends(get_db)) -> list[DraftOut]:
    return [_out(d) for d in db.scalars(
        select(CatalogDraft).where(CatalogDraft.tenant_id == ctx.tenant_id)
        .order_by(CatalogDraft.created_at.desc()).limit(50))]


@router.get("/drafts/{draft_id}", response_model=DraftOut)
def get_draft(draft_id: uuid.UUID, ctx: AuthContext = Depends(require("brands:read")),
              db: Session = Depends(get_db)) -> DraftOut:
    return _with_monitoring(db, _draft(db, ctx, draft_id))


@router.put("/drafts/{draft_id}", response_model=DraftOut)
def edit(draft_id: uuid.UUID, body: Proposal, ctx: AuthContext = Depends(require("brands:write")),
         db: Session = Depends(get_db)) -> DraftOut:
    """The client's corrections: the whole proposal, as shown."""
    d = _draft(db, ctx, draft_id)
    _state(d, "ready", "rejected")
    refs = set(db.scalars(select(SectorCatalog.id)))
    for sid in (*body.sectors, *(i.sector_id for i in (*body.products, *body.competitors))):
        if sid is not None and sid not in refs:
            raise AppError("Unknown sector", code="validation_error", status_code=422)
    d.proposal = body.model_dump(mode="json")
    d.status = "ready"
    d.updated_at = datetime.now(UTC)
    db.commit()
    return _out(d)


@router.post("/drafts/{draft_id}/submit", response_model=DraftOut)
def submit(draft_id: uuid.UUID, request: Request,
           ctx: AuthContext = Depends(require("brands:write")),
           db: Session = Depends(get_db)) -> DraftOut:
    d = _draft(db, ctx, draft_id)
    _state(d, "ready", "rejected")
    d.status, d.submitted_by, d.submitted_at = "submitted", ctx.user_id, datetime.now(UTC)
    record(db, tenant_id=ctx.tenant_id, actor_user_id=ctx.user_id,
           action="brand_assistant.submitted", target_type="catalog_draft", target_id=d.id,
           request=request)
    db.commit()
    return _out(d)


@router.post("/drafts/{draft_id}/reject", response_model=DraftOut)
def reject(draft_id: uuid.UUID, body: ReviewIn, request: Request,
           ctx: AuthContext = Depends(require("catalog:approve")),
           db: Session = Depends(get_db)) -> DraftOut:
    d = _draft(db, ctx, draft_id)
    _state(d, "submitted")
    d.status, d.review_note = "rejected", body.note
    d.reviewed_by, d.reviewed_at = ctx.user_id, datetime.now(UTC)
    record(db, tenant_id=ctx.tenant_id, actor_user_id=ctx.user_id,
           action="brand_assistant.rejected", target_type="catalog_draft", target_id=d.id,
           request=request)
    db.commit()
    return _out(d)


@router.post("/drafts/{draft_id}/approve", response_model=DraftOut)
def approve(draft_id: uuid.UUID, body: ReviewIn, request: Request,
            ctx: AuthContext = Depends(require("catalog:approve")),
            db: Session = Depends(get_db)) -> DraftOut:
    """Create the catalog from the draft: brand, spellings, sectors, products, competitors,
    context and exclusion words. Existing items are completed, not duplicated."""
    d = _draft(db, ctx, draft_id)
    _state(d, "submitted")
    ensure_active(db, ctx.tenant_id)
    p = Proposal.model_validate(d.proposal)
    counts = apply(db, ctx.tenant_id, d, p, user_id=ctx.user_id)
    counts["project"] = start_monitoring(db, ctx.tenant_id, d.brand_id,  # type: ignore[arg-type]
                                         user_id=ctx.user_id)
    d.status, d.review_note = "approved", body.note
    d.reviewed_by, d.reviewed_at = ctx.user_id, datetime.now(UTC)
    record(db, tenant_id=ctx.tenant_id, actor_user_id=ctx.user_id,
           action="brand_assistant.approved", target_type="catalog_draft", target_id=d.id,
           meta=counts, request=request)
    reassess_later(db, ctx.tenant_id, d.brand_id)  # type: ignore[arg-type]
    db.commit()
    return _with_monitoring(db, d)


# ------------------------------------------------------------------ approval
DEFAULT_FREQUENCY = 360          # minutes; raised to the plan's minimum if needed


def start_monitoring(db: Session, tenant_id: uuid.UUID, brand_id: uuid.UUID, *,
                     user_id: uuid.UUID | None) -> int:
    """A brand without a monitoring project gets one, so monitoring starts at approval.
    Returns 1 if created. When the plan has no room for another project, the approval still
    succeeds and the brand page offers to create one (0)."""
    from app.modules.billing.entitlements import PlanLimitReached, _limit
    from app.social.auto import reconcile
    if db.scalar(select(MonitoringProject.id).where(MonitoringProject.brand_id == brand_id)):
        return 0
    try:
        ensure_capacity(db, tenant_id, "max_monitoring_projects")
    except PlanLimitReached:
        return 0
    floor = _limit(db, tenant_id, "min_frequency_minutes") or 0
    brand = db.get(Brand, brand_id)
    p = MonitoringProject(tenant_id=tenant_id, brand_id=brand_id,
                          name=f"Veille {brand.name}"[:200] if brand else "Veille",
                          status="active", frequency_minutes=max(DEFAULT_FREQUENCY, floor),
                          include_competitors=True, languages=["fr", "ar"], created_by=user_id,
                          next_run_at=datetime.now(UTC))
    db.add(p)
    db.flush()
    reconcile(db, p)
    return 1


def _script(alias: str, script: str) -> str:
    return script if script in ("latin", "arabic", "arabizi") else "other"


def apply(db: Session, tenant_id: uuid.UUID, d: CatalogDraft, p: Proposal, *,
          user_id: uuid.UUID | None) -> dict[str, int]:
    """Write the approved proposal. Plan limits are checked item by item inside the same
    transaction: if one is reached, nothing is saved (PlanLimitReached)."""
    counts = dict.fromkeys(("brand", "aliases", "sectors", "products", "competitors",
                            "keywords"), 0)
    if d.brand_id is not None:
        b = db.get(Brand, d.brand_id)
        if b is None or b.tenant_id != tenant_id:
            raise NotFound("Brand not found")
    else:
        existing = db.scalars(select(Brand).where(Brand.tenant_id == tenant_id,
                                                  func.lower(Brand.name) == p.parent.name.lower())
                              ).one_or_none()
        if existing is not None:
            b = existing
        else:
            ensure_capacity(db, tenant_id, "max_brands")
            ensure_capacity(db, tenant_id, "max_tracked_names")
            b = Brand(tenant_id=tenant_id, name=p.parent.name, created_by=user_id)
            db.add(b)
            db.flush()
            counts["brand"] = 1
        d.brand_id = b.id

    have = {a.casefold() for a in db.scalars(select(BrandAlias.alias).where(
        BrandAlias.brand_id == b.id))} | {b.name.casefold()}
    for s in p.parent.aliases:
        if s.alias.casefold() not in have:
            have.add(s.alias.casefold())
            db.add(BrandAlias(tenant_id=tenant_id, brand_id=b.id, alias=s.alias,
                              script=_script(s.alias, s.script), kind=s.kind))
            counts["aliases"] += 1

    # Sectors: those chosen, and those of the selected items.
    chosen = [i for i in (*p.products, *p.competitors) if i.selected]
    wanted = list(dict.fromkeys([*p.sectors, *(i.sector_id for i in chosen if i.sector_id)]))
    mine = {s.catalog_id: s.id for s in db.scalars(select(Sector).where(Sector.brand_id == b.id))}
    for cid in wanted:
        if cid in mine:
            continue
        ref = db.get(SectorCatalog, cid)
        if ref is None:
            raise AppError("Unknown sector", code="validation_error", status_code=422)
        s = Sector(tenant_id=tenant_id, brand_id=b.id, name=ref.name_fr[:100], catalog_id=ref.id)
        db.add(s)
        db.flush()
        mine[cid] = s.id
        counts["sectors"] += 1

    def merge(obj: Product | Competitor, item: Item) -> None:
        known = {a.casefold() for a in obj.aliases or []} | {obj.name.casefold()}
        extra = [s.alias for s in item.aliases if s.alias.casefold() not in known]
        if extra:
            obj.aliases = [*(obj.aliases or []), *extra][:50]
        if obj.sector_id is None and item.sector_id:
            obj.sector_id = mine.get(item.sector_id)

    products = {x.name.casefold(): x for x in db.scalars(
        select(Product).where(Product.brand_id == b.id))}
    for item in p.products:
        if not item.selected:
            continue
        if item.name.casefold() in products:
            merge(products[item.name.casefold()], item)
            continue
        ensure_capacity(db, tenant_id, "max_tracked_names")
        obj = Product(tenant_id=tenant_id, brand_id=b.id, name=item.name,
                      aliases=list(dict.fromkeys(s.alias for s in item.aliases))[:50],
                      sector_id=mine.get(item.sector_id) if item.sector_id else None)
        db.add(obj)
        db.flush()
        products[item.name.casefold()] = obj
        counts["products"] += 1

    rivals = {x.name.casefold(): x for x in db.scalars(
        select(Competitor).where(Competitor.brand_id == b.id))}
    for item in p.competitors:
        if not item.selected:
            continue
        if item.name.casefold() in rivals:
            merge(rivals[item.name.casefold()], item)
            continue
        sector = mine.get(item.sector_id) if item.sector_id else None
        ensure_capacity(db, tenant_id, "max_competitors_per_brand", brand_id=b.id)
        ensure_capacity(db, tenant_id, "max_competitors_per_sector", brand_id=b.id,
                        sector_id=sector)
        obj = Competitor(tenant_id=tenant_id, brand_id=b.id, name=item.name,
                         aliases=list(dict.fromkeys(s.alias for s in item.aliases))[:50],
                         sector_id=sector)
        db.add(obj)
        db.flush()
        rivals[item.name.casefold()] = obj
        counts["competitors"] += 1

    words = {(k.kind, k.expression.casefold()) for k in db.scalars(
        select(BrandKeyword).where(BrandKeyword.brand_id == b.id))}
    for kind, items in (("context", p.context), ("exclude", p.exclude)):
        for w in items:
            word = " ".join(w.word.split())[:200]
            if not w.selected or not word or (kind, word.casefold()) in words:
                continue
            ensure_capacity(db, tenant_id, "max_keywords_per_brand", brand_id=b.id)
            db.add(BrandKeyword(tenant_id=tenant_id, brand_id=b.id, expression=word, kind=kind))
            db.flush()
            words.add((kind, word.casefold()))
            counts["keywords"] += 1
    return counts
