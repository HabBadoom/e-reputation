"""Stopping a subscription from the client space; the existing offers become visible.

Revision ID: 0053_cancel_requests
Revises: 0052_contract_amount
Create Date: 2026-12-29

- `plan_change_requests.kind`: "change" or "cancel"; a cancellation carries a reason.
- `subscriptions.ends_at`: the subscription stops on that date (end of the period already
  paid). The daily job then marks it canceled; `plan_info()` applies it at once.
- The five offers prepared in 0009 become active, so that clients see them ("price on request"
  until a price is set in the console).
"""

from alembic import op

revision = "0053_cancel_requests"
down_revision = "0052_contract_amount"
branch_labels = None
depends_on = None

REASONS = ("too_expensive", "not_used", "missing_feature", "results", "other_solution",
           "activity_ends", "other")


def upgrade() -> None:
    reasons = ", ".join(f"'{r}'" for r in REASONS)
    op.execute(f"""
    ALTER TABLE plan_change_requests
      ADD COLUMN kind varchar(10) NOT NULL DEFAULT 'change' CHECK (kind IN ('change','cancel')),
      ADD COLUMN reason varchar(30) CHECK (reason IN ({reasons})),
      ADD CONSTRAINT plan_change_reason_ck CHECK ((kind = 'cancel') = (reason IS NOT NULL));
    ALTER TABLE subscriptions ADD COLUMN ends_at timestamptz;

    -- Trials past their end date expire, subscriptions past their planned end are canceled
    -- (collection stops; data stays readable).
    CREATE OR REPLACE FUNCTION expire_trials() RETURNS SETOF uuid
      LANGUAGE sql SECURITY DEFINER SET search_path = public, pg_temp AS $$
      UPDATE subscriptions SET
          status = CASE WHEN ends_at <= now() THEN 'canceled' ELSE 'expired' END,
          canceled_at = CASE WHEN ends_at <= now() THEN now() ELSE canceled_at END
        WHERE (status = 'trialing' AND trial_ends_at IS NOT NULL AND trial_ends_at < now())
           OR (status IN ('trialing','active','past_due') AND ends_at <= now())
      RETURNING tenant_id
    $$;

    UPDATE plans SET is_active = true, updated_at = now()
      WHERE key IN ('starter','professional','business','agency','enterprise') AND is_public;
    """)


def downgrade() -> None:
    op.execute("""
    CREATE OR REPLACE FUNCTION expire_trials() RETURNS SETOF uuid
      LANGUAGE sql SECURITY DEFINER SET search_path = public, pg_temp AS $$
      UPDATE subscriptions SET status = 'expired'
        WHERE status = 'trialing' AND trial_ends_at IS NOT NULL AND trial_ends_at < now()
      RETURNING tenant_id
    $$;
    ALTER TABLE subscriptions DROP COLUMN IF EXISTS ends_at;
    DELETE FROM plan_change_requests WHERE kind = 'cancel';
    ALTER TABLE plan_change_requests DROP CONSTRAINT IF EXISTS plan_change_reason_ck,
      DROP COLUMN IF EXISTS reason, DROP COLUMN IF EXISTS kind;
    """)
