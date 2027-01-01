"""The organization's own markers on its data (docs/analytics.md, phase P6):
- tags on mentions ("to handle", "press"…), usable as an analytics filter and dimension;
- dated event annotations ("campaign launch"), drawn on the charts.
Tenant-scoped (RLS); writing events needs `nlp:correct`. Tags
are handled by the AynPulse team from the console (app/modules/admin/mentions.py).
"""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, require
from app.core.errors import Conflict, NotFound
from app.db.models import AnalyticsEvent, Brand, Mention, MentionTag, MentionTagLink
from app.db.session import get_db
from app.modules.admin.roles import require_team
from app.modules.audit.service import record

router = APIRouter(tags=["analytics"])

COLORS = ("slate", "green", "red", "amber", "blue", "violet", "pink", "teal")
MAX_TAGS = 100


class TagIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    color: str = "slate"

    @field_validator("name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("empty name")
        return v

    @field_validator("color")
    @classmethod
    def _color(cls, v: str) -> str:
        if v not in COLORS:
            raise ValueError(f"color must be one of {', '.join(COLORS)}")
        return v


class TagOut(BaseModel):
    id: uuid.UUID
    name: str
    color: str
    mentions: int = 0


@router.get("/tags", response_model=list[TagOut])
def list_tags(ctx: AuthContext = Depends(require_team("mentions:read")),
              db: Session = Depends(get_db)) -> list[TagOut]:
    """For the tag filter of Analytics, when a team member looks at a client's space."""
    return all_tags(db, ctx.tenant_id)


def all_tags(db: Session, tenant_id: uuid.UUID) -> list[TagOut]:
    counts = dict(db.execute(select(MentionTagLink.tag_id, func.count())
                             .where(MentionTagLink.tenant_id == tenant_id)
                             .group_by(MentionTagLink.tag_id)).all())
    tags = db.scalars(select(MentionTag).where(MentionTag.tenant_id == tenant_id)
                      .order_by(func.lower(MentionTag.name))).all()
    return [TagOut(id=t.id, name=t.name, color=t.color, mentions=counts.get(t.id, 0))
            for t in tags]


def tags_of(db: Session, mention_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[dict[str, str]]]:
    out: dict[uuid.UUID, list[dict[str, str]]] = {}
    for mid, tid, name, color in db.execute(
            select(MentionTagLink.mention_id, MentionTag.id, MentionTag.name, MentionTag.color)
            .join(MentionTag, MentionTag.id == MentionTagLink.tag_id)
            .where(MentionTagLink.mention_id.in_(mention_ids)).order_by(MentionTag.name)):
        out.setdefault(mid, []).append({"id": str(tid), "name": name, "color": color})
    return out


def create_tag(body: TagIn, request: Request,
               ctx: AuthContext, db: Session) -> TagOut:
    n = db.scalar(select(func.count()).select_from(MentionTag)
                  .where(MentionTag.tenant_id == ctx.tenant_id)) or 0
    if n >= MAX_TAGS:
        raise Conflict(f"At most {MAX_TAGS} tags")
    tag = MentionTag(id=uuid.uuid4(), tenant_id=ctx.tenant_id, name=body.name, color=body.color,
                     created_by=ctx.user_id)
    db.add(tag)
    try:
        db.flush()
    except IntegrityError as e:
        raise Conflict("A tag with this name already exists") from e
    record(db, tenant_id=ctx.tenant_id, actor_user_id=ctx.user_id, action="platform.tag_created",
           target_type="tag", target_id=tag.id, meta={"name": tag.name}, request=request)
    db.commit()
    return TagOut(id=tag.id, name=tag.name, color=tag.color)


def delete_tag(tag_id: uuid.UUID, request: Request,
               ctx: AuthContext, db: Session) -> Response:
    tag = db.get(MentionTag, tag_id)
    if tag is None or tag.tenant_id != ctx.tenant_id:
        raise NotFound("Tag not found")
    record(db, tenant_id=ctx.tenant_id, actor_user_id=ctx.user_id, action="platform.tag_deleted",
           target_type="tag", target_id=tag.id, meta={"name": tag.name}, request=request)
    db.delete(tag)
    db.commit()
    return Response(status_code=204)


def _mention_and_tag(db: Session, ctx: AuthContext, mention_id: uuid.UUID,
                     tag_id: uuid.UUID) -> None:
    if db.scalar(select(Mention.id).where(Mention.id == mention_id,
                                          Mention.tenant_id == ctx.tenant_id)) is None:
        raise NotFound("Mention not found")
    if db.scalar(select(MentionTag.id).where(MentionTag.id == tag_id,
                                             MentionTag.tenant_id == ctx.tenant_id)) is None:
        raise NotFound("Tag not found")


def tag_mention(mention_id: uuid.UUID, tag_id: uuid.UUID,
                ctx: AuthContext, db: Session) -> Response:
    _mention_and_tag(db, ctx, mention_id, tag_id)
    if db.get(MentionTagLink, (mention_id, tag_id)) is None:
        db.add(MentionTagLink(mention_id=mention_id, tag_id=tag_id, tenant_id=ctx.tenant_id,
                              created_by=ctx.user_id))
        db.commit()
    return Response(status_code=204)


def untag_mention(mention_id: uuid.UUID, tag_id: uuid.UUID,
                  ctx: AuthContext, db: Session) -> Response:
    _mention_and_tag(db, ctx, mention_id, tag_id)
    db.execute(delete(MentionTagLink).where(MentionTagLink.mention_id == mention_id,
                                            MentionTagLink.tag_id == tag_id))
    db.commit()
    return Response(status_code=204)


# --- event annotations ----------------------------------------------------------------------


class EventIn(BaseModel):
    occurred_at: datetime
    label: str = Field(min_length=1, max_length=120)
    brand_id: uuid.UUID | None = None


class EventItem(BaseModel):
    id: uuid.UUID
    occurred_at: datetime
    label: str
    brand_id: uuid.UUID | None


@router.get("/analytics/events", response_model=list[EventItem])
def list_events(ctx: AuthContext = Depends(require("mentions:read")),
                db: Session = Depends(get_db), brand_id: uuid.UUID | None = None
                ) -> list[EventItem]:
    q = select(AnalyticsEvent).where(AnalyticsEvent.tenant_id == ctx.tenant_id)
    if brand_id:
        q = q.where((AnalyticsEvent.brand_id == brand_id) | AnalyticsEvent.brand_id.is_(None))
    return [EventItem(id=e.id, occurred_at=e.occurred_at, label=e.label, brand_id=e.brand_id)
            for e in db.scalars(q.order_by(AnalyticsEvent.occurred_at.desc()).limit(200))]


@router.post("/analytics/events", response_model=EventItem, status_code=201)
def create_event(body: EventIn, ctx: AuthContext = Depends(require("nlp:correct")),
                 db: Session = Depends(get_db)) -> EventItem:
    if body.occurred_at.tzinfo is None:
        raise Conflict("occurred_at needs a timezone")
    if body.brand_id and db.scalar(select(Brand.id).where(
            Brand.id == body.brand_id, Brand.tenant_id == ctx.tenant_id)) is None:
        raise NotFound("Brand not found")
    e = AnalyticsEvent(id=uuid.uuid4(), tenant_id=ctx.tenant_id, brand_id=body.brand_id,
                       occurred_at=body.occurred_at, label=" ".join(body.label.split()),
                       created_by=ctx.user_id)
    db.add(e)
    db.commit()
    return EventItem(id=e.id, occurred_at=e.occurred_at, label=e.label, brand_id=e.brand_id)


@router.delete("/analytics/events/{event_id}", status_code=204)
def delete_event(event_id: uuid.UUID, ctx: AuthContext = Depends(require("nlp:correct")),
                 db: Session = Depends(get_db)) -> Response:
    e = db.get(AnalyticsEvent, event_id)
    if e is None or e.tenant_id != ctx.tenant_id:
        raise NotFound("Event not found")
    db.delete(e)
    db.commit()
    return Response(status_code=204)
