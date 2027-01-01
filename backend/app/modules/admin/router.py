"""Platform administration console (platform administrators only).

Each route asks for one capability; `roles.py` says which internal role has it.
Cross-tenant listings go through SECURITY DEFINER functions that check the flag themselves.
Acting on one organization switches the database context to it; every such change is written
to that organization's own audit log, so its owners can see what the platform did.
"""

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any, Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.api.deps import AuthContext
from app.billing import invoices as inv_svc
from app.billing.usage import month_summary
from app.core.errors import AppError, NotFound
from app.db.models import (
    AuditLog,
    BillingAccount,
    Brand,
    Competitor,
    ConnectorPolicy,
    Invoice,
    InvoiceLine,
    Membership,
    Plan,
    PlanChangeRequest,
    PlanEntitlement,
    PlanPrice,
    Product,
    Role,
    Subscription,
    Tenant,
    User,
)
from app.db.session import get_db, set_context
from app.modules.admin.roles import active_capabilities, require_platform
from app.modules.audit.service import record
from app.modules.billing.entitlements import KEYS
from app.modules.billing.router import AccountIn
from app.nlp import budget as ai_budget

router = APIRouter(prefix="/admin", tags=["admin"])


def _enter(db: Session, ctx: AuthContext, tenant_id: uuid.UUID) -> Tenant:
    set_context(db, tenant_id=tenant_id, user_id=ctx.user_id)
    t = db.get(Tenant, tenant_id)
    if t is None:
        raise NotFound("Organization not found")
    return t


def _leave(db: Session, ctx: AuthContext) -> None:
    set_context(db, tenant_id=ctx.tenant_id, user_id=ctx.user_id)


# ------------------------------------------------------------------------ overview
@router.get("/stats")
def stats(ctx: AuthContext = Depends(require_platform("overview:read")),
          db: Session = Depends(get_db)) -> dict[str, Any]:
    out = db.execute(text("SELECT admin_platform_stats()")).scalar_one()
    caps = active_capabilities(db, ctx.user_id)
    if "subscriptions:read" not in caps:         # revenue: commercial roles only
        for k in ("subscriptions", "pending_requests", "invoices", "outstanding",
                  "paid_last_30d"):
            out[k] = None
    if not caps & {"subscriptions:read", "agents:manage"}:
        out["usage_month"] = None
    return out


