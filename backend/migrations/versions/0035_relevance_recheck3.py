"""Re-check every brand's mentions (0.26.2): "abroad" shown before "no context", and any
mention never checked (collected while the analysis queue lagged) gets checked.

Revision ID: 0035_relevance_recheck3
Revises: 0034_limit_overrides
Create Date: 2026-12-13
"""

from alembic import op

revision = "0035_relevance_recheck3"
down_revision = "0034_limit_overrides"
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
