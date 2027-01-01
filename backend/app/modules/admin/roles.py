"""Internal roles of the AynPulse team and what each one may do.

The role is `users.platform_role` (migration 0050). Every console route asks for a capability,
never for a role, so this table is the only place that decides. Anything not listed is refused.
The console sends the same list to the browser to draw its menu: that is presentation, the
check is here, on every request.
"""

import uuid
from collections.abc import Callable

from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth, require
from app.core.config import get_settings
from app.core.errors import AppError
from app.db.models import User, UserMfa
from app.db.session import get_db

_ALL = frozenset({"overview:read", "customers:read"})
_COMMERCIAL = frozenset({"customers:write", "subscriptions:read", "subscriptions:write",
                         "plans:manage", "sectors:manage"})
_TECHNICAL = frozenset({"connectors:manage", "social:manage", "collectors:manage",
                        "scanner:manage", "agents:manage", "nlp:manage", "queues:read"})
_RESERVED = frozenset({"audit:read", "staff:manage"})

ROLE_CAPABILITIES: dict[str, frozenset[str]] = {
    "super_admin": _ALL | _COMMERCIAL | _TECHNICAL | _RESERVED,
    "platform_manager": _ALL | _COMMERCIAL,
    "technical_admin": _ALL | _TECHNICAL,
    "support": _ALL,
}
CAPABILITIES = ROLE_CAPABILITIES["super_admin"]
# super_admin is given by an operator, in the database.
ASSIGNABLE_ROLES = ("platform_manager", "technical_admin", "support")


def role_capabilities(role: str | None) -> frozenset[str]:
    return ROLE_CAPABILITIES.get(role or "", frozenset())


def _mfa_missing(db: Session, user_id: uuid.UUID) -> bool:
    if not get_settings().admin_require_mfa:
        return False
    mfa = db.get(UserMfa, user_id)
    return mfa is None or mfa.enabled_at is None


def active_capabilities(db: Session, user_id: uuid.UUID) -> frozenset[str]:
    """What this person may do right now; empty for clients and without two-step verification."""
    caps = role_capabilities(db.scalar(select(User.platform_role).where(User.id == user_id)))
    return frozenset() if caps and _mfa_missing(db, user_id) else caps


def in_team(db: Session, ctx: AuthContext) -> bool:
    """A member of the AynPulse team who may work on analyses, seen from a client's space."""
    return "nlp:manage" in active_capabilities(db, ctx.user_id)


def require_team(perm: str) -> Callable[..., AuthContext]:
    """In a client's space, for the AynPulse team only: the member's permission and the internal
    role are both needed. No client role gives it, owner included."""
    allowed = require(perm)

    def _dep(ctx: AuthContext = Depends(allowed), db: Session = Depends(get_db)) -> AuthContext:
        if not in_team(db, ctx):
            raise AppError("For the AynPulse team only", code="forbidden", status_code=403)
        return ctx

    return _dep


def require_platform(cap: str) -> Callable[..., AuthContext]:
    """Dependency factory: `ctx: AuthContext = Depends(require_platform("plans:manage"))`."""
    if cap not in CAPABILITIES:
        raise ValueError(f"unknown capability {cap}")

    def _dep(ctx: AuthContext = Depends(get_auth), db: Session = Depends(get_db)) -> AuthContext:
        role = db.scalar(select(User.platform_role).where(User.id == ctx.user_id))
        if role is None:
            raise AppError("Platform administrators only", code="forbidden", status_code=403)
        if _mfa_missing(db, ctx.user_id):
            raise AppError("Enable two-step verification to use the admin console",
                           code="mfa_required", status_code=403)
        if cap not in role_capabilities(role):
            raise AppError(f"Your internal role does not include: {cap}",
                           code="platform_role", status_code=403)
        return ctx

    return _dep
