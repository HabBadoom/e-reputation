"""Scanner: screen recordings (videos) imported by agents.

A video is uploaded in parts (resumable on a mobile network), then a worker job cuts it into
still images, each added to the collection as a screenshot. The video itself is deleted once
cut; only the images stay (30-day retention, as screenshots).

- `scanner_video_uploads`: one row per imported video (own agent only, RLS), with the parts
  received, the status of the cutting and what it produced.
- `scanner_stale_video_uploads(p_hours)`: uploads left unfinished or failed for more than
  p_hours (any agent), for the daily clean-up of their parts.

Revision ID: 0048_scanner_videos
Revises: 0047_scanner_brand_labels
Create Date: 2026-12-23
"""

import os

from alembic import op

revision = "0048_scanner_videos"
down_revision = "0047_scanner_brand_labels"
branch_labels = None
depends_on = None

APP_ROLE = os.environ.get("REPINTEL_DB_APP_ROLE", "repintel_app")


def upgrade() -> None:
    op.execute(f"""
    CREATE TABLE scanner_video_uploads (
      id uuid PRIMARY KEY,
      account_id uuid NOT NULL,
      session_id uuid NOT NULL,
      filename varchar(255) NOT NULL DEFAULT '',
      mime_type varchar(50) NOT NULL,
      size_bytes bigint NOT NULL CHECK (size_bytes > 0),
      part_bytes integer NOT NULL CHECK (part_bytes > 0),
      parts_total integer NOT NULL CHECK (parts_total > 0),
      parts_received integer[] NOT NULL DEFAULT '{{}}',
      status varchar(20) NOT NULL DEFAULT 'uploading'
        CHECK (status IN ('uploading','queued','processing','done','failed','expired')),
      error_code varchar(50),
      duration_seconds real,
      frames_added integer NOT NULL DEFAULT 0,
      frames_truncated boolean NOT NULL DEFAULT false,
      created_at timestamptz NOT NULL DEFAULT now(),
      updated_at timestamptz NOT NULL DEFAULT now(),
      FOREIGN KEY (account_id, session_id)
        REFERENCES scanner_collection_sessions (account_id, id) ON DELETE CASCADE
    );
    CREATE INDEX scanner_video_uploads_session_idx ON scanner_video_uploads (session_id);
    CREATE INDEX scanner_video_uploads_status_idx ON scanner_video_uploads (status, updated_at);

    ALTER TABLE scanner_video_uploads ENABLE ROW LEVEL SECURITY;
    ALTER TABLE scanner_video_uploads FORCE ROW LEVEL SECURITY;
    CREATE POLICY scanner_account_isolation ON scanner_video_uploads
      USING (account_id = app_current_scanner_account())
      WITH CHECK (account_id = app_current_scanner_account());
    GRANT SELECT, INSERT, DELETE ON scanner_video_uploads TO {APP_ROLE};
    GRANT UPDATE (parts_received, status, error_code, duration_seconds, frames_added,
                  frames_truncated, updated_at) ON scanner_video_uploads TO {APP_ROLE};

    CREATE FUNCTION scanner_stale_video_uploads(p_hours integer)
      RETURNS TABLE (id uuid, account_id uuid)
      LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
      SELECT id, account_id FROM scanner_video_uploads
        WHERE status IN ('uploading', 'queued', 'processing', 'failed')
          AND updated_at < now() - make_interval(hours => p_hours)
    $$;
    REVOKE ALL ON FUNCTION scanner_stale_video_uploads(integer) FROM PUBLIC;
    GRANT EXECUTE ON FUNCTION scanner_stale_video_uploads(integer) TO {APP_ROLE};
    """)


def downgrade() -> None:
    op.execute("""
    DROP FUNCTION IF EXISTS scanner_stale_video_uploads(integer);
    DROP TABLE IF EXISTS scanner_video_uploads;
    """)
