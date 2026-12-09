"""Saved analytics views and their scheduled e-mail (docs/analytics.md, phase P8).

Revision ID: 0025_analytics_views
Revises: 0024_analytics_enrichment
Create Date: 2026-12-09

A view is a named set of page filters (the /analytics query string), shared within the
organization. It can be e-mailed weekly or monthly to members of the organization: key
figures of the period and a link to the view. Tenant-scoped with RLS.
"""

import os

from alembic import op

revision = "0025_analytics_views"
down_revision = "0024_analytics_enrichment"
branch_labels = None
depends_on = None

APP_ROLE = os.environ.get("REPINTEL_DB_APP_ROLE", "repintel_app")


def upgrade() -> None:
    op.execute(f"""
    CREATE TABLE analytics_views (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
      name varchar(80) NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 80),
      query varchar(2000) NOT NULL DEFAULT '',
      schedule varchar(10) NOT NULL DEFAULT 'none' CHECK (schedule IN ('none','weekly','monthly')),
      recipients uuid[] NOT NULL DEFAULT '{{}}',
      last_sent_at timestamptz,
      created_by uuid REFERENCES users(id) ON DELETE SET NULL,
      created_at timestamptz NOT NULL DEFAULT now(),
      updated_at timestamptz NOT NULL DEFAULT now()
    );
    CREATE UNIQUE INDEX analytics_views_name_uq ON analytics_views (tenant_id, lower(name));
    ALTER TABLE analytics_views ENABLE ROW LEVEL SECURITY;
    ALTER TABLE analytics_views FORCE ROW LEVEL SECURITY;
    CREATE POLICY tenant_isolation ON analytics_views
      USING (tenant_id = app_current_tenant()) WITH CHECK (tenant_id = app_current_tenant());
    GRANT SELECT, INSERT, UPDATE, DELETE ON analytics_views TO {APP_ROLE};
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS analytics_views")
