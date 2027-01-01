"""Country editions of a site ("kw.opensooq.com") are foreign, and Jordan, Iraq, Bahrain… named
in a text count as a foreign sign. Re-checks every brand.

Revision ID: 0054_relevance_editions
Revises: 0053_cancel_requests
Create Date: 2027-01-01
"""

from alembic import op

revision = "0054_relevance_editions"
down_revision = "0053_cancel_requests"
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
