"""ORM models. The authoritative schema (incl. RLS policies and grants) is in migrations/."""

import uuid
from datetime import UTC, date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Computed,
    Date,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, INET, JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


def _pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def _user_fk() -> ForeignKey:
    return ForeignKey("users.id", ondelete="SET NULL")


def _created() -> Mapped[datetime]:
    # Python-side default too, so values are known after flush without a re-select.
    return mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), server_default=func.now(),
        nullable=False,
    )


class Tenant(Base):
    __tablename__ = "tenants"
    id: Mapped[uuid.UUID] = _pk()
    name: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    status: Mapped[str] = mapped_column(String(20), default="active")
    default_locale: Mapped[str] = mapped_column(String(5), default="fr")
    nlp_corpus_opt_in: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _created()


class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = _pk()
    email: Mapped[str] = mapped_column(String(320))
    password_hash: Mapped[str] = mapped_column(Text)
    full_name: Mapped[str] = mapped_column(String(200))
    locale: Mapped[str] = mapped_column(String(5), default="fr")
    status: Mapped[str] = mapped_column(String(20), default="active")
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_platform_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    # Internal role of an AynPulse team member (0050); NULL for clients.
    platform_role: Mapped[str | None] = mapped_column(String(30))
    created_at: Mapped[datetime] = _created()


class UserToken(Base):
    """Single-use tokens sent by email (verify, reset) or issued for the MFA login step."""

    __tablename__ = "user_tokens"
    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    purpose: Mapped[str] = mapped_column(String(30))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created()


class UserMfa(Base):
    __tablename__ = "user_mfa"
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    secret_enc: Mapped[str | None] = mapped_column(Text)
    pending_secret_enc: Mapped[str | None] = mapped_column(Text)
    last_step: Mapped[int] = mapped_column(BigInteger, default=0)
    enabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = _created()


class MfaRecoveryCode(Base):
    __tablename__ = "mfa_recovery_codes"
    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    code_hash: Mapped[str] = mapped_column(String(64))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created()


class Role(Base):
    __tablename__ = "roles"
    id: Mapped[uuid.UUID] = _pk()
    key: Mapped[str] = mapped_column(String(50), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text, default="")
    rank: Mapped[int] = mapped_column()
    is_system: Mapped[bool] = mapped_column(Boolean, default=True)


class Permission(Base):
    __tablename__ = "permissions"
    id: Mapped[uuid.UUID] = _pk()
    key: Mapped[str] = mapped_column(String(80), unique=True)
    description: Mapped[str] = mapped_column(Text, default="")


class RolePermission(Base):
    __tablename__ = "role_permissions"
    role_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("roles.id"), primary_key=True)
    permission_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("permissions.id"), primary_key=True)


class Membership(Base):
    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("tenant_id", "user_id"),)
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    role_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("roles.id"))
    status: Mapped[str] = mapped_column(String(20), default="active")
    created_at: Mapped[datetime] = _created()


class MembershipPermission(Base):
    """What an organization gives ("allow") or withdraws ("deny") for one member (0051)."""

    __tablename__ = "membership_permissions"
    membership_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    permission_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("permissions.id"),
                                                     primary_key=True)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    effect: Mapped[str] = mapped_column(String(10))
    granted_by: Mapped[uuid.UUID | None] = mapped_column(_user_fk())
    created_at: Mapped[datetime] = _created()


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    family_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    user_agent: Mapped[str | None] = mapped_column(String(400))
    ip: Mapped[str | None] = mapped_column(INET)
    created_at: Mapped[datetime] = _created()


class Invitation(Base):
    __tablename__ = "invitations"
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"))
    email: Mapped[str] = mapped_column(String(320))
    role_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("roles.id"))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    invited_by: Mapped[uuid.UUID | None] = mapped_column(_user_fk())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created()


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"))
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(_user_fk())
    action: Mapped[str] = mapped_column(String(80))
    target_type: Mapped[str | None] = mapped_column(String(50))
    target_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    meta: Mapped[dict] = mapped_column("metadata", JSONB, default=dict)
    ip: Mapped[str | None] = mapped_column(INET)
    request_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = _created()


class Brand(Base):
    __tablename__ = "brands"
    __table_args__ = (UniqueConstraint("tenant_id", "id"),)
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    website: Mapped[str | None] = mapped_column(String(500))
    country: Mapped[str] = mapped_column(String(2), default="DZ")
    # Keep only mentions from the brand's country (0028; Algeria only for now).
    country_only: Mapped[bool] = mapped_column(Boolean, default=True)
    primary_language: Mapped[str] = mapped_column(String(10), default="fr")
    status: Mapped[str] = mapped_column(String(20), default="active")
    response_tone: Mapped[str] = mapped_column(String(20), default="neutral")
    response_guidelines: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[uuid.UUID | None] = mapped_column(_user_fk())
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _created()


class BrandAlias(Base):
    __tablename__ = "brand_aliases"
    __table_args__ = (
        # Composite FK: an alias can only point at a brand in the same tenant.
        ForeignKeyConstraint(
            ["tenant_id", "brand_id"], ["brands.tenant_id", "brands.id"], ondelete="CASCADE"
        ),
    )
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    brand_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    alias: Mapped[str] = mapped_column(String(200))
    script: Mapped[str] = mapped_column(String(20))
    kind: Mapped[str] = mapped_column(String(20), default="alias")
    created_at: Mapped[datetime] = _created()


# ---------------------------------------------------------------- Milestone 2
class Plan(Base):
    __tablename__ = "plans"
    id: Mapped[uuid.UUID] = _pk()
    key: Mapped[str] = mapped_column(String(50), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    description: Mapped[str] = mapped_column(Text, default="")
    is_public: Mapped[bool] = mapped_column(Boolean, default=False)
    sort_order: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _created()


class PlanEntitlement(Base):
    __tablename__ = "plan_entitlements"
    plan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("plans.id"), primary_key=True)
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[int | None] = mapped_column()


