"""An English text that only names Algeria is in zone foreign; foreign press about the brand
itself stays kept. Re-checks every brand.

Revision ID: 0044_relevance_foreign_press
Revises: 0043_relevance_places
Create Date: 2026-12-17
"""

from alembic import op

revision = "0044_relevance_foreign_press"
down_revision = "0043_relevance_places"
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
