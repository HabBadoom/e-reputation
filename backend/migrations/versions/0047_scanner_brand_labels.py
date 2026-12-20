"""Scanner: the brand an agent names for a collection, and the names already typed.

- `scanner_collection_sessions.brand_label`: the brand the agent says the collection is about
  (required to send). At sending it takes precedence over automatic attribution when it is a
  followed brand's name or alias; otherwise the screenshots go to the admin review queue.
- `scanner_brand_labels`: every name typed by an agent, shared by all Scanner agents for the
  suggestions (only what agents typed: AynPulse's followed brands are never listed to them).

Revision ID: 0047_scanner_brand_labels
Revises: 0046_reports_analytics
Create Date: 2026-12-20
"""

import os

from alembic import op

revision = "0047_scanner_brand_labels"
down_revision = "0046_reports_analytics"
branch_labels = None
depends_on = None

APP_ROLE = os.environ.get("REPINTEL_DB_APP_ROLE", "repintel_app")


def upgrade() -> None:
    op.execute(f"""
    ALTER TABLE scanner_collection_sessions ADD COLUMN brand_label varchar(120);
    ALTER TABLE scanner_attributions DROP CONSTRAINT scanner_attributions_method_check;
    ALTER TABLE scanner_attributions ADD CONSTRAINT scanner_attributions_method_check
      CHECK (method IN ('keywords','ai','admin','agent'));

    CREATE TABLE scanner_brand_labels (
      key varchar(120) PRIMARY KEY,
      label varchar(120) NOT NULL,
      created_by uuid REFERENCES scanner_accounts(id) ON DELETE SET NULL,
      uses integer NOT NULL DEFAULT 1,
      created_at timestamptz NOT NULL DEFAULT now(),
      last_used_at timestamptz NOT NULL DEFAULT now()
    );
    ALTER TABLE scanner_brand_labels ENABLE ROW LEVEL SECURITY;
    ALTER TABLE scanner_brand_labels FORCE ROW LEVEL SECURITY;
    -- Any signed-in Scanner agent (never an AynPulse request).
    CREATE POLICY scanner_brand_labels_agents ON scanner_brand_labels
      USING (app_current_scanner_account() IS NOT NULL)
      WITH CHECK (app_current_scanner_account() IS NOT NULL);
    GRANT SELECT, INSERT ON scanner_brand_labels TO {APP_ROLE};
    GRANT UPDATE (uses, last_used_at) ON scanner_brand_labels TO {APP_ROLE};
    """)


def downgrade() -> None:
    op.execute("""
    DROP TABLE IF EXISTS scanner_brand_labels;
    UPDATE scanner_attributions SET method = 'keywords' WHERE method = 'agent';
    ALTER TABLE scanner_attributions DROP CONSTRAINT scanner_attributions_method_check;
    ALTER TABLE scanner_attributions ADD CONSTRAINT scanner_attributions_method_check
      CHECK (method IN ('keywords','ai','admin'));
    ALTER TABLE scanner_collection_sessions DROP COLUMN IF EXISTS brand_label;
    """)
