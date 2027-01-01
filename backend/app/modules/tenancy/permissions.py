"""Permissions of one member: the role, plus what the organization gives or withdraws.

Only the permissions below can be set per person. Managing members, the organization itself and
deletions stay tied to the role. Each one lists the permission it is useless without.
"""

import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import MembershipPermission, Permission

DELEGABLE: dict[str, str] = {
    "billing:read": "tenant:read",
    "billing:manage": "billing:read",
    "brands:write": "brands:read",
    "monitoring:write": "monitoring:read",
    "sources:write": "sources:read",
    "alerts:manage": "alerts:read",
    "reports:create": "reports:read",
    "nlp:correct": "mentions:read",
    "ai:run": "ai:read",
    "ai:approve": "ai:read",
    "catalog:approve": "brands:read",
}


def overrides(db: Session, membership_id: uuid.UUID) -> dict[str, str]:
    return dict(db.execute(
        select(Permission.key, MembershipPermission.effect)
        .join(Permission, Permission.id == MembershipPermission.permission_id)
        .where(MembershipPermission.membership_id == membership_id)).tuples().all())


def apply(role_permissions: frozenset[str], over: dict[str, str]) -> frozenset[str]:
    allowed = {k for k, e in over.items() if e == "allow" and k in DELEGABLE}
    denied = {k for k, e in over.items() if e == "deny" and k in DELEGABLE}
    return frozenset((role_permissions | allowed) - denied)


def clear(db: Session, membership_id: uuid.UUID) -> None:
    db.execute(delete(MembershipPermission)
               .where(MembershipPermission.membership_id == membership_id))
