"""Platform agents acting inside one organisation from the administration console.

`tenant_scope(capability)` checks the caller has the internal role for it, switches the database
context to the organisation in the path (RLS then applies to it as to its own members) and returns
an `AuthContext` bound to it, so organisation-scoped code runs unchanged. Every change made this
way is written to that organisation's own audit log.
"""

import uuid
from collections.abc import Callable
from dataclasses import replace

from fastapi import Depends
from sqlalchemy.orm import Session

from app.api.deps import AuthContext
from app.core.errors import NotFound
from app.db.models import Tenant
from app.db.session import get_db, set_context
from app.modules.admin.roles import require_platform


def tenant_scope(capability: str) -> Callable[..., AuthContext]:
    allowed = require_platform(capability)

    def _dep(tenant_id: uuid.UUID, ctx: AuthContext = Depends(allowed),
             db: Session = Depends(get_db)) -> AuthContext:
        set_context(db, tenant_id=tenant_id, user_id=ctx.user_id)
        if db.get(Tenant, tenant_id) is None:
            raise NotFound("Organization not found")
        return replace(ctx, tenant_id=tenant_id)

    return _dep


platform_tenant = tenant_scope("social:manage")
