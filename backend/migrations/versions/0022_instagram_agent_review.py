"""Instagram through Apify; Facebook/Instagram candidates reviewed by platform agents.

Revision ID: 0022_instagram_agent_review
Revises: 0021_autonomous_monitoring
Create Date: 2026-12-03

Product-owner decisions (2026-12-03):
- The client chooses nothing: public Facebook groups found by discovery are followed
  automatically; Facebook Pages and Instagram accounts (whose addresses cannot be told apart
  from personal profiles') go to a review queue handled by the platform's agents in the
  administration console. `facebook_discovery` now defaults to `auto` and is set by the
  platform, not by the client.
- Instagram through Apify (logged-out actors): hashtags (automatic from the project's terms),
  public accounts and comments, with monthly caps (trial 2,000 posts, 5,000 comments).
"""

import os

from alembic import op

revision = "0022_instagram_agent_review"
down_revision = "0021_autonomous_monitoring"
branch_labels = None
depends_on = None

APP_ROLE = os.environ.get("REPINTEL_DB_APP_ROLE", "repintel_app")

OLD_KINDS = ("website", "rss")
SOCIAL_KINDS = ("facebook_page", "facebook_group", "tiktok_profile", "tiktok_hashtag",
                "tiktok_search", "linkedin_company", "reddit_community", "reddit_search",
                "youtube_channel", "youtube_search")
IG_KINDS = ("instagram_hashtag", "instagram_profile")
METRICS = ("mentions_collected", "search_queries", "ai_calls", "ai_tokens",
           "browser_missions", "reports_generated", "agent_tasks", "emails_sent",
           "facebook_posts", "facebook_comments", "tiktok_results", "reddit_results",
           "linkedin_results", "youtube_results", "youtube_units")
IG_METRICS = ("instagram_posts", "instagram_comments")
IG_ENTITLEMENTS = {"max_instagram_posts_per_month": 2000,
                   "max_instagram_comments_per_month": 5000}
SUGGESTION_KINDS = ("facebook_page", "facebook_group")

LEGAL_BASIS_OLD = (
    "Public content of public Facebook Pages and groups, TikTok, LinkedIn company pages and "
    "Reddit, collected by Apify actors run logged out (no account, no cookies). The platforms'' "
    "terms prohibit automated collection; includes names and profile links of authors and "
    "commenters (personal data under Law 18-07). Product-owner decision 2026-11-25; legal "
    "review required before production.")
LEGAL_BASIS_NEW = (
    "Public content of public Facebook Pages and groups, Instagram public accounts and "
    "hashtags, TikTok, LinkedIn company pages and Reddit, collected by Apify actors run logged "
    "out (no account, no cookies). The platforms'' terms prohibit automated collection; "
    "includes names and profile links of authors and commenters (personal data under Law "
    "18-07). Product-owner decisions 2026-11-25 and 2026-12-03 (Instagram); legal review "
    "required before production.")


def _in(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in values)


def _kinds(kinds: tuple[str, ...]) -> str:
    return f"""
    ALTER TABLE sources DROP CONSTRAINT sources_kind_check;
    ALTER TABLE sources ADD CONSTRAINT sources_kind_check
      CHECK (kind IN ({_in(OLD_KINDS + kinds)}));
    ALTER TABLE sources DROP CONSTRAINT sources_social_project;
    ALTER TABLE sources ADD CONSTRAINT sources_social_project CHECK (
      (kind IN ({_in(OLD_KINDS)}) AND project_id IS NULL)
      OR (kind IN ({_in(kinds)}) AND project_id IS NOT NULL));
    """


