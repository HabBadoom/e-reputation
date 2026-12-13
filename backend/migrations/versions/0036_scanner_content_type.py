"""Scanner deliveries get their content type (post, comment, reply) from raw.scanner.kind, so
comments are never counted as posts (press review, content filter).

Revision ID: 0036_scanner_content_type
Revises: 0035_relevance_recheck3
Create Date: 2026-12-13
"""

from alembic import op

revision = "0036_scanner_content_type"
down_revision = "0035_relevance_recheck3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    UPDATE mentions SET content_type = raw -> 'scanner' ->> 'kind'
     WHERE collection_method = 'scanner' AND content_type IS NULL
       AND raw -> 'scanner' ->> 'kind' IN ('post', 'comment', 'reply')
    """)


def downgrade() -> None:
    pass
