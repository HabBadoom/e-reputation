"""A tracked name used as a place ("Météo Ifri", "Tizi N'Berber") needs a context word; a
competitor's name on a web page needs a context word, a price or a quantity. Re-checks every
brand.

Revision ID: 0043_relevance_places
Revises: 0042_relevance_dialects
Create Date: 2026-12-17
"""

from alembic import op

revision = "0043_relevance_places"
down_revision = "0042_relevance_dialects"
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
