"""Discovery also proposes TikTok accounts and YouTube channels (docs/SOCIAL_SOURCES.md).

Revision ID: 0039_discovery_tiktok_youtube
Revises: 0038_connector_health
Create Date: 2026-12-14
"""

from alembic import op

revision = "0039_discovery_tiktok_youtube"
down_revision = "0038_connector_health"
branch_labels = None
depends_on = None

KINDS = ("facebook_page", "facebook_group", "instagram_profile")


def _check(kinds: tuple[str, ...]) -> str:
    return f"""
    ALTER TABLE source_suggestions DROP CONSTRAINT source_suggestions_kind_check;
    ALTER TABLE source_suggestions ADD CONSTRAINT source_suggestions_kind_check
      CHECK (kind IN ({", ".join(f"'{k}'" for k in kinds)}));
    """


def upgrade() -> None:
    op.execute(_check(KINDS + ("tiktok_profile", "youtube_channel")))


def downgrade() -> None:
    op.execute("DELETE FROM source_suggestions WHERE kind IN ('tiktok_profile', "
               "'youtube_channel')")
    op.execute(_check(KINDS))