class Subscription(Base):
    __tablename__ = "subscriptions"
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"))
    plan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("plans.id"))
    status: Mapped[str] = mapped_column(String(20), default="trialing")
    trial_ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    current_period_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    current_period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    billing_interval: Mapped[str | None] = mapped_column(String(10))
    currency: Mapped[str | None] = mapped_column(String(3))
    canceled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))   # planned stop
    notes: Mapped[str] = mapped_column(Text, default="")
    # 0052: agreed with this client, excluding tax, per billing period (NULL: the plan's price).
    contract_amount_minor: Mapped[int | None] = mapped_column(BigInteger)
    terms: Mapped[str] = mapped_column(Text, default="")      # shown to the client; notes is not
    # 0034: the operator's per-client limits ({key: n or None}); absent keys follow the plan.
    limit_overrides: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _created()


def _brand_fk() -> ForeignKeyConstraint:
    return ForeignKeyConstraint(["tenant_id", "brand_id"], ["brands.tenant_id", "brands.id"],
                                ondelete="CASCADE")


class SectorGroup(Base):
    """Platform reference list (0032): a family of sectors (FMCG — Alimentation, Santé…)."""
    __tablename__ = "sector_groups"
    id: Mapped[uuid.UUID] = _pk()
    key: Mapped[str] = mapped_column(String(60))
    name_fr: Mapped[str] = mapped_column(String(150))
    name_en: Mapped[str] = mapped_column(String(150), default="")
    name_ar: Mapped[str] = mapped_column(String(150), default="")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class SectorCatalog(Base):
    """Platform reference list (0032): one sector (Huiles alimentaires, Assurance dommages…),
    managed by the operator so every organization uses the same names."""
    __tablename__ = "sector_catalog"
    id: Mapped[uuid.UUID] = _pk()
    group_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    key: Mapped[str] = mapped_column(String(60))
    name_fr: Mapped[str] = mapped_column(String(150))
    name_en: Mapped[str] = mapped_column(String(150), default="")
    name_ar: Mapped[str] = mapped_column(String(150), default="")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Sector(Base):
    """A brand's line of business, picked from the reference list (`catalog_id`)."""
    __tablename__ = "sectors"
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    brand_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    name: Mapped[str] = mapped_column(String(100))      # French name, kept for older rows
    catalog_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = _created()


class CatalogDraft(Base):
    """Brand assistant (0033): a catalog prepared by the AI, reviewed by the client, approved by
    the organization's administrator. Nothing is monitored before approval."""
    __tablename__ = "catalog_drafts"
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    brand_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    name: Mapped[str] = mapped_column(String(200))
    own_brands: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    status: Mapped[str] = mapped_column(String(20), default="generating")
    proposal: Mapped[dict] = mapped_column(JSONB, default=dict)
    evidence: Mapped[list] = mapped_column(JSONB, default=list)
    error: Mapped[str | None] = mapped_column(String(200))
    review_note: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    submitted_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _created()


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (_brand_fk(),)
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    brand_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    name: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(100), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    aliases: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    sector_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))   # 0031
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _created()


class Competitor(Base):
    __tablename__ = "competitors"
    __table_args__ = (_brand_fk(),)
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    brand_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    name: Mapped[str] = mapped_column(String(200))
    website: Mapped[str | None] = mapped_column(String(500))
    aliases: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    notes: Mapped[str] = mapped_column(Text, default="")
    sector_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))   # 0031: NULL = all
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _created()


class BrandKeyword(Base):
    __tablename__ = "brand_keywords"
    __table_args__ = (_brand_fk(),)
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    brand_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    expression: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(10), default="include")
    language: Mapped[str | None] = mapped_column(String(10))
    created_at: Mapped[datetime] = _created()


class MonitoringProject(Base):
    __tablename__ = "monitoring_projects"
    __table_args__ = (_brand_fk(), UniqueConstraint("tenant_id", "id"))
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    brand_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    name: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), default="active")
    frequency_minutes: Mapped[int] = mapped_column()
    include_competitors: Mapped[bool] = mapped_column(Boolean, default=True)
    languages: Mapped[list[str]] = mapped_column(ARRAY(Text), default=lambda: ["fr", "ar"])
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID | None] = mapped_column(_user_fk())
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _created()
    # Autonomous monitoring (0021)
    auto_social: Mapped[bool] = mapped_column(default=True)
    facebook_discovery: Mapped[str] = mapped_column(String(10), default="auto")
    discovery_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    auto_excluded: Mapped[list] = mapped_column(JSONB, default=list)


class MonitoringRun(Base):
    __tablename__ = "monitoring_runs"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id", "project_id"],
                             ["monitoring_projects.tenant_id", "monitoring_projects.id"],
                             ondelete="CASCADE"),
    )
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    trigger: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="queued")
    queued_at: Mapped[datetime] = _created()
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    summary: Mapped[dict] = mapped_column(JSONB, default=dict)
    error: Mapped[str | None] = mapped_column(Text)


# ---------------------------------------------------------------- Milestone 3
class ConnectorPolicy(Base):
    __tablename__ = "connector_policies"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    access_method: Mapped[str] = mapped_column(String(40))
    legal_basis: Mapped[str] = mapped_column(Text)
    data_categories: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    restrictions: Mapped[str] = mapped_column(Text, default="")
    retention_days: Mapped[int] = mapped_column()
    review_status: Mapped[str] = mapped_column(String(30))
    reviewed_by: Mapped[str | None] = mapped_column(Text)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_notes: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = _created()


