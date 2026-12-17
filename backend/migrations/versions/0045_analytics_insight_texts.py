"""Cache of the AI's sentences of the Analytics "Insights" tab (app/modules/analytics/insights.py).

Revision ID: 0045_analytics_insight_texts
Revises: 0044_relevance_foreign_press
Create Date: 2026-12-17

One row per organization and set of numbers (key = hash of the insights' numbers, the brand
and the language): the same numbers never cost a second AI call. Rows older than 7 days are
removed when a new one is written.
"""

import os

from alembic import op

revision = "0045_analytics_insight_texts"
down_revision = "0044_relevance_foreign_press"
branch_labels = None
depends_on = None

APP_ROLE = os.environ.get("REPINTEL_DB_APP_ROLE", "repintel_app")


def upgrade() -> None:
    op.execute(f"""
    CREATE TABLE analytics_insight_texts (
      tenant_id uuid NOT NULL REFERENCES tenants (id) ON DELETE CASCADE,
      key text NOT NULL,
      body jsonb NOT NULL,
      created_at timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY (tenant_id, key)
    );
    ALTER TABLE analytics_insight_texts ENABLE ROW LEVEL SECURITY;
    ALTER TABLE analytics_insight_texts FORCE ROW LEVEL SECURITY;
    CREATE POLICY tenant_isolation ON analytics_insight_texts
      USING (tenant_id = app_current_tenant()) WITH CHECK (tenant_id = app_current_tenant());
    GRANT SELECT, INSERT, UPDATE, DELETE ON analytics_insight_texts TO {APP_ROLE};
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS analytics_insight_texts")
