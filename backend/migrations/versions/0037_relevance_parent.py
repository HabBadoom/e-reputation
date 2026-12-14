"""Comments follow their post: a comment or reply whose post is set aside is set aside too
(relevance `parent`). Re-checks every brand.

Revision ID: 0037_relevance_parent
Revises: 0036_scanner_content_type
Create Date: 2026-12-14
"""

from alembic import op

revision = "0037_relevance_parent"
down_revision = "0036_scanner_content_type"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    ALTER TABLE mentions DROP CONSTRAINT mentions_relevance_ck;
    ALTER TABLE mentions ADD CONSTRAINT mentions_relevance_ck CHECK (relevance IN
      ('ok', 'excluded_word', 'term_not_found', 'no_context', 'foreign', 'parent'));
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
    op.execute("""
    UPDATE mentions SET relevance = 'ok' WHERE relevance = 'parent';
    ALTER TABLE mentions DROP CONSTRAINT mentions_relevance_ck;
    ALTER TABLE mentions ADD CONSTRAINT mentions_relevance_ck CHECK (relevance IN
      ('ok', 'excluded_word', 'term_not_found', 'no_context', 'foreign'));
    """)
