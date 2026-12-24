"""Application configuration. All values come from the environment; nothing secret is hardcoded."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="REPINTEL_", env_file=".env", extra="ignore")

    env: Literal["development", "test", "staging", "production"] = "development"
    app_name: str = "AynPulse"
    log_level: str = "INFO"

    # Runtime DB URL uses the restricted application role (NOBYPASSRLS).
    database_url: str = "postgresql+psycopg://repintel_app:repintel_app@localhost:5432/repintel"
    # Migration DB URL uses the owner role. Only Alembic uses it.
    migration_database_url: str = (
        "postgresql+psycopg://repintel_owner:repintel_owner@localhost:5432/repintel"
    )
    redis_url: str = "redis://localhost:6379/0"
    rabbitmq_url: str = "amqp://guest:guest@localhost:5672/"

    jwt_secret: SecretStr = Field(default=SecretStr(""))
    jwt_algorithm: str = "HS256"
    access_token_ttl_seconds: int = 900
    refresh_token_ttl_seconds: int = 60 * 60 * 24 * 14

    cookie_secure: bool = True
    cookie_domain: str | None = None
    cors_origins: list[str] = []

    login_rate_limit_per_minute: int = 10
    register_rate_limit_per_hour: int = 20
    email_rate_limit_per_hour: int = 5  # verification resends / reset requests per address

    # Fernet key(s) for encrypting secrets at rest (MFA seeds). Comma-separated: the first
    # encrypts, all decrypt, which allows rotation. Generate with
    # python -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())"
    encryption_keys: SecretStr = Field(default=SecretStr(""))

    # Public URL of the web app, used to build links in emails.
    app_base_url: str = "http://localhost:3000"

    # Email delivery: "brevo" in real environments, "console" logs in dev, "memory" for tests.
    email_provider: Literal["brevo", "console", "memory"] = "console"
    brevo_api_key: SecretStr = Field(default=SecretStr(""))
    brevo_api_url: str = "https://api.brevo.com/v3/smtp/email"
    email_from_address: str = "no-reply@example.com"
    email_from_name: str = "AynPulse"

    email_verify_ttl_seconds: int = 60 * 60 * 48
    password_reset_ttl_seconds: int = 60 * 60
    mfa_challenge_ttl_seconds: int = 5 * 60

    # Search provider (Serper.dev). Empty key = search connector disabled.
    serper_api_key: SecretStr = Field(default=SecretStr(""))
    serper_base_url: str = "https://google.serper.dev"
    search_country: str = "dz"               # Serper `gl`
    search_results_per_query: int = 20       # Serper `num`
    search_endpoints: list[Literal["search", "news"]] = ["news", "search"]
    max_search_queries_per_run: int = 30

    # Fetching third-party pages / feeds.
    crawler_user_agent: str = "AynPulseBot/0.1 (+https://example.com/bot)"
    crawler_robots_token: str = "AynPulseBot"  # noqa: S105 — robots.txt user-agent, not a secret
    fetch_timeout_seconds: float = 10.0
    fetch_max_bytes: int = 2 * 1024 * 1024
    verify_pages: bool = True                # check search hits against the real page
    max_page_fetches_per_run: int = 25
    max_feed_items_per_source: int = 200

    # Language analysis (OpenAI). Empty key or empty model list = AI analysis disabled
    # (the deterministic linguistic layer still runs). Model ids are never hardcoded.
    openai_api_key: SecretStr = Field(default=SecretStr(""))
    openai_base_url: str = "https://api.openai.com/v1"
    nlp_models: list[str] = []          # e.g. '["<model-a>","<model-b>"]': cycled over annotators
    nlp_arbiter_model: str = ""         # default: first of nlp_models
    nlp_annotators: int = Field(default=3, ge=2, le=5)
    nlp_batch_size: int = 25
    nlp_min_macro_f1: float = 0.70      # benchmark thresholds before a task is shown as validated
    nlp_min_coverage: float = 0.60
    nlp_min_gold_items: int = 100
    nlp_benchmark_max_items: int = 500

    # Reputation analytics. Days are counted in this timezone (Algeria: UTC+1, no DST).
    analytics_timezone: str = "Africa/Algiers"
    reputation_min_sample: int = 10
    alert_eval_every_minutes: int = 15
    trend_baseline_days: int = 28        # history used as the "usual" level
    crisis_quiet_hours: int = 48         # a crisis is resolved after this long undetected
    alerts_per_rule_per_run: int = 20    # flood guard
    report_render_timeout_seconds: int = 60
    # Analytics PDF reports: the worker's Chromium opens the web app's printable page.
    report_web_url: str = "http://aynpulse-web:3000"   # alias on edge
    report_analytics_timeout_seconds: int = 180
    # Browser fleet (Milestone 6)
    browser_enabled: bool = True            # render JavaScript pages when static HTML is empty
    browser_worker_max_contexts: int = 2    # isolated contexts per worker process
    browser_worker_name: str = ""           # defaults to the hostname
    browser_tenant_concurrency: int = 2     # missions running at once per organization
    browser_missions_per_run: int = 20      # render missions a monitoring run may create
    browser_heartbeat_seconds: int = 10
    browser_stale_seconds: int = 120        # silent worker/mission considered lost
    browser_poll_seconds: float = 2.0
    browser_min_free_memory_mb: int = 300   # below this, the worker takes no new mission
    browser_restart_after_missions: int = 100
    browser_restricted_after_challenges: int = 3
    browser_extra_args: list[str] = []      # extra Chromium flags (e.g. an egress proxy)
    # AI agents (Milestone 7)
    agent_model: str = ""                   # default: first of nlp_models
    insights_model: str = ""                # Analytics insights; default: agent_model
    agent_step_timeout_seconds: int = 60
    agent_task_timeout_seconds: int = 600
    agent_max_response_drafts: int = 3
    ai_approval_expiry_hours: int = 72
    # Commercialization (Milestone 8). Seller identity printed on invoices — set per deployment.
    billing_provider: str = "manual"        # manual invoicing; a payment provider can be added
    billing_invoice_prefix: str = "FAC"
    billing_payment_terms_days: int = 30
    billing_default_tax_rate: float = 19.0  # Algerian standard VAT rate; confirm with accountant
    billing_seller_name: str = ""
    billing_seller_address: str = ""
    billing_seller_rc: str = ""
    billing_seller_nif: str = ""
    billing_seller_nis: str = ""
    billing_seller_article_imposition: str = ""
    billing_seller_bank: str = ""           # RIB / IBAN shown on invoices
    billing_seller_email: str = ""
    billing_seller_phone: str = ""
    platform_notify_emails: list[str] = []  # receive plan-change requests
    retention_max_days: int = 730           # absolute ceiling whatever the plan says
    admin_require_mfa: bool = True          # platform admin console needs 2-step verification
    metrics_token: SecretStr = SecretStr("")  # bearer token for /metrics (disabled if empty)
    sentry_dsn: SecretStr = SecretStr("")
    report_max_bytes: int = 20_000_000

    # Plan given to new organizations; empty = the plan flagged is_default in the DB.
    default_plan: str = ""
    trial_days: int = 14

    # AynPulse Scanner (collection module, separate accounts). See docs/SCANNER.md.
    # Off by default: an existing production deployment does not open Scanner sign-up until
    # the Scanner web app is deployed with it (Phase 9).
    scanner_enabled: bool = False
    scanner_base_url: str = "http://localhost:3001"
    scanner_cookie_domain: str | None = None   # host-only cookies by default
    scanner_max_items_per_session: int = Field(default=500, ge=1, le=2000)
    # Screenshot uploads (phase 3). Images are validated, re-encoded without metadata and kept
    # in private object storage; they are never served publicly.
    scanner_upload_max_bytes: int = Field(default=10 * 1024 * 1024, ge=1024)
    scanner_upload_max_pixels: int = Field(default=40_000_000, ge=10_000)
    scanner_upload_max_side: int = Field(default=12_000, ge=100)
    scanner_upload_max_files_per_request: int = Field(default=20, ge=1, le=100)
    scanner_uploads_per_hour: int = Field(default=600, ge=1)
    scanner_max_open_collections: int = Field(default=5, ge=1, le=50)   # per agent (0.33.0)
    # Screen recordings (0.32.0): uploaded in parts, cut into still images by the worker, the
    # video deleted once cut. Decoding runs in a child process with CPU-time and memory limits.
    scanner_video_enabled: bool = True
    scanner_video_max_bytes: int = Field(default=300 * 1024 * 1024, ge=1024 * 1024)
    scanner_video_max_seconds: int = Field(default=300, ge=5, le=3600)
    scanner_video_max_frames: int = Field(default=80, ge=1, le=300)
    scanner_video_part_bytes: int = Field(default=8 * 1024 * 1024, ge=256 * 1024,
                                          le=64 * 1024 * 1024)
    scanner_video_sample_fps: float = Field(default=4.0, gt=0, le=15)
    scanner_video_decode_timeout_seconds: int = Field(default=600, ge=10)
    scanner_video_decode_memory_mb: int = Field(default=1536, ge=256)
    scanner_videos_per_hour: int = Field(default=30, ge=1)
    # Phase 4: text extraction from screenshots by a vision model (OpenAI key above). Empty model
    # = extraction off (screenshots stay "pending"). Model ids are never hardcoded.
    scanner_extraction_enabled: bool = True
    scanner_extraction_model: str = ""
    scanner_extraction_detail: Literal["high", "low", "auto"] = "high"
    scanner_extraction_max_output_tokens: int = Field(default=8000, ge=500, le=64000)
    scanner_extraction_min_confidence: float = Field(default=0.75, ge=0, le=1)
    scanner_extraction_timezone: str = "Africa/Algiers"   # local time of screenshot file names
    # Built-in browser (scanner-browser service): a real Chromium shown live in the Scanner app.
    scanner_browser_enabled: bool = False
    scanner_browser_public_url: str = ""          # ws(s)://… for clients; "" = same origin
    scanner_browser_allowed_origins: list[str] = []  # "" → the origin of scanner_base_url
    scanner_browser_max_sessions: int = Field(default=4, ge=1, le=64)
    scanner_browser_idle_seconds: int = Field(default=600, ge=60)
    scanner_browser_max_state_bytes: int = Field(default=2_000_000, ge=10_000)
    scanner_browser_allow_private_networks: bool = False   # tests only
    # Phase 7: routing sent screenshots to brands. Names/aliases/keywords first; then this
    # model (empty = no model: unmatched screenshots go to the administrators' review queue).
    scanner_attribution_model: str = ""

    # Social sources (0019). Apify runs actors logged out; YouTube uses the official API.
    # Actor ids are configuration (Apify user~actor); defaults are Apify-maintained actors
    # except LinkedIn (no Apify-maintained actor works without cookies).
    apify_token: SecretStr = Field(default=SecretStr(""))
    apify_base_url: str = "https://api.apify.com"
    apify_actors: dict[str, str] = Field(default_factory=lambda: {
        "facebook_page": "apify~facebook-posts-scraper",
        "facebook_group": "apify~facebook-groups-scraper",
        "facebook_comments": "apify~facebook-comments-scraper",
        "tiktok": "clockworks~tiktok-scraper",
        "reddit": "apify~reddit-scraper",
        "linkedin_company": "harvestapi~linkedin-company-posts",
        "instagram_hashtag": "apify~instagram-hashtag-scraper",
        "instagram": "apify~instagram-scraper",
        "instagram_comments": "apify~instagram-comment-scraper",
    })
    apify_items_per_run: int = 100          # newest items requested per source and sync
    apify_max_run_usd: float = 0.5          # hard cost cap passed to every Apify run
    # Apify monthly budget guard (app/social/sync.py::_apify_budget): 0 = the account's own
    # monthly limit. From `soft_pct` %, automatic searches and hashtags wait; at 100 %, nothing
    # is started until the next Apify cycle.
    apify_budget_usd: float = 0.0
    apify_budget_soft_pct: int = 80
    apify_budget_check_minutes: int = 10
    apify_run_timeout_seconds: int = 900
    apify_poll_seconds: int = 30
    apify_max_wait_minutes: int = 60
    apify_comments_per_post: int = 30
    apify_comment_posts_per_sync: int = 20  # posts whose comments are fetched, per sync
    youtube_api_key: SecretStr = Field(default=SecretStr(""))
    youtube_base_url: str = "https://www.googleapis.com/youtube/v3"
    youtube_daily_quota_units: int = 10000  # Google Cloud project quota (shared by tenants)
    youtube_region: str = "DZ"
    youtube_videos_per_sync: int = 25
    youtube_comments_per_video: int = 50
    social_default_frequency_minutes: int = 1440
    # Autonomous monitoring (0021)
    auto_social_brand_terms: int = 3        # brand name + first aliases → automatic searches
    auto_social_competitors: int = 3        # competitor names, when the project includes them
    facebook_discovery_days: int = 7        # Google discovery of Facebook / Instagram accounts
    facebook_discovery_queries: int = 20    # Serper queries per discovery
    facebook_discovery_auto_max: int = 3    # public groups followed automatically per discovery
    scanner_attribution_min_confidence: float = Field(default=0.7, ge=0, le=1)
    # Phase 6 retention (D9): images kept N days after sending; unsent collections deleted after
    # N days without activity, the agent warned from N days before.
    scanner_retention_sent_days: int = Field(default=30, ge=0, le=3650)
    scanner_retention_idle_days: int = Field(default=30, ge=1, le=3650)
    scanner_retention_warning_days: int = Field(default=7, ge=0, le=365)
    scanner_thread_max_captures: int = Field(default=120, ge=1, le=300)  # "Capturer tout le fil"
    scanner_thread_settle_ms: int = Field(default=1200, ge=100, le=10000)  # wait after a scroll

    # Object storage for Scanner files. "filesystem" is for development and tests only;
    # staging and production must use an S3-compatible service (Scaleway, OVH, RustFS…).
    storage_backend: Literal["filesystem", "s3"] = "filesystem"
    storage_filesystem_root: str = "/tmp/repintel-storage"   # noqa: S108 — dev/test only
    storage_endpoint_url: str = ""          # e.g. http://rustfs:9000; empty = AWS default
    storage_region: str = "us-east-1"
    storage_bucket: str = "repintel-scanner"
    storage_access_key: SecretStr = SecretStr("")
    storage_secret_key: SecretStr = SecretStr("")

    @field_validator("jwt_secret")
    @classmethod
    def _secret_strength(cls, v: SecretStr) -> SecretStr:
        if len(v.get_secret_value()) < 32:
            raise ValueError("REPINTEL_JWT_SECRET must be set and at least 32 characters")
        return v

    @field_validator("encryption_keys")
    @classmethod
    def _valid_fernet_keys(cls, v: SecretStr) -> SecretStr:
        from cryptography.fernet import Fernet

        keys = [k.strip() for k in v.get_secret_value().split(",") if k.strip()]
        if not keys:
            raise ValueError("REPINTEL_ENCRYPTION_KEYS must contain at least one Fernet key")
        for k in keys:
            try:
                Fernet(k.encode())
            except ValueError as e:
                raise ValueError("REPINTEL_ENCRYPTION_KEYS contains an invalid Fernet key") from e
        return v

    @model_validator(mode="after")
    def _email_config(self) -> "Settings":
        if self.email_provider == "brevo" and not self.brevo_api_key.get_secret_value():
            raise ValueError("REPINTEL_BREVO_API_KEY is required when EMAIL_PROVIDER=brevo")
        if self.env in ("staging", "production") and self.email_provider != "brevo":
            raise ValueError("A real email provider is required in staging/production")
        return self

    @model_validator(mode="after")
    def _scanner_storage(self) -> "Settings":
        if self.scanner_enabled and self.env in ("staging", "production") \
                and self.storage_backend != "s3":
            raise ValueError("REPINTEL_STORAGE_BACKEND must be 's3' when Scanner is enabled in "
                             "staging/production")
        return self

    @property
    def is_production(self) -> bool:
        return self.env == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