def upgrade() -> None:
    op.execute(_kinds(SOCIAL_KINDS + IG_KINDS) + f"""
    ALTER TABLE source_suggestions DROP CONSTRAINT source_suggestions_kind_check;
    ALTER TABLE source_suggestions ADD CONSTRAINT source_suggestions_kind_check
      CHECK (kind IN ({_in(SUGGESTION_KINDS + ("instagram_profile",))}));
    -- Review queue of the platform agents (admin console), every organisation: names only,
    -- empty for anyone who is not a platform administrator. Decisions are taken in the
    -- organisation's own context (RLS) and written to its audit log.
    CREATE FUNCTION admin_source_suggestions(p_status text, p_limit int)
      RETURNS TABLE (id uuid, tenant_id uuid, tenant_name text, project_id uuid,
                     project_name text, brand_name text, kind text, url text, title text,
                     snippet text, terms text[], hits int, status text,
                     first_seen_at timestamptz, last_seen_at timestamptz)
      LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
      SELECT s.id, s.tenant_id, t.name::text, s.project_id, p.name::text, b.name::text,
             s.kind::text, s.url::text, s.title, s.snippet, s.terms, s.hits, s.status::text,
             s.first_seen_at, s.last_seen_at
      FROM source_suggestions s
      JOIN tenants t ON t.id = s.tenant_id
      JOIN monitoring_projects p ON p.tenant_id = s.tenant_id AND p.id = s.project_id
      JOIN brands b ON b.tenant_id = p.tenant_id AND b.id = p.brand_id
      WHERE app_is_platform_admin() AND s.status = p_status
      ORDER BY s.hits DESC, s.first_seen_at
      LIMIT least(greatest(p_limit, 1), 500)
    $$;
    REVOKE ALL ON FUNCTION admin_source_suggestions(text, int) FROM PUBLIC;
    GRANT EXECUTE ON FUNCTION admin_source_suggestions(text, int) TO {APP_ROLE};

    ALTER TABLE monitoring_projects ALTER COLUMN facebook_discovery SET DEFAULT 'auto';
    UPDATE monitoring_projects SET facebook_discovery = 'auto'
      WHERE facebook_discovery = 'suggest';

    ALTER TABLE usage_events DROP CONSTRAINT usage_events_metric_check;
    ALTER TABLE usage_events ADD CONSTRAINT usage_events_metric_check
      CHECK (metric IN ({_in(METRICS + IG_METRICS)}));

    UPDATE connector_policies SET legal_basis = '{LEGAL_BASIS_NEW}'
      WHERE key = 'apify' AND legal_basis = '{LEGAL_BASIS_OLD}';
    """)
    for key, value in IG_ENTITLEMENTS.items():
        op.execute(f"""
        INSERT INTO plan_entitlements (plan_id, key, value)
        SELECT id, '{key}', CASE WHEN key = 'unlimited' THEN NULL ELSE {value}::int END
        FROM plans ON CONFLICT DO NOTHING;
        """)


def downgrade() -> None:
    op.execute(f"""
    DELETE FROM plan_entitlements WHERE key IN ({_in(tuple(IG_ENTITLEMENTS))});
    UPDATE connector_policies SET legal_basis = '{LEGAL_BASIS_OLD}'
      WHERE key = 'apify' AND legal_basis = '{LEGAL_BASIS_NEW}';
    DELETE FROM usage_events WHERE metric IN ({_in(IG_METRICS)});
    ALTER TABLE usage_events DROP CONSTRAINT usage_events_metric_check;
    ALTER TABLE usage_events ADD CONSTRAINT usage_events_metric_check
      CHECK (metric IN ({_in(METRICS)}));

    ALTER TABLE monitoring_projects ALTER COLUMN facebook_discovery SET DEFAULT 'suggest';

    DROP FUNCTION admin_source_suggestions(text, int);
    DELETE FROM source_suggestions WHERE kind = 'instagram_profile';
    ALTER TABLE source_suggestions DROP CONSTRAINT source_suggestions_kind_check;
    ALTER TABLE source_suggestions ADD CONSTRAINT source_suggestions_kind_check
      CHECK (kind IN ({_in(SUGGESTION_KINDS)}));
    DELETE FROM sources WHERE kind IN ({_in(IG_KINDS)});
    """ + _kinds(SOCIAL_KINDS))
