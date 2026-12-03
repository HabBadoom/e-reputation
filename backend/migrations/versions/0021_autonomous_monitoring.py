"""Autonomous monitoring: automatic social searches, Facebook discovery, project coverage.

Revision ID: 0021_autonomous_monitoring
Revises: 0020_product_name
Create Date: 2026-12-03

Product-owner request (2026-12-03): a client enters its keywords and the platform searches
Algeria on the web and social networks by itself.

- `monitoring_projects.auto_social`: the project's brand terms (and competitor names when
  competitors are included) become YouTube searches (region DZ) and TikTok searches/hashtags
  automatically. Sources created this way carry `auto_term`; deleting one records it in
  `auto_excluded` so it is not created again.
- `monitoring_projects.facebook_discovery` (`off` / `suggest` / `auto`): public Facebook Pages
  and groups found through Google (country DZ) become suggestions the client accepts; in `auto`
  mode public groups are added automatically (Pages always need confirmation: a Page address
  cannot be told apart from a personal profile's).
- `source_suggestions`: discovered candidates with evidence (hits, terms, title, snippet).
"""

import os

from alembic import op

revision = "0021_autonomous_monitoring"
down_revision = "0020_product_name"
branch_labels = None
depends_on = None

APP_ROLE = os.environ.get("REPINTEL_DB_APP_ROLE", "repintel_app")


def upgrade() -> None:
    op.execute(f"""
    ALTER TABLE monitoring_projects
      ADD COLUMN auto_social boolean NOT NULL DEFAULT true,
      ADD COLUMN facebook_discovery varchar(10) NOT NULL DEFAULT 'suggest'
        CHECK (facebook_discovery IN ('off', 'suggest', 'auto')),
      ADD COLUMN discovery_at timestamptz,
      ADD COLUMN auto_excluded jsonb NOT NULL DEFAULT '[]'::jsonb;

    ALTER TABLE sources ADD COLUMN auto_term varchar(200);
    ALTER TABLE sources DROP CONSTRAINT sources_discovered_via_check;
    ALTER TABLE sources ADD CONSTRAINT sources_discovered_via_check
      CHECK (discovered_via IN ('manual', 'search', 'feed_discovery', 'auto',
                                'facebook_discovery'));
    ALTER TABLE sources ADD CONSTRAINT sources_auto_term_social
      CHECK (auto_term IS NULL OR project_id IS NOT NULL);

    CREATE TABLE source_suggestions (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
      project_id uuid NOT NULL,
      kind varchar(20) NOT NULL CHECK (kind IN ('facebook_page', 'facebook_group')),
      url varchar(1000) NOT NULL,
      title text NOT NULL DEFAULT '',
      snippet text NOT NULL DEFAULT '',
      terms text[] NOT NULL DEFAULT '{{}}',
      hits int NOT NULL DEFAULT 1 CHECK (hits >= 1),
      status varchar(10) NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'accepted', 'dismissed')),
      source_id uuid,
      decided_by uuid REFERENCES users(id) ON DELETE SET NULL,
      decided_at timestamptz,
      first_seen_at timestamptz NOT NULL DEFAULT now(),
      last_seen_at timestamptz NOT NULL DEFAULT now(),
      UNIQUE (tenant_id, id),
      FOREIGN KEY (tenant_id, project_id) REFERENCES monitoring_projects (tenant_id, id)
        ON DELETE CASCADE,
      FOREIGN KEY (tenant_id, source_id) REFERENCES sources (tenant_id, id)
        ON DELETE SET NULL (source_id)
    );
    CREATE UNIQUE INDEX source_suggestions_url_uq
      ON source_suggestions (tenant_id, project_id, kind, lower(url));
    CREATE INDEX source_suggestions_pending_idx
      ON source_suggestions (tenant_id, project_id, status, hits DESC);
    ALTER TABLE source_suggestions ENABLE ROW LEVEL SECURITY;
    ALTER TABLE source_suggestions FORCE ROW LEVEL SECURITY;
    CREATE POLICY tenant_isolation ON source_suggestions
      USING (tenant_id = app_current_tenant()) WITH CHECK (tenant_id = app_current_tenant());
    GRANT SELECT, INSERT, UPDATE, DELETE ON source_suggestions TO {APP_ROLE};
    """)


def downgrade() -> None:
    op.execute("""
    DROP TABLE source_suggestions;
    DELETE FROM sources WHERE discovered_via IN ('auto', 'facebook_discovery')
      AND auto_term IS NOT NULL;
    UPDATE sources SET discovered_via = 'manual'
      WHERE discovered_via IN ('auto', 'facebook_discovery');
    ALTER TABLE sources DROP CONSTRAINT sources_auto_term_social;
    ALTER TABLE sources DROP CONSTRAINT sources_discovered_via_check;
    ALTER TABLE sources ADD CONSTRAINT sources_discovered_via_check
      CHECK (discovered_via IN ('manual', 'search', 'feed_discovery'));
    ALTER TABLE sources DROP COLUMN auto_term;
    ALTER TABLE monitoring_projects DROP COLUMN auto_social,
      DROP COLUMN facebook_discovery, DROP COLUMN discovery_at, DROP COLUMN auto_excluded;
    """)
