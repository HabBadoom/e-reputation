"""Per-organization limits set by the operator, on top of the plan (docs/billing.md).

Revision ID: 0034_limit_overrides
Revises: 0033_brand_assistant
Create Date: 2026-12-13

`subscriptions.limit_overrides`: {entitlement key: number, or null for no limit}. A key that is
absent follows the plan. Lets the operator give one client 15 tracked names on a plan of 10
without creating a plan.
"""

from alembic import op

revision = "0034_limit_overrides"
down_revision = "0033_brand_assistant"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    ALTER TABLE subscriptions ADD COLUMN limit_overrides jsonb NOT NULL DEFAULT '{}'
      CHECK (jsonb_typeof(limit_overrides) = 'object');
    """)


def downgrade() -> None:
    op.execute("ALTER TABLE subscriptions DROP COLUMN IF EXISTS limit_overrides")
