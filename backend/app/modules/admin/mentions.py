"""Mentions of one client, handled by the AynPulse team from the console.

Correcting an analysis, setting a mention aside or restoring it, tags and the analysis backlog
exist here only, and so does the list of what was set aside: no client role gives them
(decision of 2027-01-01). The caller needs `nlp:manage`, not to be a member of the client's
organisation. Opening the list and every change
are written to that organisation's audit log.
"""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext
from app.db.models import Mention, MentionTagLink
from app.db.session import get_db
from app.modules.admin.router import record_view
from app.modules.admin.scope import tenant_scope
from app.modules.analytics import annotations
from app.modules.mentions import router as mentions

router = APIRouter(prefix="/admin/tenants/{tenant_id}", tags=["admin"])
client = tenant_scope("nlp:manage")


@router.get("/mentions", response_model=mentions.MentionPage)
def list_mentions(request: Request, ctx: AuthContext = Depends(client),
                  db: Session = Depends(get_db), f: mentions.Filters = Depends(),
                  status: mentions.Status = "kept", tag: uuid.UUID | None = None,
                  limit: int = Query(default=25, ge=1, le=100),
                  offset: int = Query(default=0, ge=0, le=100_000)) -> mentions.MentionPage:
    stmt = mentions.filtered(ctx, f, status)
    if tag:
        stmt = stmt.where(Mention.id.in_(select(MentionTagLink.mention_id).where(
            MentionTagLink.tenant_id == ctx.tenant_id, MentionTagLink.tag_id == tag)))
    page = mentions.page_of(db, stmt, limit, offset, team=True)
    tags = annotations.tags_of(db, [m.id for m in page.items])
    for m in page.items:
        m.tags = tags.get(m.id, [])
    record_view(db, ctx, ctx.tenant_id, request, action="platform.mentions_viewed")
    db.commit()
    return page


@router.patch("/mentions/{mention_id}/analysis", response_model=mentions.MentionDetail)
def correct_analysis(mention_id: uuid.UUID, body: mentions.CorrectionIn, request: Request,
                     ctx: AuthContext = Depends(client),
                     db: Session = Depends(get_db)) -> mentions.MentionDetail:
    return mentions.correct_analysis(mention_id, body, request, ctx, db)


@router.post("/mentions/analyze", status_code=202)
def analyze_backlog(request: Request, ctx: AuthContext = Depends(client),
                    db: Session = Depends(get_db)) -> dict[str, int]:
    """Queue the analysis of mentions that have none yet, or whose analysis failed."""
    return mentions.analyze_backlog(request, ctx, db)


@router.get("/tags", response_model=list[annotations.TagOut])
def list_tags(ctx: AuthContext = Depends(client), db: Session = Depends(get_db)) -> list[Any]:
    return annotations.all_tags(db, ctx.tenant_id)


@router.post("/tags", response_model=annotations.TagOut, status_code=201)
def create_tag(body: annotations.TagIn, request: Request, ctx: AuthContext = Depends(client),
               db: Session = Depends(get_db)) -> annotations.TagOut:
    return annotations.create_tag(body, request, ctx, db)


@router.delete("/tags/{tag_id}", status_code=204)
def delete_tag(tag_id: uuid.UUID, request: Request, ctx: AuthContext = Depends(client),
               db: Session = Depends(get_db)) -> Response:
    return annotations.delete_tag(tag_id, request, ctx, db)


@router.put("/mentions/{mention_id}/tags/{tag_id}", status_code=204)
def tag_mention(mention_id: uuid.UUID, tag_id: uuid.UUID, ctx: AuthContext = Depends(client),
                db: Session = Depends(get_db)) -> Response:
    return annotations.tag_mention(mention_id, tag_id, ctx, db)


@router.delete("/mentions/{mention_id}/tags/{tag_id}", status_code=204)
def untag_mention(mention_id: uuid.UUID, tag_id: uuid.UUID, ctx: AuthContext = Depends(client),
                  db: Session = Depends(get_db)) -> Response:
    return annotations.untag_mention(mention_id, tag_id, ctx, db)
