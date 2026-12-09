"""Analytics enrichment (docs/analytics.md, phase P6): author followers (estimated reach),
hashtags and emojis extracted from the text, mention tags, event annotations.

Revision ID: 0024_analytics_enrichment
Revises: 0023_brand_context_words
Create Date: 2026-12-09

- `mentions.author_followers`: the author's public follower count when the collector reports
  it (TikTok today). Estimated reach = views when reported, else followers.
- `mentions.hashtags`, `mentions.emojis`: generated columns (Postgres computes them, so every
  collector, existing rows included, gets them without code of its own). Hashtags are
  lower-cased, any script (Arabic included); emojis are pictographs, skin tones dropped.
- `mention_tags` / `mention_tag_links`: the organization's own tags on mentions.
- `analytics_events`: dated annotations ("campaign launch") shown on the charts.
All three tables are tenant-scoped with RLS like the rest.
"""

import os

from alembic import op

revision = "0024_analytics_enrichment"
down_revision = "0023_brand_context_words"
branch_labels = None
depends_on = None

APP_ROLE = os.environ.get("REPINTEL_DB_APP_ROLE", "repintel_app")


def _rls(table: str) -> str:
    return f"""
    ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
    ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
    CREATE POLICY tenant_isolation ON {table}
      USING (tenant_id = app_current_tenant()) WITH CHECK (tenant_id = app_current_tenant());
    GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO {APP_ROLE};
    """


def upgrade() -> None:
    op.execute(r"""
    ALTER TABLE mentions ADD COLUMN author_followers bigint
      CHECK (author_followers IS NULL OR author_followers >= 0);

    -- '#' followed by anything that is not a space or punctuation: works for Arabic,
    -- Latin and arabizi alike, whatever the database locale.
    CREATE FUNCTION extract_hashtags(t text) RETURNS text[]
      LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
        SELECT coalesce(array_agg(DISTINCT lower(x[1])), '{}')
        FROM regexp_matches(coalesce(t, ''),
          '(?:^|[^[:alnum:]_&])#([^][[:space:]#.,;:!?()"''«»<>{}/\\|@،؛؟…“”‘’]{2,60})', 'g') AS x
    $$;
    CREATE FUNCTION extract_emojis(t text) RETURNS text[]
      LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
        SELECT coalesce(array_agg(DISTINCT x[1]), '{}')
        FROM regexp_matches(coalesce(t, ''),
          '([\U0001F300-\U0001F3FA\U0001F400-\U0001FAFF☀-➿⭐⭕❤])', 'g') AS x
    $$;
    ALTER TABLE mentions
      ADD COLUMN hashtags text[] GENERATED ALWAYS AS
        (extract_hashtags(coalesce(title, '') || ' ' || coalesce(original_text, ''))) STORED,
      ADD COLUMN emojis text[] GENERATED ALWAYS AS
        (extract_emojis(coalesce(title, '') || ' ' || coalesce(original_text, ''))) STORED;
    CREATE INDEX mentions_hashtags_idx ON mentions USING gin (hashtags);

    CREATE TABLE mention_tags (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
      name varchar(40) NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 40),
      color varchar(16) NOT NULL DEFAULT 'slate',
      created_by uuid REFERENCES users(id) ON DELETE SET NULL,
      created_at timestamptz NOT NULL DEFAULT now()
    );
    CREATE UNIQUE INDEX mention_tags_name_uq ON mention_tags (tenant_id, lower(name));
    CREATE TABLE mention_tag_links (
      tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
      mention_id uuid NOT NULL REFERENCES mentions(id) ON DELETE CASCADE,
      tag_id uuid NOT NULL REFERENCES mention_tags(id) ON DELETE CASCADE,
      created_by uuid REFERENCES users(id) ON DELETE SET NULL,
      created_at timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY (mention_id, tag_id)
    );
    CREATE INDEX mention_tag_links_tag_idx ON mention_tag_links (tenant_id, tag_id);

    CREATE TABLE analytics_events (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
      brand_id uuid REFERENCES brands(id) ON DELETE CASCADE,
      occurred_at timestamptz NOT NULL,
      label varchar(120) NOT NULL CHECK (length(btrim(label)) BETWEEN 1 AND 120),
      created_by uuid REFERENCES users(id) ON DELETE SET NULL,
      created_at timestamptz NOT NULL DEFAULT now()
    );
    CREATE INDEX analytics_events_time_idx ON analytics_events (tenant_id, occurred_at);
    """ + _rls("mention_tags") + _rls("mention_tag_links") + _rls("analytics_events"))


def downgrade() -> None:
    op.execute("""
    DROP TABLE IF EXISTS analytics_events, mention_tag_links, mention_tags;
    ALTER TABLE mentions DROP COLUMN IF EXISTS hashtags, DROP COLUMN IF EXISTS emojis,
      DROP COLUMN IF EXISTS author_followers;
    DROP FUNCTION IF EXISTS extract_hashtags(text), extract_emojis(text);
    """)