class Source(Base):
    __tablename__ = "sources"
    __table_args__ = (UniqueConstraint("tenant_id", "id"),)
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(20))
    url: Mapped[str] = mapped_column(String(1000))
    domain: Mapped[str] = mapped_column(String(255))
    name: Mapped[str] = mapped_column(String(200), default="")
    category: Mapped[str] = mapped_column(String(40), default="unknown")
    country: Mapped[str | None] = mapped_column(String(2))
    language: Mapped[str | None] = mapped_column(String(10))
    connector: Mapped[str] = mapped_column(ForeignKey("connector_policies.key"))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    discovered_via: Mapped[str] = mapped_column(String(20), default="manual")
    coverage_status: Mapped[str] = mapped_column(String(30), default="PARTIALLY_AVAILABLE")
    restrictions: Mapped[str] = mapped_column(Text, default="")
    mentions_count: Mapped[int] = mapped_column(default=0)
    last_collected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    render_mode: Mapped[str] = mapped_column(String(10), default="auto")
    challenge_count: Mapped[int] = mapped_column(default=0)
    last_challenge_kind: Mapped[str | None] = mapped_column(String(30))
    last_challenge_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    consecutive_errors: Mapped[int] = mapped_column(default=0)
    # Social sources (0019): attached to a monitoring project
    project_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    match_mode: Mapped[str] = mapped_column(String(10), default="terms")
    query: Mapped[str] = mapped_column(Text, default="")
    frequency_minutes: Mapped[int | None] = mapped_column()
    next_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sync_state: Mapped[dict] = mapped_column(JSONB, default=dict)
    auto_term: Mapped[str | None] = mapped_column(String(200))     # automatic search (0021)
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _created()


class SourceSuggestion(Base):
    """A public Facebook Page or group found through Google for a project (0021)."""
    __tablename__ = "source_suggestions"
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"))
    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    kind: Mapped[str] = mapped_column(String(20))
    url: Mapped[str] = mapped_column(String(1000))
    title: Mapped[str] = mapped_column(Text, default="")
    snippet: Mapped[str] = mapped_column(Text, default="")
    terms: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    hits: Mapped[int] = mapped_column(default=1)
    status: Mapped[str] = mapped_column(String(10), default="pending")
    source_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    decided_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    first_seen_at: Mapped[datetime] = _created()
    last_seen_at: Mapped[datetime] = _created()


class SourceSync(Base):
    """One provider run for a social source (Apify actor run or YouTube API pass)."""
    __tablename__ = "source_syncs"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id", "source_id"], ["sources.tenant_id", "sources.id"]),
    )
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"))
    source_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    parent_sync_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    provider: Mapped[str] = mapped_column(String(20))
    stage: Mapped[str] = mapped_column(String(10), default="items")
    trigger: Mapped[str] = mapped_column(String(10), default="schedule")
    status: Mapped[str] = mapped_column(String(12), default="queued")
    actor: Mapped[str | None] = mapped_column(String(120))
    external_run_id: Mapped[str | None] = mapped_column(String(100))
    dataset_id: Mapped[str | None] = mapped_column(String(100))
    max_items: Mapped[int | None] = mapped_column()
    items_fetched: Mapped[int] = mapped_column(default=0)
    items_unreadable: Mapped[int] = mapped_column(default=0)
    mentions_new: Mapped[int] = mapped_column(default=0)
    mentions_known: Mapped[int] = mapped_column(default=0)
    results_billed: Mapped[int] = mapped_column(default=0)
    api_units: Mapped[int] = mapped_column(default=0)
    provider_cost_usd: Mapped[float | None] = mapped_column(Numeric(10, 4, asdecimal=False))
    polls: Mapped[int] = mapped_column(default=0)
    error_category: Mapped[str | None] = mapped_column(String(20))
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Mention(Base):
    __tablename__ = "mentions"
    __table_args__ = (
        _brand_fk(),
        ForeignKeyConstraint(["tenant_id", "project_id"],
                             ["monitoring_projects.tenant_id", "monitoring_projects.id"]),
        ForeignKeyConstraint(["tenant_id", "source_id"], ["sources.tenant_id", "sources.id"]),
    )
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    brand_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    project_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    source_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    first_run_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    entity_type: Mapped[str] = mapped_column(String(20))
    entity_name: Mapped[str] = mapped_column(String(200))
    url: Mapped[str] = mapped_column(String(2000))
    canonical_url: Mapped[str] = mapped_column(String(2000))
    domain: Mapped[str] = mapped_column(String(255))
    title: Mapped[str] = mapped_column(Text, default="")
    snippet: Mapped[str] = mapped_column(Text, default="")
    original_text: Mapped[str] = mapped_column(Text, default="")
    normalized_text: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(String(10))
    matched_terms: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    publisher: Mapped[str | None] = mapped_column(String(200))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_at_source: Mapped[str | None] = mapped_column(String(30))
    collected_at: Mapped[datetime] = _created()
    last_seen_at: Mapped[datetime] = _created()
    seen_count: Mapped[int] = mapped_column(default=1)
    collection_method: Mapped[str] = mapped_column(String(30))
    connector: Mapped[str] = mapped_column(String(40))
    connector_version: Mapped[str] = mapped_column(String(20))
    verified_with: Mapped[str | None] = mapped_column(String(10))
    verification_status: Mapped[str] = mapped_column(String(30))
    content_hash: Mapped[str] = mapped_column(String(64))
    duplicate_of: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("mentions.id", ondelete="SET NULL"))
    raw: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = _created()
    # Social items (0019)
    platform: Mapped[str | None] = mapped_column(String(20))
    external_id: Mapped[str | None] = mapped_column(String(200))
    content_type: Mapped[str | None] = mapped_column(String(10))
    parent_mention_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    engagement: Mapped[dict | None] = mapped_column(JSONB)
    author_external_id: Mapped[str | None] = mapped_column(String(200))
    author_url: Mapped[str | None] = mapped_column(String(500))
    # 0024: followers when the collector reports them; hashtags and emojis computed by Postgres
    author_followers: Mapped[int | None] = mapped_column(BigInteger)
    # app/collection/relevance.py (0028): dz | foreign | unknown, and ok or why set aside.
    geo: Mapped[str] = mapped_column(String(10), default="unknown")
    relevance: Mapped[str] = mapped_column(String(20), default="ok")
    relevance_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    hashtags: Mapped[list[str]] = mapped_column(ARRAY(Text), Computed(
        "extract_hashtags(coalesce(title, '') || ' ' || coalesce(original_text, ''))"))
    emojis: Mapped[list[str]] = mapped_column(ARRAY(Text), Computed(
        "extract_emojis(coalesce(title, '') || ' ' || coalesce(original_text, ''))"))
    # 0026: wilayas named in the text (not the author's location)
    wilayas: Mapped[list[str]] = mapped_column(ARRAY(Text), Computed(
        "detect_wilayas(coalesce(title, '') || ' ' || coalesce(original_text, ''))"))


