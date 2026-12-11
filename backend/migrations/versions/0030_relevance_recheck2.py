"""Re-check every brand's mentions with the 0.21.3 rule: context words are only required
when the text shows no Algerian sign.

Revision ID: 0030_relevance_recheck2
Revises: 0029_relevance_recheck
Create Date: 2026-12-11
"""

from alembic import op

revision = "0030_relevance_recheck2"
down_revision = "0029_relevance_recheck"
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
