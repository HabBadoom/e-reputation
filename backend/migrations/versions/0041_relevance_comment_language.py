"""Comments in a language not used in Algeria (or stating another nationality) are set aside
even under an Algerian post; "Djazaïr" and the Algerian flag are Algerian signs. Re-checks
every brand.

Revision ID: 0041_relevance_comment_language
Revises: 0040_relevance_foreign_threads
Create Date: 2026-12-15
"""

from alembic import op

revision = "0041_relevance_comment_language"
down_revision = "0040_relevance_foreign_threads"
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