class MentionTag(Base):
    __tablename__ = "mention_tags"
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(40))
    color: Mapped[str] = mapped_column(String(16), default="slate")
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = _created()


class MentionTagLink(Base):
    __tablename__ = "mention_tag_links"
    mention_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    tag_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = _created()


class AnalyticsEvent(Base):
    __tablename__ = "analytics_events"
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    brand_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    label: Mapped[str] = mapped_column(String(120))
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = _created()


class AnalyticsView(Base):
    __tablename__ = "analytics_views"
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    name: Mapped[str] = mapped_column(String(80))
    query: Mapped[str] = mapped_column(String(2000), default="")
    schedule: Mapped[str] = mapped_column(String(10), default="none")
    recipients: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), default=list)
    last_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _created()


# ---------------------------------------------------------------- Milestone 4
class MentionAnalysis(Base):
    __tablename__ = "mention_analysis"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id", "mention_id"], ["mentions.tenant_id", "mentions.id"],
                             ondelete="CASCADE"),
    )
    mention_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    status: Mapped[str] = mapped_column(String(30), default="pending")
    script: Mapped[str | None] = mapped_column(String(20))
    heuristic_language: Mapped[str | None] = mapped_column(String(10))
    code_switching: Mapped[bool | None] = mapped_column(Boolean)
    normalized_text: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(String(10))
    dialect: Mapped[str | None] = mapped_column(String(30))
    sentiment: Mapped[str | None] = mapped_column(String(20))
    sarcasm: Mapped[str | None] = mapped_column(String(10))
    about_target: Mapped[str | None] = mapped_column(String(10))
    intents: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    emotions: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    topics: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    translation_fr: Mapped[str | None] = mapped_column(Text)
    agreement: Mapped[float | None] = mapped_column()
    arbitration_used: Mapped[bool] = mapped_column(Boolean, default=False)
    annotators: Mapped[list] = mapped_column(JSONB, default=list)
    models: Mapped[dict] = mapped_column(JSONB, default=dict)
    prompt_version: Mapped[str | None] = mapped_column(String(30))
    analysis_version: Mapped[str | None] = mapped_column(String(30))
    analysed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)
    corrected_sentiment: Mapped[str | None] = mapped_column(String(20))
    corrected_sarcasm: Mapped[str | None] = mapped_column(String(10))
    corrected_about_target: Mapped[str | None] = mapped_column(String(10))
    corrected_intents: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    corrected_by: Mapped[uuid.UUID | None] = mapped_column(_user_fk())
    corrected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LanguageAnnotation(Base):
    __tablename__ = "language_annotations"
    id: Mapped[uuid.UUID] = _pk()
    origin_tenant_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"))
    origin_mention_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    text: Mapped[str] = mapped_column(Text)
    normalized_text: Mapped[str | None] = mapped_column(Text)
    source_url: Mapped[str | None] = mapped_column(Text)
    script: Mapped[str | None] = mapped_column(String(20))
    auto_labels: Mapped[dict] = mapped_column(JSONB, default=dict)
    auto_status: Mapped[str] = mapped_column(String(20), default="manual")
    labels: Mapped[dict | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(20), default="auto")
    split: Mapped[str] = mapped_column(String(20), default="unassigned")
    verified_by: Mapped[uuid.UUID | None] = mapped_column(_user_fk())
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created()


class LanguageEvaluationRun(Base):
    __tablename__ = "language_evaluation_runs"
    id: Mapped[uuid.UUID] = _pk()
    status: Mapped[str] = mapped_column(String(20), default="queued")
    split: Mapped[str] = mapped_column(String(20), default="gold_test")
    n_items: Mapped[int] = mapped_column(default=0)
    prompt_version: Mapped[str | None] = mapped_column(String(30))
    analysis_version: Mapped[str | None] = mapped_column(String(30))
    models: Mapped[dict] = mapped_column(JSONB, default=dict)
    metrics: Mapped[dict] = mapped_column(JSONB, default=dict)
    error: Mapped[str | None] = mapped_column(Text)
    requested_by: Mapped[uuid.UUID | None] = mapped_column(_user_fk())
    created_at: Mapped[datetime] = _created()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DialectExpression(Base):
    __tablename__ = "dialect_expressions"
    id: Mapped[uuid.UUID] = _pk()
    canonical: Mapped[str] = mapped_column(String(100))
    arabic: Mapped[str | None] = mapped_column(String(100))
    variants: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    meaning_fr: Mapped[str] = mapped_column(Text, default="")
    polarity: Mapped[str] = mapped_column(String(10), default="none")
    status: Mapped[str] = mapped_column(String(20), default="seed_unvalidated")
    created_at: Mapped[datetime] = _created()


# ---------------------------------------------------------------- Milestone 5
def _tenant_fk(table: str, col: str, ondelete: str = "CASCADE") -> ForeignKeyConstraint:
    return ForeignKeyConstraint(["tenant_id", col], [f"{table}.tenant_id", f"{table}.id"],
                                ondelete=ondelete)


