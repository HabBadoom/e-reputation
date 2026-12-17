"""Analytics PDF reports: kind 'analytics' and its options (sections, page filters).

Revision ID: 0046_reports_analytics
Revises: 0045_analytics_insight_texts
Create Date: 2026-12-17
"""

from alembic import op

revision = "0046_reports_analytics"
down_revision = "0045_analytics_insight_texts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    ALTER TABLE reports DROP CONSTRAINT reports_kind_check;
    ALTER TABLE reports ADD CONSTRAINT reports_kind_check CHECK (kind IN
      ('daily','weekly','monthly','crisis','competitor','custom','analytics'));
    ALTER TABLE reports ADD COLUMN options jsonb NOT NULL DEFAULT '{}'::jsonb;
    """)


def downgrade() -> None:
    op.execute("""
    DELETE FROM reports WHERE kind = 'analytics';
    ALTER TABLE reports DROP COLUMN options;
    ALTER TABLE reports DROP CONSTRAINT reports_kind_check;
    ALTER TABLE reports ADD CONSTRAINT reports_kind_check CHECK (kind IN
      ('daily','weekly','monthly','crisis','competitor','custom'));
    """)
