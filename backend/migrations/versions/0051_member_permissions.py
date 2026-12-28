"""Billing role, permissions of one member, audit log closed to clients.

Revision ID: 0051_member_permissions
Revises: 0050_platform_roles
Create Date: 2026-12-28

- Role `billing` (subscription and invoices only).
- `membership_permissions`: what the organization gives or withdraws for one member, on top of
  the role ("allow" / "deny"). Only a fixed list is delegable (`tenancy/permissions.py`).
- `audit:read` disappears: the audit log is read from the administration console (0050). The
  logs themselves are untouched.
"""

import os
import uuid

from alembic import op

revision = "0051_member_permissions"
down_revision = "0050_platform_roles"
branch_labels = None
depends_on = None

APP_ROLE = os.environ.get("REPINTEL_DB_APP_ROLE", "repintel_app")
BILLING = ("tenant:read", "billing:read", "billing:manage")


def _id(kind: str, key: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"repintel:{kind}:{key}")


def upgrade() -> None:
    op.execute(f"""
    INSERT INTO roles (id, key, name, rank) VALUES ('{_id("role", "billing")}', 'billing',
      'Billing manager', 5);
    INSERT INTO role_permissions SELECT '{_id("role", "billing")}', id FROM permissions
      WHERE key IN ({", ".join(f"'{p}'" for p in BILLING)});

    DELETE FROM role_permissions WHERE permission_id IN
      (SELECT id FROM permissions WHERE key = 'audit:read');
    DELETE FROM permissions WHERE key = 'audit:read';

    ALTER TABLE memberships ADD CONSTRAINT memberships_tenant_id_uq UNIQUE (tenant_id, id);
    CREATE TABLE membership_permissions (
      tenant_id uuid NOT NULL,
      membership_id uuid NOT NULL,
      permission_id uuid NOT NULL REFERENCES permissions(id) ON DELETE CASCADE,
      effect varchar(10) NOT NULL CHECK (effect IN ('allow','deny')),
      granted_by uuid REFERENCES users(id) ON DELETE SET NULL,
      created_at timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY (membership_id, permission_id),
      FOREIGN KEY (tenant_id, membership_id) REFERENCES memberships (tenant_id, id)
        ON DELETE CASCADE
    );
    ALTER TABLE membership_permissions ENABLE ROW LEVEL SECURITY;
    ALTER TABLE membership_permissions FORCE ROW LEVEL SECURITY;
    CREATE POLICY tenant_isolation ON membership_permissions
      USING (tenant_id = app_current_tenant()) WITH CHECK (tenant_id = app_current_tenant());
    GRANT SELECT, INSERT, UPDATE, DELETE ON membership_permissions TO {APP_ROLE};
    """)


def downgrade() -> None:
    pid = _id("perm", "audit:read")
    op.execute(f"""
    DROP TABLE IF EXISTS membership_permissions;
    ALTER TABLE memberships DROP CONSTRAINT IF EXISTS memberships_tenant_id_uq;
    INSERT INTO permissions (id, key, description)
      VALUES ('{pid}', 'audit:read', 'View the audit log');
    INSERT INTO role_permissions SELECT id, '{pid}' FROM roles WHERE key IN ('owner','admin');
    UPDATE memberships SET role_id = (SELECT id FROM roles WHERE key = 'viewer')
      WHERE role_id = '{_id("role", "billing")}';
    UPDATE invitations SET role_id = (SELECT id FROM roles WHERE key = 'viewer')
      WHERE role_id = '{_id("role", "billing")}';
    DELETE FROM roles WHERE key = 'billing';
    """)