class Webhook(Base):
    __tablename__ = "webhooks"
    __table_args__ = (UniqueConstraint("tenant_id", "id"),)
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(100))
    url: Mapped[str] = mapped_column(String(1000))
    secret_enc: Mapped[str] = mapped_column(Text)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_status: Mapped[int | None] = mapped_column()
    last_error: Mapped[str | None] = mapped_column(Text)
    last_delivery_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created()


class AlertRule(Base):
    __tablename__ = "alert_rules"
    __table_args__ = (UniqueConstraint("tenant_id", "id"), _tenant_fk("brands", "brand_id"),
                      _tenant_fk("webhooks", "webhook_id", "SET NULL"))
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(30))
    brand_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    params: Mapped[dict] = mapped_column(JSONB, default=dict)
    min_severity: Mapped[str] = mapped_column(String(10), default="LOW")
    channels: Mapped[list[str]] = mapped_column(ARRAY(Text), default=lambda: ["in_app"])
    notify_roles: Mapped[list[str]] = mapped_column(ARRAY(Text),
                                                    default=lambda: ["owner", "admin"])
    webhook_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID | None] = mapped_column(_user_fk())
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _created()


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (_tenant_fk("alert_rules", "rule_id", "SET NULL"),
                      _tenant_fk("brands", "brand_id"))
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"))
    rule_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    kind: Mapped[str] = mapped_column(String(30))
    severity: Mapped[str] = mapped_column(String(10))
    title: Mapped[str] = mapped_column(String(300))
    body: Mapped[str] = mapped_column(Text, default="")
    brand_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    dedup_key: Mapped[str] = mapped_column(String(300))
    data: Mapped[dict] = mapped_column(JSONB, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="open")
    acknowledged_by: Mapped[uuid.UUID | None] = mapped_column(_user_fk())
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created()


class CrisisEvent(Base):
    __tablename__ = "crisis_events"
    __table_args__ = (UniqueConstraint("tenant_id", "id"), _tenant_fk("brands", "brand_id"))
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    brand_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    status: Mapped[str] = mapped_column(String(20), default="active")
    severity: Mapped[str] = mapped_column(String(10))
    started_at: Mapped[datetime] = _created()
    last_detected_at: Mapped[datetime] = _created()
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    peak_negative: Mapped[int] = mapped_column(default=0)
    metrics: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = _created()


class TrendEvent(Base):
    __tablename__ = "trend_events"
    __table_args__ = (_tenant_fk("brands", "brand_id"),)
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    brand_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    topic: Mapped[str] = mapped_column(String(120))
    day: Mapped[date] = mapped_column(Date)
    count: Mapped[int] = mapped_column()
    expected: Mapped[float] = mapped_column()
    z: Mapped[float] = mapped_column()
    created_at: Mapped[datetime] = _created()


class Report(Base):
    __tablename__ = "reports"
    __table_args__ = (_tenant_fk("brands", "brand_id"),)
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(20))
    brand_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    format: Mapped[str] = mapped_column(String(10))
    locale: Mapped[str] = mapped_column(String(5), default="fr")
    status: Mapped[str] = mapped_column(String(20), default="queued")
    content: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    content_type: Mapped[str | None] = mapped_column(String(100))
    filename: Mapped[str | None] = mapped_column(String(200))
    size_bytes: Mapped[int | None] = mapped_column()
    error: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(_user_fk())
    created_at: Mapped[datetime] = _created()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # kind "analytics": {"sections": [...tabs], "query": "<analytics page filters>"}
    options: Mapped[dict] = mapped_column(JSONB, default=dict)


# ---------------------------------------------------------------- Milestone 6
class BrowserMission(Base):
    __tablename__ = "browser_missions"
    __table_args__ = (UniqueConstraint("tenant_id", "id"),
                      _tenant_fk("mentions", "mention_id", "SET NULL"),
                      _tenant_fk("sources", "source_id"))
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(20))
    url: Mapped[str] = mapped_column(String(2000))
    domain: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(20), default="CREATED")
    priority: Mapped[int] = mapped_column(default=5)
    mention_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    source_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    worker_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    attempts: Mapped[int] = mapped_column(default=0)
    max_attempts: Mapped[int] = mapped_column(default=3)
    timeout_seconds: Mapped[int] = mapped_column(default=45)
    run_after: Mapped[datetime] = _created()
    deadline_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    params: Mapped[dict] = mapped_column(JSONB, default=dict)
    authorization_record: Mapped[dict] = mapped_column(JSONB, default=dict)
    result: Mapped[dict] = mapped_column(JSONB, default=dict)
    error: Mapped[str | None] = mapped_column(String(300))
    created_by: Mapped[uuid.UUID | None] = mapped_column(_user_fk())
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _created()


class BrowserSession(Base):
    __tablename__ = "browser_sessions"
    __table_args__ = (_tenant_fk("browser_missions", "mission_id"),)
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    mission_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    worker_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    isolation: Mapped[dict] = mapped_column(JSONB, default=dict)
    opened_at: Mapped[datetime] = _created()
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cleanup_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    requests_blocked: Mapped[int] = mapped_column(default=0)


