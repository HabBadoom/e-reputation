"""What was agreed with one client: contractual amount and conditions.

Revision ID: 0052_contract_amount
Revises: 0051_member_permissions
Create Date: 2026-12-28

- `subscriptions.contract_amount_minor`: amount excluding tax per billing period, in the
  subscription's currency. NULL: nothing agreed apart, the plan's price applies.
- `subscriptions.terms`: conditions shown to the client (`notes` stays internal).

Written by the platform team only (existing trigger `subscription_guard`).
"""

from alembic import op

revision = "0052_contract_amount"
down_revision = "0051_member_permissions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    ALTER TABLE subscriptions
      ADD COLUMN contract_amount_minor bigint CHECK (contract_amount_minor >= 0),
      ADD COLUMN terms text NOT NULL DEFAULT '';
    """)


def downgrade() -> None:
    op.execute("""
    ALTER TABLE subscriptions DROP COLUMN IF EXISTS contract_amount_minor,
      DROP COLUMN IF EXISTS terms;
    """)
