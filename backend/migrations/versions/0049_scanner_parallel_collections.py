"""Scanner: several open collections per agent (decision 2026-12-24).

An agent works on several posts in parallel, one collection per post, each in its own tab.
The partial unique index "one open collection per account" is replaced by a plain index;
the limit (`REPINTEL_SCANNER_MAX_OPEN_COLLECTIONS`, 5) is enforced by the API under an
advisory lock per account.

Revision ID: 0049_scanner_parallel_collections
Revises: 0048_scanner_videos
Create Date: 2026-12-24
"""

from alembic import op

revision = "0049_scanner_parallel_collections"
down_revision = "0048_scanner_videos"
branch_labels = None
depends_on = None

OPEN = "('draft','collecting','ready')"


def upgrade() -> None:
    op.execute(f"""
    DROP INDEX IF EXISTS scanner_sessions_one_open_uq;
    CREATE INDEX scanner_sessions_open_idx ON scanner_collection_sessions (account_id, updated_at)
      WHERE status IN {OPEN};
    """)


def downgrade() -> None:
    # Back to one open collection: keep the most recently changed one open per account and
    # cancel the others, so the unique index can be rebuilt.
    op.execute(f"""
    UPDATE scanner_collection_sessions s SET status = 'cancelled', updated_at = now()
      WHERE status IN {OPEN} AND EXISTS (
        SELECT 1 FROM scanner_collection_sessions o
        WHERE o.account_id = s.account_id AND o.status IN {OPEN}
          AND (o.updated_at, o.id) > (s.updated_at, s.id));
    DROP INDEX IF EXISTS scanner_sessions_open_idx;
    CREATE UNIQUE INDEX scanner_sessions_one_open_uq ON scanner_collection_sessions (account_id)
      WHERE status IN {OPEN};
    """)
