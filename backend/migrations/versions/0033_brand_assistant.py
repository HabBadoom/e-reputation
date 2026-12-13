"""Brand assistant: AI-prepared catalog drafts, reviewed by the client (docs/brand-assistant.md).

Revision ID: 0033_brand_assistant
Revises: 0032_sector_catalog
Create Date: 2026-12-13

- `catalog_drafts`: what the assistant proposes for a brand (products by sector, spellings,
  competitors, context and exclusion words, with sources), edited by the client, submitted,
  then approved or rejected by the organization's administrator. Nothing is monitored before
  approval.
- Permission `catalog:approve` (owner, admin).
- Entitlement `max_brand_assistant_runs_per_day`: a quota of its own, not taken from the
  monthly AI calls.
- Usage metric `assistant_calls` (for the operator's view).
"""

import os
import uuid

from alembic import op

revision = "0033_brand_assistant"
down_revision = "0032_sector_catalog"
branch_labels = None
depends_on = None

APP_ROLE = os.environ.get("REPINTEL_DB_APP_ROLE", "repintel_app")
METRICS = ("mentions_collected", "search_queries", "ai_calls", "ai_tokens", "browser_missions",
           "reports_generated", "agent_tasks", "emails_sent", "facebook_posts",
           "facebook_comments", "tiktok_results", "reddit_results", "linkedin_results",
           "youtube_results", "youtube_units", "instagram_posts", "instagram_comments")
RUNS = {"trial": 3, "starter": 3, "professional": 5, "business": 5, "agency": 10,
        "enterprise": 10, "unlimited": None}


def _id(kind: str, key: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"repintel:{kind}:{key}")


def _in(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in values)


def upgrade() -> None:
    x = op.execute
    x(f"""
    CREATE TABLE catalog_drafts (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      tenant_id uuid NOT NULL REFERENCES tenants (id) ON DELETE CASCADE,
      brand_id uuid,
      name varchar(200) NOT NULL CHECK (length(trim(name)) > 0),
      own_brands text[] NOT NULL DEFAULT '{{}}',
      status varchar(20) NOT NULL DEFAULT 'generating' CHECK (status IN
        ('generating', 'ready', 'failed', 'submitted', 'approved', 'rejected')),
      proposal jsonb NOT NULL DEFAULT '{{}}',
      evidence jsonb NOT NULL DEFAULT '[]',
      error varchar(200),
      review_note text NOT NULL DEFAULT '',
      created_by uuid,
      submitted_by uuid,
      submitted_at timestamptz,
      reviewed_by uuid,
      reviewed_at timestamptz,
      created_at timestamptz NOT NULL DEFAULT now(),
      updated_at timestamptz NOT NULL DEFAULT now(),
      FOREIGN KEY (tenant_id, brand_id) REFERENCES brands (tenant_id, id) ON DELETE SET NULL
        (brand_id)
    );
    CREATE INDEX catalog_drafts_tenant_idx ON catalog_drafts (tenant_id, created_at DESC);
    ALTER TABLE catalog_drafts ENABLE ROW LEVEL SECURITY;
    ALTER TABLE catalog_drafts FORCE ROW LEVEL SECURITY;
    CREATE POLICY tenant_isolation ON catalog_drafts
      USING (tenant_id = app_current_tenant()) WITH CHECK (tenant_id = app_current_tenant());
    GRANT SELECT, INSERT, UPDATE, DELETE ON catalog_drafts TO {APP_ROLE};

    ALTER TABLE usage_events DROP CONSTRAINT usage_events_metric_check;
    ALTER TABLE usage_events ADD CONSTRAINT usage_events_metric_check
      CHECK (metric IN ({_in((*METRICS, "assistant_calls"))}));
    """)
    pid = _id("perm", "catalog:approve")
    x(f"INSERT INTO permissions (id, key, description) VALUES ('{pid}', 'catalog:approve', "
      "'Approve the catalog prepared by the brand assistant')")
    for r in ("owner", "admin"):
        x(f"INSERT INTO role_permissions VALUES ('{_id('role', r)}', '{pid}')")
    for plan, v in RUNS.items():
        x("INSERT INTO plan_entitlements SELECT id, 'max_brand_assistant_runs_per_day', "
          f"{'NULL' if v is None else v} FROM plans WHERE id = '{_id('plan', plan)}' "
          "ON CONFLICT DO NOTHING")


def downgrade() -> None:
    pid = _id("perm", "catalog:approve")
    op.execute(f"""
    DELETE FROM plan_entitlements WHERE key = 'max_brand_assistant_runs_per_day';
    DELETE FROM role_permissions WHERE permission_id = '{pid}';
    DELETE FROM permissions WHERE id = '{pid}';
    DELETE FROM usage_events WHERE metric = 'assistant_calls';
    ALTER TABLE usage_events DROP CONSTRAINT usage_events_metric_check;
    ALTER TABLE usage_events ADD CONSTRAINT usage_events_metric_check
      CHECK (metric IN ({_in(METRICS)}));
    DROP TABLE IF EXISTS catalog_drafts;
    """)