class BrowserSessionEvent(Base):
    __tablename__ = "browser_session_events"
    __table_args__ = (_tenant_fk("browser_missions", "mission_id"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    mission_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    kind: Mapped[str] = mapped_column(String(20))
    from_status: Mapped[str | None] = mapped_column(String(20))
    to_status: Mapped[str | None] = mapped_column(String(20))
    detail: Mapped[dict] = mapped_column(JSONB, default=dict)
    worker_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = _created()


class CaptchaEvent(Base):
    __tablename__ = "captcha_events"
    __table_args__ = (_tenant_fk("browser_missions", "mission_id", "SET NULL"),
                      _tenant_fk("sources", "source_id", "SET NULL"),
                      _tenant_fk("mentions", "mention_id", "SET NULL"))
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"))
    mission_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    source_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    mention_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    domain: Mapped[str] = mapped_column(String(255))
    url: Mapped[str] = mapped_column(String(2000))
    via: Mapped[str] = mapped_column(String(10))
    kind: Mapped[str] = mapped_column(String(30))
    confidence: Mapped[float] = mapped_column()
    signals: Mapped[list] = mapped_column(JSONB, default=list)
    state: Mapped[str] = mapped_column(String(20), default="DETECTED")
    history: Mapped[list] = mapped_column(JSONB, default=list)
    response: Mapped[dict] = mapped_column(JSONB, default=dict)
    detected_at: Mapped[datetime] = _created()
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# ---------------------------------------------------------------- Milestone 7
class AiTask(Base):
    __tablename__ = "ai_tasks"
    __table_args__ = (UniqueConstraint("tenant_id", "id"), _tenant_fk("brands", "brand_id"))
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(30))
    resolved_kind: Mapped[str | None] = mapped_column(String(30))
    goal: Mapped[str] = mapped_column(Text, default="")
    brand_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    params: Mapped[dict] = mapped_column(JSONB, default=dict)
    locale: Mapped[str] = mapped_column(String(5), default="fr")
    status: Mapped[str] = mapped_column(String(20), default="queued")
    plan: Mapped[list] = mapped_column(JSONB, default=list)
    result: Mapped[dict] = mapped_column(JSONB, default=dict)
    error: Mapped[str | None] = mapped_column(String(300))
    orchestrator_version: Mapped[str] = mapped_column(String(20), default="")
    created_by: Mapped[uuid.UUID | None] = mapped_column(_user_fk())
    created_at: Mapped[datetime] = _created()
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AgentRun(Base):
    __tablename__ = "agent_runs"
    __table_args__ = (UniqueConstraint("tenant_id", "id"), _tenant_fk("ai_tasks", "task_id"))
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    task_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    position: Mapped[int] = mapped_column()
    agent: Mapped[str] = mapped_column(String(30))
    agent_version: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="running")
    input: Mapped[dict] = mapped_column(JSONB, default=dict)
    output: Mapped[dict] = mapped_column(JSONB, default=dict)
    tools_used: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    llm_calls: Mapped[int] = mapped_column(default=0)
    llm_model: Mapped[str | None] = mapped_column(String(100))
    prompt_version: Mapped[str | None] = mapped_column(String(20))
    error: Mapped[str | None] = mapped_column(String(300))
    started_at: Mapped[datetime] = _created()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_ms: Mapped[int | None] = mapped_column()


class AiAction(Base):
    __tablename__ = "ai_actions"
    __table_args__ = (UniqueConstraint("tenant_id", "id"), _tenant_fk("ai_tasks", "task_id"),
                      _tenant_fk("agent_runs", "agent_run_id", "SET NULL"))
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    task_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    agent_run_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    kind: Mapped[str] = mapped_column(String(40))
    params: Mapped[dict] = mapped_column(JSONB, default=dict)
    rationale: Mapped[dict] = mapped_column(JSONB, default=dict)
    risk: Mapped[str] = mapped_column(String(10))
    requires_approval: Mapped[bool] = mapped_column(Boolean)
    status: Mapped[str] = mapped_column(String(20))
    compliance: Mapped[dict] = mapped_column(JSONB, default=dict)
    result: Mapped[dict] = mapped_column(JSONB, default=dict)
    error: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = _created()
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"
    __table_args__ = (_tenant_fk("ai_actions", "action_id"),)
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    action_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    status: Mapped[str] = mapped_column(String(20), default="pending")
    requested_by: Mapped[uuid.UUID | None] = mapped_column(_user_fk())
    decided_by: Mapped[uuid.UUID | None] = mapped_column(_user_fk())
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    comment: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = _created()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


# ---------------------------------------------------------------- Milestone 8
class PlanPrice(Base):
    __tablename__ = "plan_prices"
    id: Mapped[uuid.UUID] = _pk()
    plan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("plans.id", ondelete="CASCADE"))
    currency: Mapped[str] = mapped_column(String(3))
    billing_interval: Mapped[str] = mapped_column(String(10))
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = _created()


class BillingAccount(Base):
    __tablename__ = "billing_accounts"
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"),
                                                 primary_key=True)
    legal_name: Mapped[str] = mapped_column(String(200), default="")
    address: Mapped[str] = mapped_column(Text, default="")
    city: Mapped[str] = mapped_column(String(100), default="")
    postal_code: Mapped[str] = mapped_column(String(20), default="")
    country: Mapped[str] = mapped_column(String(2), default="DZ")
    email: Mapped[str] = mapped_column(String(320), default="")
    phone: Mapped[str] = mapped_column(String(40), default="")
    rc: Mapped[str] = mapped_column(String(40), default="")
    nif: Mapped[str] = mapped_column(String(40), default="")
    nis: Mapped[str] = mapped_column(String(40), default="")
    article_imposition: Mapped[str] = mapped_column(String(40), default="")
    vat_number: Mapped[str] = mapped_column(String(40), default="")
    currency: Mapped[str] = mapped_column(String(3), default="DZD")
    updated_at: Mapped[datetime] = _created()


class Invoice(Base):
    __tablename__ = "invoices"
    __table_args__ = (UniqueConstraint("tenant_id", "id"),)
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="RESTRICT"))
    number: Mapped[str | None] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(10), default="draft")
    currency: Mapped[str] = mapped_column(String(3))
    locale: Mapped[str] = mapped_column(String(5), default="fr")
    period_start: Mapped[date | None] = mapped_column(Date)
    period_end: Mapped[date | None] = mapped_column(Date)
    issue_date: Mapped[date | None] = mapped_column(Date)
    due_date: Mapped[date | None] = mapped_column(Date)
    subtotal_minor: Mapped[int] = mapped_column(BigInteger, default=0)
    tax_rate: Mapped[float] = mapped_column(default=0)
    tax_minor: Mapped[int] = mapped_column(BigInteger, default=0)
    stamp_duty_minor: Mapped[int] = mapped_column(BigInteger, default=0)
    total_minor: Mapped[int] = mapped_column(BigInteger, default=0)
    amount_in_words: Mapped[str] = mapped_column(Text, default="")
    seller: Mapped[dict] = mapped_column(JSONB, default=dict)
    buyer: Mapped[dict] = mapped_column(JSONB, default=dict)
    notes: Mapped[str] = mapped_column(Text, default="")
    payment_method: Mapped[str | None] = mapped_column(String(30))
    payment_reference: Mapped[str] = mapped_column(String(200), default="")
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    void_reason: Mapped[str] = mapped_column(String(300), default="")
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID | None] = mapped_column(_user_fk())
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _created()


