"""Console pages that look at the platform itself: internal team, audit log, job queues.

The SQL functions behind them (migration 0050) check the internal role a second time.
"""

import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, EmailStr
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.api.deps import AuthContext
from app.core.errors import AppError, NotFound
from app.db.session import get_db
from app.modules.admin.roles import ASSIGNABLE_ROLES, ROLE_CAPABILITIES, require_platform
from app.modules.audit.service import record

router = APIRouter(prefix="/admin", tags=["admin"])


# ---------------------------------------------------------------- internal team
class StaffIn(BaseModel):
    email: EmailStr
    role: Literal["platform_manager", "technical_admin", "support"] | None   # None: leaves


def _staff(db: Session) -> dict[str, Any]:
    return {"items": [dict(r._mapping) for r in db.execute(text("SELECT * FROM admin_staff()"))],
            "roles": {k: sorted(v) for k, v in ROLE_CAPABILITIES.items()},
            "assignable": list(ASSIGNABLE_ROLES)}


@router.get("/staff")
def staff(ctx: AuthContext = Depends(require_platform("staff:manage")),
          db: Session = Depends(get_db)) -> dict[str, Any]:
    return _staff(db)


@router.post("/staff")
def set_staff_role(body: StaffIn, request: Request,
                   ctx: AuthContext = Depends(require_platform("staff:manage")),
                   db: Session = Depends(get_db)) -> dict[str, Any]:
    """Give, change or remove one of the limited roles. The person already has an account with a
    verified address; a super administrator is never changed from here."""
    try:
        r = db.execute(text("SELECT user_id, previous FROM admin_set_staff_role(:e, :r)"),
                       {"e": body.email, "r": body.role}).one()
    except DBAPIError as e:
        state = getattr(e.orig, "sqlstate", None)
        db.rollback()
        if state == "P0002":
            raise NotFound("No active account with this verified address",
                           code="account_not_found") from e
        if state == "42501":
            raise AppError("A super administrator is managed on the server", status_code=403,
                           code="super_admin_protected") from e
        raise
    if r.previous != body.role:
        record(db, tenant_id=ctx.tenant_id, actor_user_id=ctx.user_id,
               action="platform.staff_role_changed", target_type="user", target_id=r.user_id,
               meta={"email": body.email.lower(), "from": r.previous, "to": body.role},
               request=request)
    out = _staff(db)
    db.commit()
    return out


# ---------------------------------------------------------------- audit log, all organizations
@router.get("/audit-logs")
def audit_logs(ctx: AuthContext = Depends(require_platform("audit:read")),
               db: Session = Depends(get_db), tenant_id: uuid.UUID | None = None,
               action: str | None = Query(default=None, max_length=80),
               limit: int = Query(default=50, ge=1, le=200),
               offset: int = Query(default=0, ge=0)) -> dict[str, Any]:
    """`action` filters on the beginning of the code ("platform." = what the team did)."""
    rows = [dict(r._mapping) for r in db.execute(
        text("SELECT * FROM admin_audit_logs(:t, :a, :l, :o)"),
        {"t": tenant_id, "a": action or None, "l": limit, "o": offset})]
    total = rows[0]["total"] if rows else 0
    return {"items": [{k: v for k, v in r.items() if k != "total"} for r in rows],
            "total": total, "limit": limit, "offset": offset}


# ---------------------------------------------------------------- job queues (read only)
@router.get("/jobs")
def jobs(ctx: AuthContext = Depends(require_platform("queues:read")),
         db: Session = Depends(get_db)) -> dict[str, Any]:
    return db.execute(text("SELECT admin_jobs()")).scalar_one()
