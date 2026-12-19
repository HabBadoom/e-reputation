"""Reports: request generation (queued job), list, download."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from urllib.parse import parse_qsl, quote, urlencode

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session, undefer

from app.api.deps import AuthContext, require
from app.core.errors import AppError, NotFound
from app.core.rate_limit import get_limiter
from app.db.models import Brand, Report
from app.db.session import get_db
from app.jobs.queue import enqueue
from app.modules.audit.service import record
from app.modules.billing.entitlements import ensure_active, ensure_monthly
from app.reports.data import default_period

router = APIRouter(prefix="/reports", tags=["reports"])

Kind = Literal["daily", "weekly", "monthly", "crisis", "competitor", "custom", "analytics"]
Section = Literal["executive", "insights", "sentiment", "competition", "crisis", "audience",
                  "press"]
SECTIONS: tuple[str, ...] = Section.__args__  # type: ignore[attr-defined]
# Analytics page filters a report may carry (the printable page reads the same parameters).
QUERY_KEYS = {"period", "start", "end", "compare", "brand", "sector", "channel", "sentiment",
              "language", "content", "zone", "tag"}
PERIOD_DAYS = {"24h": 1, "7d": 7, "30d": 30, "90d": 90}
Format = Literal["pdf", "xlsx", "csv", "html"]
CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src data:"


class ReportIn(BaseModel):
    kind: Kind = "weekly"
    format: Format = "pdf"
    locale: Literal["fr", "ar", "en"] = "fr"
    brand_id: uuid.UUID | None = None
    period_start: datetime | None = None
    period_end: datetime | None = None
    # kind "analytics": the Analytics tabs to include (all of them by default) and the
    # Analytics page's filters, as in its address (period=30d&zone=dz…).
    sections: list[Section] | None = None
    query: str = Field(default="", max_length=2000)
    # One-page insight report instead of the Analytics tabs (app/reports/one_page.py).
    template: Literal["marketing", "sales"] | None = None

    @model_validator(mode="after")
    def _period(self) -> "ReportIn":
        if self.template and self.kind != "analytics":
            raise ValueError("a template goes with kind analytics")
        if self.kind == "analytics":
            if self.format != "pdf":
                raise ValueError("analytics reports are PDF")
            self.query = clean_query(self.query)
            if self.sections is not None and not self.sections:
                raise ValueError("choose at least one section")
            if self.template:
                if self.sections is not None:
                    raise ValueError("a one-page report has no sections")
                q = dict(parse_qsl(self.query))
                if q.get("period", "30d") not in ("30d", "90d", "custom"):
                    raise ValueError("one-page reports cover 30 days, 90 days or custom dates")
                if not q.get("brand"):
                    raise ValueError("choose a brand")
            return self
        if (self.period_start is None) != (self.period_end is None):
            raise ValueError("give both period_start and period_end, or neither")
        if self.period_start and self.period_end:
            for v in (self.period_start, self.period_end):
                if v.tzinfo is None:
                    raise ValueError("dates must include a timezone")
            if self.period_end <= self.period_start:
                raise ValueError("period_end must be after period_start")
            if (self.period_end - self.period_start).days > 366:
                raise ValueError("period cannot exceed 366 days")
        elif self.kind == "custom":
            raise ValueError("custom reports need a period")
        return self


def clean_query(q: str) -> str:
    """Only the Analytics filter parameters, re-encoded."""
    pairs = [(k, v[:100]) for k, v in parse_qsl(q.lstrip("?"), keep_blank_values=False)
             if k in QUERY_KEYS][:60]
    return urlencode(pairs)


def analytics_period(query: str, now: datetime) -> tuple[datetime, datetime]:
    q = dict(parse_qsl(query))
    if q.get("period") == "custom" and q.get("start") and q.get("end"):
        try:
            start = datetime.fromisoformat(q["start"]).replace(tzinfo=UTC)
            end = datetime.fromisoformat(q["end"]).replace(tzinfo=UTC) + timedelta(days=1)
            if end > start:
                return start, end
        except ValueError:
            pass
    return now - timedelta(days=PERIOD_DAYS.get(q.get("period", "30d"), 30)), now


class ReportOut(BaseModel):
    id: uuid.UUID
    kind: str
    format: str
    locale: str
    brand_id: uuid.UUID | None
    period_start: datetime
    period_end: datetime
    status: str
    sections: list[str] | None = None
    template: str | None = None
    filename: str | None
    size_bytes: int | None
    error: str | None
    created_at: datetime
    finished_at: datetime | None


class ReportPage(BaseModel):
    items: list[ReportOut]
    total: int
    limit: int
    offset: int


def _out(r: Report) -> ReportOut:
    return ReportOut(id=r.id, kind=r.kind, format=r.format, locale=r.locale, brand_id=r.brand_id,
                     period_start=r.period_start, period_end=r.period_end, status=r.status,
                     sections=(r.options or {}).get("sections"),
                     template=(r.options or {}).get("template"),
                     filename=r.filename, size_bytes=r.size_bytes, error=r.error,
                     created_at=r.created_at, finished_at=r.finished_at)


def _get(db: Session, ctx: AuthContext, report_id: uuid.UUID, *, content: bool = False
         ) -> Report:
    stmt = select(Report).where(Report.id == report_id, Report.tenant_id == ctx.tenant_id)
    if content:
        stmt = stmt.options(undefer(Report.content))
    r = db.scalars(stmt).one_or_none()
    if r is None:
        raise NotFound("Report not found")
    return r


@router.post("", response_model=ReportOut, status_code=202)
def create_report(body: ReportIn, request: Request,
                  ctx: AuthContext = Depends(require("reports:create")),
                  db: Session = Depends(get_db)) -> ReportOut:
    get_limiter().hit(f"reports:create:{ctx.tenant_id}", 30, 3600)
    ensure_active(db, ctx.tenant_id)
    ensure_monthly(db, ctx.tenant_id, "max_reports_per_month")
    if body.brand_id and db.scalar(select(Brand.id).where(
            Brand.id == body.brand_id, Brand.tenant_id == ctx.tenant_id)) is None:
        raise NotFound("Brand not found")
    pending = db.scalar(select(func.count()).select_from(Report).where(
        Report.tenant_id == ctx.tenant_id, Report.status.in_(("queued", "running")))) or 0
    if pending >= 5:
        raise AppError("Too many reports in progress", code="limit_reached", status_code=409)
    options: dict = {}
    if body.kind == "analytics":
        brand = dict(parse_qsl(body.query)).get("brand")
        try:
            body.brand_id = uuid.UUID(brand) if brand else None
        except ValueError as e:
            raise AppError("Invalid brand", code="validation_error", status_code=422) from e
        if body.brand_id and db.scalar(select(Brand.id).where(
                Brand.id == body.brand_id, Brand.tenant_id == ctx.tenant_id)) is None:
            raise NotFound("Brand not found")
        if body.template:
            # Whole days ending yesterday, frozen now: the figures and the lists of mentions
            # cover exactly the same days, whenever the report is opened.
            from app.reports import one_page
            today = datetime.now(one_page.tz()).date()
            try:
                first, last = one_page.frozen_days(body.query, today)
            except ValueError as e:
                raise AppError(str(e), code="validation_error", status_code=422) from e
            keep = [(k, v) for k, v in parse_qsl(body.query)
                    if k not in ("period", "start", "end")]
            query = urlencode([("period", "custom"), ("start", first.isoformat()),
                               ("end", last.isoformat()), *keep])
            start, end = one_page.bounds(first, last)
            options = {"template": body.template, "query": query}
        else:
            start, end = analytics_period(body.query, datetime.now(UTC))
            options = {"sections": [x for x in SECTIONS if body.sections is None
                                    or x in body.sections], "query": body.query}
    elif body.period_start and body.period_end:
        start, end = body.period_start, body.period_end
    else:
        start, end = default_period(body.kind, datetime.now(UTC))
    r = Report(id=uuid.uuid4(), tenant_id=ctx.tenant_id, kind=body.kind, brand_id=body.brand_id,
               period_start=start, period_end=end, format=body.format, locale=body.locale,
               status="queued", created_by=ctx.user_id, options=options)
    db.add(r)
    db.flush()
    enqueue(db, "report.generate", {"report_id": str(r.id)}, tenant_id=ctx.tenant_id,
            max_attempts=1)
    record(db, tenant_id=ctx.tenant_id, actor_user_id=ctx.user_id, action="report.requested",
           target_type="report", target_id=r.id,
           meta={"kind": body.kind, "format": body.format}, request=request)
    db.commit()
    return _out(r)


@router.get("", response_model=ReportPage)
def list_reports(ctx: AuthContext = Depends(require("reports:read")),
                 db: Session = Depends(get_db),
                 limit: int = Query(default=50, ge=1, le=200),
                 offset: int = Query(default=0, ge=0)) -> ReportPage:
    stmt = select(Report).where(Report.tenant_id == ctx.tenant_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Report.created_at.desc()).limit(limit).offset(offset))
    return ReportPage(items=[_out(r) for r in rows], total=total, limit=limit, offset=offset)


@router.get("/{report_id}", response_model=ReportOut)
def get_report(report_id: uuid.UUID, ctx: AuthContext = Depends(require("reports:read")),
               db: Session = Depends(get_db)) -> ReportOut:
    return _out(_get(db, ctx, report_id))


@router.get("/{report_id}/one-page")
def one_page_report(report_id: uuid.UUID, ctx: AuthContext = Depends(require("reports:read")),
                    db: Session = Depends(get_db)) -> dict[str, Any]:
    """A one-page report's frozen data, with the cited mentions' own words (anonymised)."""
    from app.reports import one_page
    r = _get(db, ctx, report_id)
    data = (r.options or {}).get("data")
    if not (r.options or {}).get("template"):
        raise NotFound("Report not found")
    if data is None:
        raise AppError("Report is not ready", code="not_ready", status_code=409)
    return {**data, "id": str(r.id), "status": r.status,
            "verbatims": one_page.verbatims(db, data)}


@router.get("/{report_id}/download")
def download_report(report_id: uuid.UUID, ctx: AuthContext = Depends(require("reports:read")),
                    db: Session = Depends(get_db)) -> Response:
    r = _get(db, ctx, report_id, content=True)
    if r.status != "ready" or r.content is None:
        raise AppError("Report is not ready", code="not_ready", status_code=409)
    name = r.filename or f"report.{r.format}"
    disposition = f"attachment; filename=\"{name.encode('ascii', 'ignore').decode()}\"; " \
                  f"filename*=UTF-8''{quote(name)}"
    # HTML reports are downloaded, never rendered on our origin.
    return Response(r.content, media_type=r.content_type or "application/octet-stream",
                    headers={"content-disposition": disposition,
                             "x-content-type-options": "nosniff",
                             "content-security-policy": CSP,
                             "cache-control": "private, no-store"})


@router.delete("/{report_id}", status_code=204)
def delete_report(report_id: uuid.UUID, request: Request,
                  ctx: AuthContext = Depends(require("reports:create")),
                  db: Session = Depends(get_db)) -> Response:
    r = _get(db, ctx, report_id)
    db.delete(r)
    record(db, tenant_id=ctx.tenant_id, actor_user_id=ctx.user_id, action="report.deleted",
           target_type="report", target_id=report_id, request=request)
    db.commit()
    return Response(status_code=204)