@router.get("/tenants")
def tenants(ctx: AuthContext = Depends(require_platform("customers:read")),
            db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = [dict(r._mapping) for r in db.execute(text("SELECT * FROM admin_tenants()"))]
    caps = active_capabilities(db, ctx.user_id)
    hidden = [] if "subscriptions:read" in caps else ["open_invoices", "pending_request"]
    if not caps & {"subscriptions:read", "agents:manage"}:
        hidden.append("ai_calls_month")
    return [{**r, **dict.fromkeys(hidden)} for r in rows]


# -------------------------------------------------------------------- one tenant
class SubscriptionOut(BaseModel):
    plan_key: str
    plan_name: str
    status: str
    trial_ends_at: datetime | None
    current_period_start: datetime | None
    current_period_end: datetime | None
    ends_at: datetime | None
    billing_interval: str | None
    currency: str | None
    contract_amount_minor: int | None
    terms: str
    notes: str


def _sub_out(db: Session, sub: Subscription) -> SubscriptionOut:
    p = db.get(Plan, sub.plan_id)
    return SubscriptionOut(plan_key=p.key, plan_name=p.name, status=sub.status,
                           trial_ends_at=sub.trial_ends_at,
                           current_period_start=sub.current_period_start,
                           current_period_end=sub.current_period_end, ends_at=sub.ends_at,
                           billing_interval=sub.billing_interval, currency=sub.currency,
                           contract_amount_minor=sub.contract_amount_minor,
                           terms=sub.terms, notes=sub.notes)


def _invoice_out(db: Session, i: Invoice) -> dict[str, Any]:
    lines = db.scalars(select(InvoiceLine).where(InvoiceLine.invoice_id == i.id)
                       .order_by(InvoiceLine.position))
    return {
        **{k: getattr(i, k) for k in (
            "id", "number", "status", "currency", "locale", "period_start", "period_end",
            "issue_date", "due_date", "subtotal_minor", "tax_rate", "tax_minor",
            "stamp_duty_minor", "total_minor", "amount_in_words", "notes", "payment_method",
            "payment_reference", "paid_at", "void_reason", "voided_at", "created_at")},
        "lines": [{"description": ln.description, "quantity": ln.quantity,
                   "unit_minor": ln.unit_minor, "amount_minor": ln.amount_minor}
                  for ln in lines]}


def _account_out(acct: BillingAccount | None) -> dict[str, Any]:
    if acct is None:
        return {}
    return {k: getattr(acct, k) for k in (
        "legal_name", "address", "city", "postal_code", "country", "email", "phone", "rc",
        "nif", "nis", "article_imposition", "vat_number", "currency")}


def _limits_out(db: Session, tenant_id: uuid.UUID, sub: Subscription) -> list[dict[str, Any]]:
    """Each limit: the plan's value, the client's own (if any), what applies, what is used."""
    from app.modules.billing.entitlements import plan_info, usage
    plan = {e.key: e.value for e in db.scalars(
        select(PlanEntitlement).where(PlanEntitlement.plan_id == sub.plan_id))}
    over = sub.limit_overrides or {}
    used = usage(db, tenant_id)
    applied = plan_info(db, tenant_id).limits
    return [{"key": k, "plan": plan.get(k), "override": over.get(k, "inherit"),
             "effective": applied.get(k), "used": used.get(k)} for k in KEYS]


def record_view(db: Session, ctx: AuthContext, tenant_id: uuid.UUID, request: Request, *,
                action: str = "platform.client_viewed") -> None:
    """Once per person and half hour: the page reloads the sheet after each change."""
    seen = db.scalar(select(AuditLog.id).where(
        AuditLog.tenant_id == tenant_id, AuditLog.actor_user_id == ctx.user_id,
        AuditLog.action == action,
        AuditLog.created_at > datetime.now(UTC) - timedelta(minutes=30)).limit(1))
    if seen is None:
        record(db, tenant_id=tenant_id, actor_user_id=ctx.user_id,
               action=action, target_type="tenant", target_id=tenant_id,
               request=request)
        db.flush()


@router.get("/tenants/{tenant_id}")
def tenant_detail(tenant_id: uuid.UUID, request: Request,
                  ctx: AuthContext = Depends(require_platform("customers:read")),
                  db: Session = Depends(get_db)) -> dict[str, Any]:
    """One client. The commercial part is for commercial roles, the AI budget for technical
    ones; opening the sheet is written to the audit log."""
    caps = active_capabilities(db, ctx.user_id)
    money = "subscriptions:read" in caps
    technical = "agents:manage" in caps
    t = _enter(db, ctx, tenant_id)
    sub = db.scalars(select(Subscription).where(Subscription.tenant_id == tenant_id)).one()
    acct = db.get(BillingAccount, tenant_id)
    out = {
        "id": t.id, "name": t.name, "slug": t.slug, "created_at": t.created_at,
        "subscription": {**_sub_out(db, sub).model_dump(), **({} if money else {
                             "notes": "", "terms": "", "contract_amount_minor": None})},
        "billing_account": _account_out(acct) if money else {},
        "missing_billing_fields": inv_svc.missing_buyer_fields(acct) if money else [],
        "usage_month": month_summary(db) if money or technical else {},
        "ai_budget": ai_budget.summary(db, tenant_id) if money or technical else None,
        "invoices": [_invoice_out(db, i) for i in db.scalars(
            select(Invoice).where(Invoice.tenant_id == tenant_id)
            .order_by(Invoice.created_at.desc()))] if money else [],
        "status": t.status, "default_locale": t.default_locale,
        "limits": _limits_out(db, tenant_id, sub) if money else [],
        "members": [{"id": u.id, "email": u.email, "name": u.full_name, "role": role,
                     "status": m.status, "last_login_at": u.last_login_at}
                    for m, u, role in db.execute(
                        select(Membership, User, Role.key).join(User, User.id == Membership.user_id)
                        .join(Role, Role.id == Membership.role_id)
                        .where(Membership.tenant_id == tenant_id).order_by(User.email))],
        "brands": [{"id": b.id, "name": b.name,
                    "products": db.scalar(select(func.count()).select_from(Product)
                                          .where(Product.brand_id == b.id)) or 0,
                    "competitors": db.scalar(select(func.count()).select_from(Competitor)
                                             .where(Competitor.brand_id == b.id)) or 0}
                   for b in db.scalars(select(Brand).where(Brand.tenant_id == tenant_id)
                                       .order_by(Brand.name))],
        "requests": [{"id": r.id, "kind": r.kind, "reason": r.reason,
                      "plan_key": db.get(Plan, r.plan_id).key,
                      "billing_interval": r.billing_interval, "message": r.message,
                      "status": r.status, "created_at": r.created_at}
                     for r in db.scalars(select(PlanChangeRequest).where(
                         PlanChangeRequest.tenant_id == tenant_id)
                         .order_by(PlanChangeRequest.created_at.desc()).limit(20))]
        if money else [],
    }
    record_view(db, ctx, tenant_id, request)
    _leave(db, ctx)
    db.commit()
    return out


@router.post("/tenants/{tenant_id}/ai-requeue")
def ai_requeue(tenant_id: uuid.UUID, request: Request,
               ctx: AuthContext = Depends(require_platform("agents:manage")),
               db: Session = Depends(get_db)) -> dict[str, int]:
    """Queue the mentions blocked by the AI budget now (as far as the budget allows)."""
    _enter(db, ctx, tenant_id)
    n = ai_budget.requeue(db, tenant_id)
    record(db, tenant_id=tenant_id, actor_user_id=ctx.user_id,
           action="platform.ai_requeued", target_type="tenant", target_id=tenant_id,
           meta={"queued": n}, request=request)
    db.commit()
    return {"queued": n}


class SubscriptionPatch(BaseModel):
    plan_key: str | None = Field(default=None, max_length=50)
    status: Literal["trialing", "active", "past_due", "canceled", "expired"] | None = None
    trial_ends_at: datetime | None = None
    current_period_start: datetime | None = None
    current_period_end: datetime | None = None
    ends_at: datetime | None = None              # planned stop; null: keeps running
    billing_interval: Literal["month", "year"] | None = None
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    # Excluding tax, per billing period; null: the plan's price applies.
    contract_amount_minor: int | None = Field(default=None, ge=0, le=10**14)
    terms: str | None = Field(default=None, max_length=4000)      # shown to the client
    notes: str | None = Field(default=None, max_length=2000)      # internal


@router.patch("/tenants/{tenant_id}/subscription", response_model=SubscriptionOut)
def change_subscription(tenant_id: uuid.UUID, body: SubscriptionPatch, request: Request,
                        ctx: AuthContext = Depends(require_platform("subscriptions:write")),
                        db: Session = Depends(get_db)) -> SubscriptionOut:
    _enter(db, ctx, tenant_id)
    sub = db.scalars(select(Subscription).where(Subscription.tenant_id == tenant_id)).one()
    before = _sub_out(db, sub).model_dump(mode="json")
    changes = body.model_dump(exclude_unset=True)
    if "plan_key" in changes:
        plan = db.scalars(select(Plan).where(Plan.key == body.plan_key)).one_or_none()
        if plan is None:
            raise NotFound("Plan not found")
        if plan.id != sub.plan_id:        # agreed for the former plan
            sub.contract_amount_minor = None
        sub.plan_id = plan.id
    for k in ("status", "trial_ends_at", "current_period_start", "current_period_end", "ends_at",
              "billing_interval", "currency", "contract_amount_minor", "terms", "notes"):
        if k in changes and not (k in ("terms", "notes") and changes[k] is None):
            setattr(sub, k, changes[k])
    if changes.get("status") == "canceled":
        sub.canceled_at = datetime.now(UTC)
    db.flush()
    after = _sub_out(db, sub)
    record(db, tenant_id=tenant_id, actor_user_id=ctx.user_id,
           action="platform.subscription_changed", target_type="subscription",
           target_id=sub.id, meta={"before": before, "after": after.model_dump(mode="json")},
           request=request)
    # Requests for what is now in place are done.
    stopped = sub.ends_at is not None or sub.status == "canceled"
    for r in db.scalars(select(PlanChangeRequest).where(
            PlanChangeRequest.tenant_id == tenant_id, PlanChangeRequest.status == "pending")):
        if not (stopped if r.kind == "cancel" else r.plan_id == sub.plan_id):
            continue
        r.status, r.handled_by, r.handled_at = "done", ctx.user_id, datetime.now(UTC)
    db.commit()
    return after


class RequestDecision(BaseModel):
    status: Literal["done", "declined"]


@router.post("/tenants/{tenant_id}/requests/{request_id}")
def handle_request(tenant_id: uuid.UUID, request_id: uuid.UUID, body: RequestDecision,
                   request: Request,
                   ctx: AuthContext = Depends(require_platform("subscriptions:write")),
                   db: Session = Depends(get_db)) -> dict[str, str]:
    _enter(db, ctx, tenant_id)
    r = db.get(PlanChangeRequest, request_id)
    if r is None or r.tenant_id != tenant_id or r.status != "pending":
        raise NotFound("Pending request not found")
    r.status, r.handled_by, r.handled_at = body.status, ctx.user_id, datetime.now(UTC)
    meta: dict[str, Any] = {}
    if body.status == "done":
        # Approving applies what was asked for; the client keeps working meanwhile.
        sub = db.scalars(select(Subscription).where(Subscription.tenant_id == tenant_id)).one()
        before = _sub_out(db, sub).model_dump(mode="json")
        now = datetime.now(UTC)
        if r.kind == "cancel":
            # The period already paid stays open; without one, it stops now.
            end = sub.trial_ends_at if sub.status == "trialing" else sub.current_period_end
            if end is not None and end > now:
                sub.ends_at = end
            else:
                sub.status, sub.canceled_at, sub.ends_at = "canceled", now, now
        else:
            sub.plan_id = r.plan_id
            sub.contract_amount_minor = None      # agreed for the former plan and period
            sub.ends_at = None
            sub.billing_interval = r.billing_interval
            if sub.status in ("trialing", "expired", "canceled"):
                sub.status = "active"
        sub.updated_at = datetime.now(UTC)
        db.flush()
        meta = {"before": before, "after": _sub_out(db, sub).model_dump(mode="json")}
    record(db, tenant_id=tenant_id, actor_user_id=ctx.user_id,
           action=f"platform.{'cancellation' if r.kind == 'cancel' else 'plan_request'}"
                  f"_{body.status}", target_type="plan_change_request",
           target_id=r.id, meta=meta, request=request)
    db.commit()
    return {"status": r.status}


# ------------------------------------------------------------- client sheet: details
class TenantPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    status: Literal["active", "suspended"] | None = None
    default_locale: Literal["fr", "ar", "en"] | None = None


@router.patch("/tenants/{tenant_id}")
def update_tenant(tenant_id: uuid.UUID, body: TenantPatch, request: Request,
                  ctx: AuthContext = Depends(require_platform("customers:write")),
                  db: Session = Depends(get_db)) -> dict[str, Any]:
    t = _enter(db, ctx, tenant_id)
    changes = body.model_dump(exclude_unset=True)
    if "name" in changes:
        changes["name"] = " ".join(changes["name"].split())
    if tenant_id == ctx.tenant_id and changes.get("status") == "suspended":
        raise AppError("You cannot suspend your own organization", code="forbidden",
                       status_code=403)
    for k, v in changes.items():
        setattr(t, k, v)
    t.updated_at = datetime.now(UTC)
    record(db, tenant_id=tenant_id, actor_user_id=ctx.user_id,
           action="platform.tenant_updated", target_type="tenant", target_id=tenant_id,
           meta=changes, request=request)
    db.commit()
    return {"id": t.id, "name": t.name, "status": t.status, "default_locale": t.default_locale}


@router.put("/tenants/{tenant_id}/billing-account")
def update_billing_account(tenant_id: uuid.UUID, body: AccountIn, request: Request,
                           ctx: AuthContext = Depends(require_platform("subscriptions:write")),
                           db: Session = Depends(get_db)) -> dict[str, Any]:
    """The client's legal details, as printed on invoices, corrected by the operator."""
    _enter(db, ctx, tenant_id)
    acct = db.get(BillingAccount, tenant_id)
    if acct is None:
        acct = BillingAccount(tenant_id=tenant_id)
        db.add(acct)
    for k, v in body.model_dump().items():
        setattr(acct, k, v.strip() if isinstance(v, str) else v)
    acct.updated_at = datetime.now(UTC)
    record(db, tenant_id=tenant_id, actor_user_id=ctx.user_id,
           action="platform.billing_account_updated", target_type="tenant",
           target_id=tenant_id, request=request)
    db.commit()
    return {"account": _account_out(acct), "missing_fields": inv_svc.missing_buyer_fields(acct)}


class LimitsIn(BaseModel):
    # {key: n} sets a client-specific limit, {key: null} means no limit; absent keys follow
    # the plan.
    overrides: dict[str, int | None] = Field(default_factory=dict)


@router.put("/tenants/{tenant_id}/limits")
def update_limits(tenant_id: uuid.UUID, body: LimitsIn, request: Request,
                  ctx: AuthContext = Depends(require_platform("subscriptions:write")),
                  db: Session = Depends(get_db)) -> dict[str, Any]:
    _enter(db, ctx, tenant_id)
    bad = [k for k, v in body.overrides.items() if k not in KEYS or (v is not None and v < 0)]
    if bad:
        raise AppError(f"Unknown key or negative value: {', '.join(bad)}",
                       code="validation_error", status_code=422)
    sub = db.scalars(select(Subscription).where(Subscription.tenant_id == tenant_id)).one()
    before = dict(sub.limit_overrides or {})
    sub.limit_overrides = dict(body.overrides)
    sub.updated_at = datetime.now(UTC)
    record(db, tenant_id=tenant_id, actor_user_id=ctx.user_id,
           action="platform.limits_changed", target_type="subscription", target_id=sub.id,
           meta={"before": before, "after": sub.limit_overrides}, request=request)
    db.commit()
    return {"overrides": sub.limit_overrides}


# ----------------------------------------------------------------------- invoices
class LineBody(BaseModel):
    description: str = Field(min_length=1, max_length=500)
    quantity: Decimal = Field(gt=0, le=Decimal("100000"))
    unit_minor: int = Field(ge=0, le=10**13)


class InvoiceBody(BaseModel):
    from_subscription: bool = False
    currency: str = Field(default="DZD", pattern=r"^[A-Z]{3}$")
    lines: list[LineBody] = Field(default_factory=list, max_length=50)
    tax_rate: Decimal | None = Field(default=None, ge=0, le=100)
    stamp_duty_minor: int = Field(default=0, ge=0)
    locale: Literal["fr", "ar", "en"] = "fr"
    period_start: date | None = None
    period_end: date | None = None
    notes: str = Field(default="", max_length=2000)


def _get_invoice(db: Session, tenant_id: uuid.UUID, invoice_id: uuid.UUID) -> Invoice:
    i = db.get(Invoice, invoice_id)
    if i is None or i.tenant_id != tenant_id:
        raise NotFound("Invoice not found")
    return i


@router.post("/tenants/{tenant_id}/invoices", status_code=201)
def create_invoice(tenant_id: uuid.UUID, body: InvoiceBody, request: Request,
                   ctx: AuthContext = Depends(require_platform("subscriptions:write")),
                   db: Session = Depends(get_db)) -> dict[str, Any]:
    _enter(db, ctx, tenant_id)
    if body.from_subscription:
        i = inv_svc.draft_from_subscription(db, tenant_id, ctx.user_id)
    else:
        i = inv_svc.create_draft(
            db, tenant_id, currency=body.currency, tax_rate=body.tax_rate, locale=body.locale,
            notes=body.notes, created_by=ctx.user_id,
            period=(body.period_start, body.period_end)
            if body.period_start and body.period_end else None,
            lines=[inv_svc.LineIn(x.description, x.quantity, x.unit_minor) for x in body.lines])
        if body.stamp_duty_minor:
            inv_svc.set_lines(db, i, [inv_svc.LineIn(x.description, x.quantity, x.unit_minor)
                                      for x in body.lines],
                              tax_rate=Decimal(str(i.tax_rate)),
                              stamp_duty_minor=body.stamp_duty_minor)
    record(db, tenant_id=tenant_id, actor_user_id=ctx.user_id, action="platform.invoice_drafted",
           target_type="invoice", target_id=i.id, request=request)
    out = _invoice_out(db, i)
    db.commit()
    return out


@router.put("/tenants/{tenant_id}/invoices/{invoice_id}")
def update_invoice(tenant_id: uuid.UUID, invoice_id: uuid.UUID, body: InvoiceBody,
                   ctx: AuthContext = Depends(require_platform("subscriptions:write")),
                   db: Session = Depends(get_db)) -> dict[str, Any]:
    _enter(db, ctx, tenant_id)
    i = _get_invoice(db, tenant_id, invoice_id)
    if i.status != "draft":
        raise inv_svc.InvoiceError("Only drafts can be edited")
    i.currency, i.locale, i.notes = body.currency, body.locale, body.notes
    i.period_start, i.period_end = body.period_start, body.period_end
    inv_svc.set_lines(db, i, [inv_svc.LineIn(x.description, x.quantity, x.unit_minor)
                              for x in body.lines],
                      tax_rate=body.tax_rate if body.tax_rate is not None
                      else Decimal(str(i.tax_rate)), stamp_duty_minor=body.stamp_duty_minor)
    out = _invoice_out(db, i)
    db.commit()
    return out


class PaymentBody(BaseModel):
    method: Literal["bank_transfer", "ccp", "cheque", "cash", "card", "other"]
    reference: str = Field(default="", max_length=200)
    paid_at: datetime | None = None


class VoidBody(BaseModel):
    reason: str = Field(min_length=3, max_length=300)


@router.post("/tenants/{tenant_id}/invoices/{invoice_id}/issue")
def issue_invoice(tenant_id: uuid.UUID, invoice_id: uuid.UUID, request: Request,
                  ctx: AuthContext = Depends(require_platform("subscriptions:write")),
                  db: Session = Depends(get_db)) -> dict[str, Any]:
    _enter(db, ctx, tenant_id)
    i = inv_svc.issue(db, _get_invoice(db, tenant_id, invoice_id))
    record(db, tenant_id=tenant_id, actor_user_id=ctx.user_id, action="platform.invoice_issued",
           target_type="invoice", target_id=i.id, meta={"number": i.number,
                                                        "total_minor": i.total_minor},
           request=request)
    out = _invoice_out(db, i)
    db.commit()
    return out


@router.post("/tenants/{tenant_id}/invoices/{invoice_id}/paid")
def invoice_paid(tenant_id: uuid.UUID, invoice_id: uuid.UUID, body: PaymentBody,
                 request: Request,
                   ctx: AuthContext = Depends(require_platform("subscriptions:write")),
                 db: Session = Depends(get_db)) -> dict[str, Any]:
    _enter(db, ctx, tenant_id)
    i = _get_invoice(db, tenant_id, invoice_id)
    inv_svc.mark_paid(db, i, method=body.method, reference=body.reference, paid_at=body.paid_at)
    record(db, tenant_id=tenant_id, actor_user_id=ctx.user_id, action="platform.invoice_paid",
           target_type="invoice", target_id=i.id, meta={"method": body.method}, request=request)
    out = _invoice_out(db, i)
    db.commit()
    return out


@router.post("/tenants/{tenant_id}/invoices/{invoice_id}/void")
def invoice_void(tenant_id: uuid.UUID, invoice_id: uuid.UUID, body: VoidBody, request: Request,
                 ctx: AuthContext = Depends(require_platform("subscriptions:write")),
                 db: Session = Depends(get_db)) -> dict[str, Any]:
    _enter(db, ctx, tenant_id)
    i = _get_invoice(db, tenant_id, invoice_id)
    was_draft = i.status == "draft"
    inv_svc.void(db, i, body.reason)
    record(db, tenant_id=tenant_id, actor_user_id=ctx.user_id,
           action="platform.invoice_deleted" if was_draft else "platform.invoice_voided",
           target_type="invoice", target_id=invoice_id, meta={"reason": body.reason},
           request=request)
    out = {"id": invoice_id, "status": "deleted"} if was_draft else _invoice_out(db, i)
    db.commit()
    return out


@router.get("/tenants/{tenant_id}/invoices/{invoice_id}/pdf")
def invoice_pdf(tenant_id: uuid.UUID, invoice_id: uuid.UUID,
                ctx: AuthContext = Depends(require_platform("subscriptions:read")),
                db: Session = Depends(get_db)) -> Response:
    _enter(db, ctx, tenant_id)
    i = _get_invoice(db, tenant_id, invoice_id)
    pdf = inv_svc.render_pdf(db, i)
    name = f"{i.number or 'brouillon'}.pdf"
    return Response(pdf, media_type="application/pdf",
                    headers={"content-disposition": f'attachment; filename="{name}"',
                             "cache-control": "private, no-store"})


# -------------------------------------------------------------------------- plans
def _plan_out(db: Session, p: Plan) -> dict[str, Any]:
    ents = {e.key: e.value for e in db.scalars(
        select(PlanEntitlement).where(PlanEntitlement.plan_id == p.id))}
    prices = [{"id": x.id, "currency": x.currency, "billing_interval": x.billing_interval,
               "amount_minor": x.amount_minor}
              for x in db.scalars(select(PlanPrice).where(PlanPrice.plan_id == p.id,
                                                          PlanPrice.is_active))]
    return {"key": p.key, "name": p.name, "description": p.description,
            "is_active": p.is_active, "is_public": p.is_public, "is_default": p.is_default,
            "sort_order": p.sort_order,
            "entitlements": {k: ents.get(k) for k in KEYS},
            "unset": [k for k in KEYS if k not in ents], "prices": prices}


@router.get("/plans")
def list_plans(ctx: AuthContext = Depends(require_platform("plans:manage")),
               db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [_plan_out(db, p) for p in db.scalars(select(Plan).order_by(Plan.sort_order,
                                                                       Plan.key))]


def _plan(db: Session, key: str) -> Plan:
    p = db.scalars(select(Plan).where(Plan.key == key)).one_or_none()
    if p is None:
        raise NotFound("Plan not found")
    return p


class PlanPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=2000)
    is_active: bool | None = None
    is_public: bool | None = None
    sort_order: int | None = Field(default=None, ge=0, le=1000)


@router.patch("/plans/{key}")
def update_plan(key: str, body: PlanPatch, request: Request,
                ctx: AuthContext = Depends(require_platform("plans:manage")),
                db: Session = Depends(get_db)) -> dict[str, Any]:
    p = _plan(db, key)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(p, k, v)
    p.updated_at = datetime.now(UTC)
    record(db, tenant_id=ctx.tenant_id, actor_user_id=ctx.user_id, action="platform.plan_updated",
           target_type="plan", meta={"plan": key, **body.model_dump(exclude_unset=True)},
           request=request)
    db.commit()
    return _plan_out(db, p)


@router.put("/plans/{key}/entitlements")
def set_entitlements(key: str, body: dict[str, int | None], request: Request,
                     ctx: AuthContext = Depends(require_platform("plans:manage")),
                     db: Session = Depends(get_db)) -> dict[str, Any]:
    """Set limits; null = unlimited. Unknown keys are refused."""
    p = _plan(db, key)
    unknown = set(body) - set(KEYS)
    if unknown or any(v is not None and v < 0 for v in body.values()):
        raise AppError(f"Invalid entitlements: {sorted(unknown) or 'negative value'}",
                       code="validation_error", status_code=422)
    for k, v in body.items():
        e = db.get(PlanEntitlement, (p.id, k))
        if e is None:
            db.add(PlanEntitlement(plan_id=p.id, key=k, value=v))
        else:
            e.value = v
    record(db, tenant_id=ctx.tenant_id, actor_user_id=ctx.user_id,
           action="platform.entitlements_updated", target_type="plan",
           meta={"plan": key, "values": body}, request=request)
    db.commit()
    return _plan_out(db, p)


class PriceBody(BaseModel):
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    billing_interval: Literal["month", "year"]
    amount_minor: int = Field(ge=0, le=10**13)


@router.post("/plans/{key}/prices")
def set_price(key: str, body: PriceBody, request: Request,
              ctx: AuthContext = Depends(require_platform("plans:manage")),
              db: Session = Depends(get_db)) -> dict[str, Any]:
    """A new price replaces the active one for that currency and interval (history kept)."""
    p = _plan(db, key)
    for old in db.scalars(select(PlanPrice).where(
            PlanPrice.plan_id == p.id, PlanPrice.currency == body.currency,
            PlanPrice.billing_interval == body.billing_interval, PlanPrice.is_active)):
        old.is_active = False
    db.flush()
    db.add(PlanPrice(id=uuid.uuid4(), plan_id=p.id, **body.model_dump()))
    record(db, tenant_id=ctx.tenant_id, actor_user_id=ctx.user_id, action="platform.price_set",
           target_type="plan", meta={"plan": key, **body.model_dump()}, request=request)
    db.commit()
    return _plan_out(db, p)


@router.delete("/plans/{key}/prices/{price_id}")
def remove_price(key: str, price_id: uuid.UUID,
                 ctx: AuthContext = Depends(require_platform("plans:manage")),
                 db: Session = Depends(get_db)) -> dict[str, Any]:
    p = _plan(db, key)
    price = db.get(PlanPrice, price_id)
    if price is None or price.plan_id != p.id:
        raise NotFound("Price not found")
    price.is_active = False
    db.commit()
    return _plan_out(db, p)


# ---------------------------------------------------------------- connector reviews
class ReviewBody(BaseModel):
    review_status: Literal["pending_legal_review", "approved", "rejected"]
    review_notes: str = Field(default="", max_length=4000)


def _connector_out(c: ConnectorPolicy) -> dict[str, Any]:
    return {k: getattr(c, k) for k in (
        "key", "name", "access_method", "legal_basis", "data_categories", "restrictions",
        "retention_days", "review_status", "reviewed_by", "reviewed_at", "review_notes")}


@router.get("/connectors")
def connectors(ctx: AuthContext = Depends(require_platform("connectors:manage")),
               db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [_connector_out(c) for c in db.scalars(select(ConnectorPolicy)
                                                  .order_by(ConnectorPolicy.key))]


@router.patch("/connectors/{key}")
def review_connector(key: str, body: ReviewBody, request: Request,
                     ctx: AuthContext = Depends(require_platform("connectors:manage")),
                     db: Session = Depends(get_db)) -> dict[str, Any]:
    """Record the outcome of the legal review. Approval should follow a qualified review
    (Algerian law 18-07, platform terms); the reviewer and notes are kept."""
    c = db.get(ConnectorPolicy, key)
    if c is None:
        raise NotFound("Connector not found")
    me = db.get(User, ctx.user_id)
    c.review_status, c.review_notes = body.review_status, body.review_notes
    c.reviewed_by, c.reviewed_at = (me.email if me else str(ctx.user_id)), datetime.now(UTC)
    c.updated_at = datetime.now(UTC)
    record(db, tenant_id=ctx.tenant_id, actor_user_id=ctx.user_id,
           action="platform.connector_reviewed", target_type="connector",
           meta={"connector": key, "status": body.review_status}, request=request)
    db.commit()
    return _connector_out(c)


# ------------------------------------------------------------------------ AynPulse Scanner
# Scanner accounts (collection agents) may send collections to AynPulse from sign-up on. Only
# platform administrators revoke (or restore) that access; the change is written to the
# account's own Scanner audit trail.
class ScannerAccessIn(BaseModel):
    reason: str = Field(default="", max_length=500)


@router.get("/scanner/accounts")
def scanner_accounts(ctx: AuthContext = Depends(require_platform("scanner:manage")),
                     db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [dict(r._mapping) for r in db.execute(text("SELECT * FROM admin_scanner_accounts()"))]


def _set_scanner_access(db: Session, ctx: AuthContext, request: Request,
                        account_id: uuid.UUID, active: bool, reason: str) -> dict[str, Any]:
    from sqlalchemy.exc import DBAPIError

    from app.db.session import set_scanner_context
    from app.scanner.audit import record as scanner_record

    try:
        db.execute(text("SELECT admin_scanner_set_access(:a, :on, :r)"),
                   {"a": account_id, "on": active, "r": reason})
    except DBAPIError as e:
        if getattr(e.orig, "sqlstate", None) == "P0002":
            db.rollback()
            raise NotFound("Scanner account not found") from e
        raise
    set_scanner_context(db, account_id=account_id)
    scanner_record(db, account_id=account_id,
                   action="access.restored" if active else "access.revoked",
                   meta={"by_platform_admin": str(ctx.user_id), **({"reason": reason} if reason
                                                                    else {})},
                   request=request)
    _leave(db, ctx)
    db.commit()
    row = db.execute(text("SELECT * FROM admin_scanner_accounts() WHERE account_id = :a"),
                     {"a": account_id}).one()
    return dict(row._mapping)


@router.post("/scanner/accounts/{account_id}/revoke")
def revoke_scanner_access(account_id: uuid.UUID, body: ScannerAccessIn, request: Request,
                          ctx: AuthContext = Depends(require_platform("scanner:manage")),
                          db: Session = Depends(get_db)) -> dict[str, Any]:
    return _set_scanner_access(db, ctx, request, account_id, False, body.reason.strip())


@router.post("/scanner/accounts/{account_id}/restore")
def restore_scanner_access(account_id: uuid.UUID, request: Request,
                           ctx: AuthContext = Depends(require_platform("scanner:manage")),
                           db: Session = Depends(get_db)) -> dict[str, Any]:
    return _set_scanner_access(db, ctx, request, account_id, True, "")


# Phase 7: sent screenshots AynPulse could not attribute to a brand with confidence wait here;
# the administrator picks the followed brands (delivered to every organisation following them)
# or discards the screenshot.
class ScannerDecisionIn(BaseModel):
    brands: list[str] = Field(default_factory=list, max_length=50)
    discard: bool = False


@router.get("/scanner/review")
def scanner_review_queue(ctx: AuthContext = Depends(require_platform("scanner:manage")),
                         db: Session = Depends(get_db)) -> dict[str, Any]:
    from app.scanner import review
    return review.pending(db, ctx)


@router.get("/scanner/brands")
def scanner_brands(ctx: AuthContext = Depends(require_platform("scanner:manage")),
                   db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    from app.scanner import review
    return review.brands(db)


@router.get("/scanner/items/{item_id}/image")
def scanner_item_image(item_id: uuid.UUID,
                       ctx: AuthContext = Depends(require_platform("scanner:manage")),
                       db: Session = Depends(get_db)) -> Response:
    from app.scanner import review
    data, mime = review.image(db, ctx, item_id)
    return Response(data, media_type=mime, headers={
        "cache-control": "private, max-age=300", "x-content-type-options": "nosniff",
        "content-security-policy": "default-src 'none'; sandbox"})


@router.post("/scanner/review/{item_id}")
def scanner_review_decide(item_id: uuid.UUID, body: ScannerDecisionIn,
                          ctx: AuthContext = Depends(require_platform("scanner:manage")),
                          db: Session = Depends(get_db)) -> dict[str, Any]:
    from app.scanner import review
    out = review.decide(db, ctx, item_id, brand_names=body.brands, discard=body.discard)
    db.commit()
    return out


# ------------------------------------------------------------- reference list of sectors
class SectorGroupIn(BaseModel):
    name_fr: str = Field(min_length=1, max_length=150)
    name_en: str = Field(default="", max_length=150)
    name_ar: str = Field(default="", max_length=150)


class SectorGroupPatch(BaseModel):
    name_fr: str | None = Field(default=None, min_length=1, max_length=150)
    name_en: str | None = Field(default=None, max_length=150)
    name_ar: str | None = Field(default=None, max_length=150)
    sort_order: int | None = Field(default=None, ge=0, le=100000)
    active: bool | None = None


class SectorEntryIn(SectorGroupIn):
    group_id: uuid.UUID


class SectorEntryPatch(SectorGroupPatch):
    group_id: uuid.UUID | None = None


def _slug(name: str, taken: set[str]) -> str:
    import re
    import unicodedata
    base = re.sub(r"[^a-z0-9]+", "_", unicodedata.normalize("NFKD", name).encode(
        "ascii", "ignore").decode().lower()).strip("_")[:50] or "sector"
    key, i = base, 2
    while key in taken:
        key, i = f"{base}_{i}", i + 1
    return key


def _clean_names(data: dict[str, Any]) -> dict[str, Any]:
    return {k: (" ".join(v.split()) if isinstance(v, str) else v) for k, v in data.items()}


@router.get("/sector-catalog")
def admin_sector_catalog(ctx: AuthContext = Depends(require_platform("sectors:manage")),
                         db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    """The whole reference list, retired entries included."""
    from app.modules.catalog.router import reference_list
    return [g.model_dump() for g in reference_list(db, include_inactive=True)]


@router.post("/sector-catalog/groups", status_code=201)
def add_sector_group(body: SectorGroupIn, request: Request,
                     ctx: AuthContext = Depends(require_platform("sectors:manage")),
                     db: Session = Depends(get_db)) -> dict[str, Any]:
    from app.db.models import SectorGroup
    data = _clean_names(body.model_dump())
    taken = set(db.scalars(select(SectorGroup.key)))
    last = db.scalar(select(text("coalesce(max(sort_order), 0)")).select_from(SectorGroup)) or 0
    g = SectorGroup(key=_slug(data["name_fr"], taken), sort_order=int(last) + 10, **data)
    db.add(g)
    record(db, tenant_id=ctx.tenant_id, actor_user_id=ctx.user_id,
           action="platform.sector_group_added", target_type="sector_group",
           meta={"name": g.name_fr}, request=request)
    db.commit()
    return {"id": g.id, "key": g.key}


@router.patch("/sector-catalog/groups/{group_id}")
def update_sector_group(group_id: uuid.UUID, body: SectorGroupPatch, request: Request,
                        ctx: AuthContext = Depends(require_platform("sectors:manage")),
                        db: Session = Depends(get_db)) -> dict[str, Any]:
    from app.db.models import SectorGroup
    g = db.get(SectorGroup, group_id)
    if g is None:
        raise NotFound("Group not found")
    changes = _clean_names(body.model_dump(exclude_unset=True))
    for k, v in changes.items():
        setattr(g, k, v)
    record(db, tenant_id=ctx.tenant_id, actor_user_id=ctx.user_id,
           action="platform.sector_group_updated", target_type="sector_group",
           meta={"group": g.key, **changes}, request=request)
    db.commit()
    return {"id": g.id, "key": g.key}


def _flush_sector(db: Session) -> None:
    from sqlalchemy.exc import IntegrityError
    try:
        db.flush()
    except IntegrityError as e:
        db.rollback()
        raise AppError("This sector already exists in the group", code="duplicate",
                       status_code=409) from e


@router.post("/sector-catalog/sectors", status_code=201)
def add_sector_entry(body: SectorEntryIn, request: Request,
                     ctx: AuthContext = Depends(require_platform("sectors:manage")),
                     db: Session = Depends(get_db)) -> dict[str, Any]:
    from app.db.models import SectorCatalog, SectorGroup
    if db.get(SectorGroup, body.group_id) is None:
        raise NotFound("Group not found")
    data = _clean_names(body.model_dump())
    taken = set(db.scalars(select(SectorCatalog.key)))
    last = db.scalar(select(text("coalesce(max(sort_order), 0)")).select_from(SectorCatalog)
                     .where(SectorCatalog.group_id == body.group_id)) or 0
    c = SectorCatalog(key=_slug(data["name_fr"], taken), sort_order=int(last) + 10, **data)
    db.add(c)
    _flush_sector(db)
    record(db, tenant_id=ctx.tenant_id, actor_user_id=ctx.user_id,
           action="platform.sector_added", target_type="sector", meta={"name": c.name_fr},
           request=request)
    db.commit()
    return {"id": c.id, "key": c.key}


@router.patch("/sector-catalog/sectors/{sector_id}")
def update_sector_entry(sector_id: uuid.UUID, body: SectorEntryPatch, request: Request,
                        ctx: AuthContext = Depends(require_platform("sectors:manage")),
                        db: Session = Depends(get_db)) -> dict[str, Any]:
    """Rename, move to another group, or retire (active=false): brands that already use a
    retired sector keep it; it is no longer offered."""
    from app.db.models import SectorCatalog, SectorGroup
    c = db.get(SectorCatalog, sector_id)
    if c is None:
        raise NotFound("Sector not found")
    changes = _clean_names(body.model_dump(exclude_unset=True))
    if changes.get("group_id") and db.get(SectorGroup, changes["group_id"]) is None:
        raise NotFound("Group not found")
    for k, v in changes.items():
        setattr(c, k, v)
    _flush_sector(db)
    record(db, tenant_id=ctx.tenant_id, actor_user_id=ctx.user_id,
           action="platform.sector_updated", target_type="sector",
           meta={"sector": c.key, **{k: str(v) for k, v in changes.items()}}, request=request)
    db.commit()
    return {"id": c.id, "key": c.key}