class InvoiceLine(Base):
    __tablename__ = "invoice_lines"
    __table_args__ = (_tenant_fk("invoices", "invoice_id"),)
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    invoice_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    position: Mapped[int] = mapped_column()
    description: Mapped[str] = mapped_column(String(500))
    quantity: Mapped[float] = mapped_column()
    unit_minor: Mapped[int] = mapped_column(BigInteger)
    amount_minor: Mapped[int] = mapped_column(BigInteger)


class UsageEvent(Base):
    __tablename__ = "usage_events"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"))
    metric: Mapped[str] = mapped_column(String(30))
    quantity: Mapped[int] = mapped_column(BigInteger)
    ref: Mapped[dict] = mapped_column(JSONB, default=dict)
    occurred_at: Mapped[datetime] = _created()


class PlanChangeRequest(Base):
    __tablename__ = "plan_change_requests"
    id: Mapped[uuid.UUID] = _pk()
    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"))
    plan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("plans.id"))
    billing_interval: Mapped[str] = mapped_column(String(10))
    message: Mapped[str] = mapped_column(String(1000), default="")
    kind: Mapped[str] = mapped_column(String(10), default="change")      # change | cancel
    reason: Mapped[str | None] = mapped_column(String(30))               # cancel only
    status: Mapped[str] = mapped_column(String(10), default="pending")
    requested_by: Mapped[uuid.UUID | None] = mapped_column(_user_fk())
    handled_by: Mapped[uuid.UUID | None] = mapped_column(_user_fk())
    handled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created()


# ---------------------------------------------------------------- AynPulse Scanner (0010)
# Scanner accounts are separate from AynPulse users. Every Scanner table is isolated by
# `app.scanner_account_id` (see migration 0010).
class ScannerAccount(Base):
    __tablename__ = "scanner_accounts"
    id: Mapped[uuid.UUID] = _pk()
    email: Mapped[str] = mapped_column(String(320))
    password_hash: Mapped[str] = mapped_column(Text)
    full_name: Mapped[str] = mapped_column(String(200))
    locale: Mapped[str] = mapped_column(String(5), default="fr")
    status: Mapped[str] = mapped_column(String(20), default="active")
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created()
    # AynPulse access (0011): granted at creation, changed only by platform administrators
    # (admin_scanner_set_access); the API role cannot UPDATE these columns.
    anypulse_access: Mapped[str] = mapped_column(String(10), default="active")
    access_revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    access_revoked_by: Mapped[uuid.UUID | None] = mapped_column(_user_fk())
    access_revoke_reason: Mapped[str] = mapped_column(String(500), default="")


class ScannerRefreshToken(Base):
    __tablename__ = "scanner_refresh_tokens"
    id: Mapped[uuid.UUID] = _pk()
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("scanner_accounts.id", ondelete="CASCADE"))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    family_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    user_agent: Mapped[str | None] = mapped_column(String(400))
    ip: Mapped[str | None] = mapped_column(INET)
    created_at: Mapped[datetime] = _created()


class ScannerCollectionSession(Base):
    __tablename__ = "scanner_collection_sessions"
    __table_args__ = (UniqueConstraint("account_id", "id"),)
    id: Mapped[uuid.UUID] = _pk()
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("scanner_accounts.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(20), default="draft")
    title: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _created()
    transmitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    anypulse_collection_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    brand_label: Mapped[str | None] = mapped_column(String(120))     # 0047: named by the agent


class ScannerBrandLabel(Base):
    """Brand names typed by Scanner agents, suggested to every agent (0047)."""
    __tablename__ = "scanner_brand_labels"
    key: Mapped[str] = mapped_column(String(120), primary_key=True)
    label: Mapped[str] = mapped_column(String(120))
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    uses: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[datetime] = _created()
    last_used_at: Mapped[datetime] = _created()


class ScannerCollectionItem(Base):
    __tablename__ = "scanner_collection_items"
    __table_args__ = (
        ForeignKeyConstraint(["account_id", "session_id"],
                             ["scanner_collection_sessions.account_id",
                              "scanner_collection_sessions.id"], ondelete="CASCADE"),
    )
    id: Mapped[uuid.UUID] = _pk()
    account_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    session_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    source_type: Mapped[str] = mapped_column(String(20))
    platform: Mapped[str | None] = mapped_column(String(20))
    content_type: Mapped[str | None] = mapped_column(String(30))
    position: Mapped[int] = mapped_column()
    status: Mapped[str] = mapped_column(String(20), default="pending")
    source_url: Mapped[str | None] = mapped_column(String(2000))
    error_code: Mapped[str | None] = mapped_column(String(50))
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _created()
    # 0012: a visually near-identical screenshot already in the collection (flag only).
    possible_duplicate_of: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    link_item_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))  # 0016
    url_key: Mapped[str | None] = mapped_column(String(64))


