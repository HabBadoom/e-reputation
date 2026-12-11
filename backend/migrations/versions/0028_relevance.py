"""Relevance and country of each mention (app/collection/relevance.py).

Revision ID: 0028_relevance
Revises: 0027_wilayas_69
Create Date: 2026-12-10

- `mentions.geo`: dz | foreign | unknown.
- `mentions.relevance`: ok, or why the mention is set aside (excluded_word, term_not_found,
  no_context, foreign). Set aside mentions stay stored and can be restored by a human.
- `brands.country_only`: keep only mentions from the brand's country (default: yes).

Existing mentions are assessed by one `relevance.assess` job per brand, queued here.
"""

from alembic import op

revision = "0028_relevance"
down_revision = "0027_wilayas_69"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    ALTER TABLE brands ADD COLUMN country_only boolean NOT NULL DEFAULT true;
    ALTER TABLE mentions ADD COLUMN geo varchar(10) NOT NULL DEFAULT 'unknown',
      ADD COLUMN relevance varchar(20) NOT NULL DEFAULT 'ok',
      ADD COLUMN relevance_checked_at timestamptz;
    ALTER TABLE mentions ADD CONSTRAINT mentions_geo_ck
      CHECK (geo IN ('dz', 'foreign', 'unknown'));
    ALTER TABLE mentions ADD CONSTRAINT mentions_relevance_ck
      CHECK (relevance IN ('ok', 'excluded_word', 'term_not_found', 'no_context', 'foreign'));
    CREATE INDEX mentions_set_aside_idx ON mentions (brand_id, relevance) WHERE relevance <> 'ok';
    DO $$
    DECLARE r record;
    BEGIN
      -- enqueue_job only accepts the current tenant's work: set it for each brand.
      FOR r IN SELECT id, tenant_id FROM brands LOOP
        PERFORM set_config('app.tenant_id', r.tenant_id::text, true);
        PERFORM enqueue_job('relevance.assess', jsonb_build_object('brand_id', r.id::text),
                            r.tenant_id, NULL, 3, false);
      END LOOP;
      PERFORM set_config('app.tenant_id', '', true);
    END $$;
    """)


def downgrade() -> None:
    op.execute("""
    DELETE FROM jobs WHERE kind = 'relevance.assess';
    DROP INDEX IF EXISTS mentions_set_aside_idx;
    ALTER TABLE mentions DROP CONSTRAINT IF EXISTS mentions_relevance_ck,
      DROP CONSTRAINT IF EXISTS mentions_geo_ck,
      DROP COLUMN IF EXISTS relevance_checked_at, DROP COLUMN IF EXISTS relevance,
      DROP COLUMN IF EXISTS geo;
    ALTER TABLE brands DROP COLUMN IF EXISTS country_only;
    """)
