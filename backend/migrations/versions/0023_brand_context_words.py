"""Context words: keep a brand's mention only when it also names one of them.

Revision ID: 0023_brand_context_words
Revises: 0022_instagram_agent_review
Create Date: 2026-12-09

Product-owner decision (2026-12-09): a brand whose name is ambiguous or that writes its
monitoring as "brand AND (huile OR sucre …)" needs the "AND" part. `brand_keywords.kind`
gains `context`: when a brand has context words, a web or social item matched through the
brand's own name or spellings is kept only if it also contains at least one context word.
Products, competitors, the brand's own followed pages and Scanner captures are not filtered.
"""

from alembic import op

revision = "0023_brand_context_words"
down_revision = "0022_instagram_agent_review"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    ALTER TABLE brand_keywords DROP CONSTRAINT IF EXISTS brand_keywords_kind_check;
    ALTER TABLE brand_keywords ADD CONSTRAINT brand_keywords_kind_check
      CHECK (kind IN ('include','exclude','context'));
    """)


def downgrade() -> None:
    op.execute("""
    DELETE FROM brand_keywords WHERE kind = 'context';
    ALTER TABLE brand_keywords DROP CONSTRAINT IF EXISTS brand_keywords_kind_check;
    ALTER TABLE brand_keywords ADD CONSTRAINT brand_keywords_kind_check
      CHECK (kind IN ('include','exclude'));
    """)
