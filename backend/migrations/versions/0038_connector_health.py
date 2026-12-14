"""Platform-wide health of a collection provider, shown in the operator console.

Revision ID: 0038_connector_health
Revises: 0037_relevance_parent
Create Date: 2026-12-14

`connector_health`: the last problem a provider reported (for example Serper refusing advanced
queries on a free account, or credits exhausted) and when it last answered normally. No tenant
data: one row per provider. Only the operator console reads it; clients never see providers.
"""

import os

from alembic import op

revision = "0038_connector_health"
down_revision = "0037_relevance_parent"
branch_labels = None
depends_on = None

APP_ROLE = os.environ.get("REPINTEL_DB_APP_ROLE", "repintel_app")


def upgrade() -> None:
    op.execute(f"""
    CREATE TABLE connector_health (
      key text PRIMARY KEY REFERENCES connector_policies(key) ON DELETE CASCADE,
      problem text,
      problem_at timestamptz,
      last_ok_at timestamptz,
      updated_at timestamptz NOT NULL DEFAULT now()
    );
    GRANT SELECT, INSERT, UPDATE ON connector_health TO {APP_ROLE};
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS connector_health")
