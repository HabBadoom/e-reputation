"""Foreign comments and replies under a post that is not Algerian are set aside (`foreign`),
and replies follow their post through their comment. Re-checks every brand.

Revision ID: 0040_relevance_foreign_threads
Revises: 0039_discovery_tiktok_youtube
Create Date: 2026-12-15
"""

from alembic import op

revision = "0040_relevance_foreign_threads"
down_revision = "0039_discovery_tiktok_youtube"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    DO $$
    DECLARE r record;
    BEGIN
      FOR r IN SELECT id, tenant_id FROM brands LOOP
        PERFORM set_config('app.tenant_id', r.tenant_id::text, true);
        PERFORM enqueue_job('relevance.assess', jsonb_build_object('brand_id', r.id::text),
                            r.tenant_id, NULL, 3, false);
      END LOOP;
      PERFORM set_config('app.tenant_id', '', true);
    END $$;
    """)


def downgrade() -> None:
    pass