class ScannerUploadedFile(Base):
    """A sanitised screenshot (0012). Bytes are in private object storage at `storage_key`."""
    __tablename__ = "scanner_uploaded_files"
    id: Mapped[uuid.UUID] = _pk()
    account_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    session_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    storage_key: Mapped[str] = mapped_column(String(300), unique=True)
    original_filename: Mapped[str] = mapped_column(String(255), default="")
    mime_type: Mapped[str] = mapped_column(String(30))
    size_bytes: Mapped[int] = mapped_column()
    width: Mapped[int] = mapped_column()
    height: Mapped[int] = mapped_column()
    sha256: Mapped[str] = mapped_column(String(64))
    dhash: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = _created()
    retention_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ScannerVideoUpload(Base):
    """A screen recording uploaded in parts, then cut into screenshots (0048)."""
    __tablename__ = "scanner_video_uploads"
    id: Mapped[uuid.UUID] = _pk()
    account_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    session_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    filename: Mapped[str] = mapped_column(String(255), default="")
    mime_type: Mapped[str] = mapped_column(String(50))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    part_bytes: Mapped[int] = mapped_column()
    parts_total: Mapped[int] = mapped_column()
    parts_received: Mapped[list[int]] = mapped_column(ARRAY(Integer), default=list)
    status: Mapped[str] = mapped_column(String(20), default="uploading")
    error_code: Mapped[str | None] = mapped_column(String(50))
    duration_seconds: Mapped[float | None] = mapped_column(Float)
    frames_added: Mapped[int] = mapped_column(default=0)
    frames_truncated: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _created()


class ScannerExtraction(Base):
    """Latest extraction run of one screenshot item (0014)."""
    __tablename__ = "scanner_extractions"
    __table_args__ = (
        ForeignKeyConstraint(["account_id", "item_id"], ["scanner_collection_items.account_id",
                                                         "scanner_collection_items.id"],
                             ondelete="CASCADE"),
        ForeignKeyConstraint(["account_id", "session_id"],
                             ["scanner_collection_sessions.account_id",
                              "scanner_collection_sessions.id"], ondelete="CASCADE"),
    )
    item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    session_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    status: Mapped[str] = mapped_column(String(20), default="queued")
    model: Mapped[str | None] = mapped_column(String(100))
    attempts: Mapped[int] = mapped_column(default=0)
    input_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)
    captured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    context: Mapped[dict] = mapped_column(JSONB, default=dict)
    issues: Mapped[list] = mapped_column(JSONB, default=list)
    confidence: Mapped[float | None] = mapped_column(Numeric(3, 2, asdecimal=False))
    raw: Mapped[dict | None] = mapped_column(JSONB)
    error_code: Mapped[str | None] = mapped_column(String(50))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # 0015
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _created()


class ScannerExtractedEntry(Base):
    """A post, comment or reply read from a screenshot (0014). Collection data only."""
    __tablename__ = "scanner_extracted_entries"
    __table_args__ = (
        ForeignKeyConstraint(["account_id", "item_id"], ["scanner_collection_items.account_id",
                                                         "scanner_collection_items.id"],
                             ondelete="CASCADE"),
        ForeignKeyConstraint(["account_id", "session_id"],
                             ["scanner_collection_sessions.account_id",
                              "scanner_collection_sessions.id"], ondelete="CASCADE"),
    )
    id: Mapped[uuid.UUID] = _pk()
    account_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    session_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    position: Mapped[int] = mapped_column()
    kind: Mapped[str] = mapped_column(String(10))
    parent_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    author_name: Mapped[str] = mapped_column(String(200), default="")
    author_is_page: Mapped[bool] = mapped_column(Boolean, default=False)
    text: Mapped[str] = mapped_column(Text, default="")
    image_text: Mapped[str] = mapped_column(Text, default="")
    script: Mapped[str] = mapped_column(String(10), default="none")
    text_truncated: Mapped[bool] = mapped_column(Boolean, default=False)
    partially_visible: Mapped[bool] = mapped_column(Boolean, default=False)
    relative_time: Mapped[str] = mapped_column(String(60), default="")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_precision: Mapped[str | None] = mapped_column(String(10))
    reactions_count: Mapped[int | None] = mapped_column()
    comments_count: Mapped[int | None] = mapped_column()
    shares_count: Mapped[int | None] = mapped_column()
    dedup_key: Mapped[str] = mapped_column(String(64))
    duplicate_of: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    edited_by_agent: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _created()


class ScannerAttribution(Base):
    """Phase 7: to which brands a sent screenshot was delivered (0018). Agent + platform admins."""
    __tablename__ = "scanner_attributions"
    __table_args__ = (
        ForeignKeyConstraint(["account_id", "item_id"], ["scanner_collection_items.account_id",
                                                         "scanner_collection_items.id"],
                             ondelete="CASCADE"),
        ForeignKeyConstraint(["account_id", "session_id"],
                             ["scanner_collection_sessions.account_id",
                              "scanner_collection_sessions.id"], ondelete="CASCADE"),
    )
    item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    account_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    session_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    status: Mapped[str] = mapped_column(String(20), default="pending")
    method: Mapped[str | None] = mapped_column(String(20))
    brand_names: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    confidence: Mapped[float | None] = mapped_column(Numeric(3, 2, asdecimal=False))
    reason: Mapped[str] = mapped_column(Text, default="")
    mentions_created: Mapped[int] = mapped_column(default=0)
    organisations: Mapped[int] = mapped_column(default=0)
    decided_by: Mapped[uuid.UUID | None] = mapped_column(_user_fk())
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = _created()


class ScannerBrowserProfile(Base):
    """Encrypted cookies/local storage of the agent's built-in browser (0013). No passwords."""
    __tablename__ = "scanner_browser_profiles"
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("scanner_accounts.id", ondelete="CASCADE"), primary_key=True)
    state_encrypted: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = _created()


class ScannerAuditLog(Base):
    __tablename__ = "scanner_audit_logs"
    id: Mapped[uuid.UUID] = _pk()
    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("scanner_accounts.id", ondelete="CASCADE"))
    action: Mapped[str] = mapped_column(String(80))
    target_type: Mapped[str | None] = mapped_column(String(50))
    target_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    meta: Mapped[dict] = mapped_column("metadata", JSONB, default=dict)
    ip: Mapped[str | None] = mapped_column(INET)
    request_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = _created()
