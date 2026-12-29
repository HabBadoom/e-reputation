// Thin typed client over the backend. Auth is cookie-based (httpOnly), proxied same-origin
// through Next.js rewrites. Unsafe methods echo the CSRF cookie in X-CSRF-Token.

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public details?: unknown,
    public requestId?: string,
  ) {
    super(message);
  }
}

function readCookie(name: string): string | undefined {
  if (typeof document === "undefined") return undefined;
  return document.cookie
    .split("; ")
    .find((c) => c.startsWith(name + "="))
    ?.split("=")[1];
}

let refreshing: Promise<boolean> | null = null;

async function tryRefresh(): Promise<boolean> {
  // Collapse concurrent 401s into a single refresh call.
  refreshing ??= fetch("/api/v1/auth/refresh", { method: "POST", credentials: "same-origin" })
    .then((r) => r.ok)
    .catch(() => false)
    .finally(() => setTimeout(() => (refreshing = null), 0));
  return refreshing;
}

async function request<T>(method: string, path: string, body?: unknown, retry = true): Promise<T> {
  const headers: Record<string, string> = { accept: "application/json" };
  if (body !== undefined) headers["content-type"] = "application/json";
  if (method !== "GET") {
    const csrf = readCookie("ri_csrf");
    if (csrf) headers["x-csrf-token"] = decodeURIComponent(csrf);
  }
  const res = await fetch(`/api/v1${path}`, {
    method,
    headers,
    credentials: "same-origin",
    body: body === undefined ? undefined : JSON.stringify(body),
  });

  if (res.status === 401 && retry && !path.startsWith("/auth/")) {
    if (await tryRefresh()) return request<T>(method, path, body, false);
  }
  if (res.status === 204) return undefined as T;

  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const e = data?.error ?? {};
    throw new ApiError(res.status, e.code ?? "http_error", e.message ?? res.statusText, e.details, e.request_id);
  }
  return data as T;
}

export const api = {
  get: <T>(p: string) => request<T>("GET", p),
  post: <T>(p: string, b?: unknown) => request<T>("POST", p, b ?? {}),
  patch: <T>(p: string, b: unknown) => request<T>("PATCH", p, b),
  put: <T>(p: string, b: unknown) => request<T>("PUT", p, b),
  del: (p: string) => request<void>("DELETE", p),
};

// ---- types mirroring backend schemas --------------------------------------------------------
export type RoleKey = "owner" | "admin" | "analyst" | "viewer" | "billing";
export type PlatformRole = "super_admin" | "platform_manager" | "technical_admin" | "support";
export interface TenantSummary { id: string; name: string; slug: string; role: RoleKey }
export interface Me {
  user_id: string; email: string; full_name: string; locale: string;
  email_verified: boolean; mfa_enabled: boolean; is_platform_admin: boolean;
  platform_role: PlatformRole | null; platform_capabilities: string[];
  tenant: TenantSummary; permissions: string[]; tenants: TenantSummary[];
}
export interface Alias { id: string; alias: string; script: string; kind: string; created_at: string }
export type MentionGeo = "dz" | "foreign" | "unknown";
export type Relevance = "ok" | "excluded_word" | "term_not_found" | "no_context" | "foreign" | "parent";

export interface Brand {
  id: string; name: string; description: string; website: string | null; country: string;
  country_only: boolean; primary_language: string; status: "active" | "paused" | "archived";
  response_tone: "neutral" | "formal" | "friendly"; response_guidelines: string;
  created_at: string; updated_at: string; aliases: Alias[];
}
export interface Page<T> { items: T[]; total: number; limit: number; offset: number }
export interface Member {
  membership_id: string; user_id: string; email: string; full_name: string;
  role: RoleKey; status: string; joined_at: string;
}
export interface Invitation {
  id: string; email: string; role: RoleKey; expires_at: string; created_at: string; token?: string | null;
}
export interface Capability { available: boolean; reason: string | null }
export interface Dashboard {
  brands_total: number; brands_active: number; aliases_total: number; members_total: number;
  products_total: number; competitors_total: number; projects_total: number; projects_active: number;
  last_run: { project_name: string; status: RunStatus; finished_at: string | null; reason: string | null } | null;
  mention_stats: { total: number; last_7_days: number; verified_on_page: number; reposts: number;
    top_domains: CountItem[]; by_entity: CountItem[]; by_method: CountItem[] };
  source_stats: { registered: number; monitored: number; by_coverage: CountItem[] };
  sentiment_stats: { analysed: number; about_brand: number; distribution: CountItem[]; validated: boolean; macro_f1: number | null };
  mentions: Capability; sentiment: Capability; sources: Capability;
}
export interface Organization { id: string; name: string; slug: string; status: string; default_locale: string; nlp_corpus_opt_in: boolean; created_at: string }
export interface AuditEntry {
  id: string; action: string; actor_email: string | null; target_type: string | null;
  target_id: string | null; metadata: Record<string, unknown>; ip: string | null; created_at: string;
  tenant_id: string; tenant_name: string;
}
export interface MemberPermissions {
  role: RoleKey; items: { key: string; from_role: boolean; granted: boolean; editable: boolean }[];
}
export interface StaffList {
  items: { user_id: string; email: string; full_name: string; platform_role: PlatformRole; mfa_enabled: boolean; last_login_at: string | null }[];
  roles: Record<PlatformRole, string[]>; assignable: PlatformRole[];
}
export interface JobQueues {
  due: number; oldest_due_seconds: number;
  kinds: { kind: string; pending: number; running: number; succeeded_24h: number; dead_7d: number; last_success_at: string | null }[];
  failures: { id: string; kind: string; tenant_name: string | null; attempts: number; error: string | null; finished_at: string }[];
}
export interface MfaChallenge { mfa_required: true; mfa_token: string; expires_in: number }
export interface SessionTokens { mfa_required?: undefined; expires_in: number; tenant_id: string }
export type LoginResult = MfaChallenge | SessionTokens;
export interface MfaStatus { enabled: boolean; recovery_codes_remaining: number }
export interface MfaSetup { secret: string; otpauth_uri: string }
export interface RecoveryCodes { recovery_codes: string[] }
export interface Sector {
  id: string; catalog_id: string | null; name: string; name_en: string; name_ar: string;
  products: number; competitors: number;
}
/** Operator's reference list of sectors (same names for every organization). */
export interface CatalogSector { id: string; key: string; name: string; name_en: string; name_ar: string; active: boolean }
export interface CatalogGroup extends CatalogSector { sectors: CatalogSector[] }
/** Name of a sector or group in the reader's language (French is always set). */
export function sectorLabel(s: { name: string; name_en: string; name_ar: string }, locale: string): string {
  return (locale === "ar" ? s.name_ar : locale === "en" ? s.name_en : "") || s.name;
}
export interface Product { id: string; name: string; category: string; description: string; aliases: string[]; sector_id: string | null; created_at: string }
export interface Competitor { id: string; name: string; website: string | null; aliases: string[]; notes: string; sector_id: string | null; created_at: string }
export interface Keyword { id: string; expression: string; kind: "include" | "exclude" | "context"; language: string | null; created_at: string }
export type RunStatus = "queued" | "running" | "completed" | "skipped" | "failed";
export interface MonitoringRun {
  id: string; trigger: "schedule" | "manual"; status: RunStatus; queued_at: string;
  started_at: string | null; finished_at: string | null; summary: Record<string, unknown>; error: string | null;
}
export interface MonitoringProject {
  id: string; name: string; brand_id: string; brand_name: string; status: "active" | "paused";
  frequency_minutes: number; include_competitors: boolean; languages: string[];
  next_run_at: string | null; last_run_at: string | null; last_run: MonitoringRun | null; created_at: string;
}
export type FacebookDiscovery = "off" | "suggest" | "auto";
export interface AdminProject {
  id: string; name: string; brand_id: string; status: "active" | "paused"; languages: string[];
  auto_social: boolean; facebook_discovery: FacebookDiscovery; discovery_at: string | null;
}
export interface QueryGroup { entity_type: "brand" | "product" | "competitor"; entity_name: string; terms: string[]; exclude: string[]; search_string: string }
export interface UserSession { id: string; current: boolean; tenant_id: string; user_agent: string | null; ip: string | null; started_at: string; last_active_at: string }
export interface PlanUsage {
  plan_key: string; plan_name: string; status: string; trial_ends_at: string | null;
  limits: Record<string, number | null>; usage: Record<string, number>;
}
export type Verification = "verified_on_page" | "snippet_only" | "not_found_on_page" | "page_unavailable" | "blocked_by_robots" | "feed_item" | "pending_render" | "blocked_by_challenge" | "scanner_validated" | "scanner_unvalidated" | "platform_api_record" | "provider_record" | "social_record";
export type Coverage = "AVAILABLE" | "PARTIALLY_AVAILABLE" | "PENDING_AUTHORIZATION" | "RESTRICTED" | "UNAVAILABLE" | "CONNECTOR_ERROR";
export interface Mention {
  id: string; brand_id: string; brand_name: string; project_id: string | null;
  entity_type: "brand" | "product" | "competitor"; entity_name: string; url: string; domain: string;
  title: string; original_text: string; matched_terms: string[]; publisher: string | null;
  published_at: string | null; published_at_source: string | null; collected_at: string; last_seen_at: string;
  seen_count: number; collection_method: CollectionMethod;
  verification_status: Verification; is_repost: boolean; language: string | null; analysed: boolean;
  analysis: Analysis; connector: string; platform: SocialPlatform | null;
  content_type: "post" | "video" | "comment" | "reply" | null; parent_mention_id: string | null;
  engagement: Record<string, number> | null; author_url: string | null;
  geo: MentionGeo; relevance: Relevance; set_aside: boolean;
  tags?: { id: string; name: string; color: string }[];
}
export type CollectionMethod = "search_api" | "news_api" | "rss" | "page_fetch" | "scanner" | "platform_api" | "third_party_provider" | "social";
export type SocialPlatform = "facebook" | "instagram" | "tiktok" | "linkedin" | "reddit" | "youtube" | "x";
export interface MentionDetail extends Mention {
  snippet: string; canonical_url: string; connector_version: string; content_hash: string;
  duplicate_of: string | null; project_name: string | null; provider_fields: Record<string, unknown>;
  annotators: Record<string, unknown>[]; models: Record<string, unknown>;
  source: { id: string; kind: string; domain: string; name: string; coverage_status: Coverage } | null;
}
export interface Source {
  id: string; kind: "rss" | "website"; url: string; domain: string; name: string; category: string;
  language: string | null; connector: string; enabled: boolean; monitored: boolean;
  discovered_via: "manual" | "search" | "feed_discovery"; coverage_status: Coverage; restrictions: string;
  mentions_count: number; last_collected_at: string | null; last_checked_at: string | null;
  last_error: string | null; created_at: string;
  render_mode: "auto" | "static" | "browser"; challenge_count: number;
  last_challenge_kind: string | null; last_challenge_at: string | null;
}
export interface SourceCheck { ok: boolean; detail: string; source: Source; discovered_feeds: Source[] }
export interface ConnectorInfo {
  key: string; name: string; version: string; category: string; access_method: string; capabilities: string[];
  limitations: string[]; configured: boolean; review_status: string; allowed: boolean; note: string;
  legal_basis: string; data_categories: string[]; retention_days: number;
}
export interface CountItem { key: string; count: number }
export type Sentiment = "positive" | "negative" | "neutral" | "mixed" | "UNCERTAIN";
export interface Analysis {
  status: "pending" | "done" | "failed" | "not_configured" | "blocked_by_policy";
  script?: string | null; heuristic_language?: string | null; code_switching?: boolean | null;
  normalized_text?: string | null; language?: string | null; dialect?: string | null;
  sentiment?: Sentiment | null; sarcasm?: "yes" | "no" | "UNCERTAIN" | null;
  about_target?: "yes" | "no" | "UNCERTAIN" | null; intents?: string[]; emotions?: string[];
  topics?: string[]; translation_fr?: string | null; agreement?: number | null;
  arbitration_used?: boolean; corrected?: boolean; error?: string | null;
}
export interface TaskStatus { validated: boolean; macro_f1: number | null; coverage: number | null; n: number }
/** What everyone may know: which labels are validated. */
export interface NlpLabels { tasks: Record<"sentiment" | "sarcasm" | "about_target" | "language" | "intents", { validated: boolean }> }
export interface NlpStatus {
  run_id: string | null; finished_at: string | null; ai_configured: boolean;
  tasks: Record<"sentiment" | "sarcasm" | "about_target" | "language" | "intents", TaskStatus>;
  thresholds: { macro_f1: number; coverage: number; gold_items: number };
}
export interface CorpusItem {
  id: string; text: string; normalized_text: string | null; source_url: string | null; script: string | null;
  auto_labels: Record<string, unknown>; auto_status: string; labels: Record<string, unknown> | null;
  status: string; split: string; verified_at: string | null;
}
export interface EvalRun {
  id: string; status: string; split: string; n_items: number; prompt_version: string | null;
  analysis_version: string | null; models: Record<string, unknown>; metrics: Record<string, unknown>;
  error: string | null; created_at: string; finished_at: string | null;
}
export interface Expression { canonical: string; arabic: string | null; variants: string[]; meaning_fr: string; polarity: string; status: string }
export interface MetricBlock {
  n: number; macro_f1: number; coverage?: number; accuracy?: number;
  confusion?: Record<string, Record<string, number>>;
}
// ---- Milestone 5: reputation intelligence -----------------------------------------------------
export type Severity = "INFO" | "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
export interface DayPoint {
  day: string; total: number; positive: number; negative: number; neutral: number; mixed: number;
  uncertain: number; unanalysed: number;
}
export interface Totals {
  total: number; positive: number; negative: number; neutral: number; mixed: number; uncertain: number;
  unanalysed: number; domains: number; undated: number;
}
export interface Reputation { value: number | null; net_sentiment: number | null; sample: number; min_sample: number }
export interface EntityStat {
  entity_type: "brand" | "product" | "competitor"; entity_name: string; total: number; positive: number;
  negative: number; neutral: number; mixed: number; uncertain: number; unanalysed: number;
  share_of_voice: number | null; reputation: Reputation;
}
export interface TrendTopic { brand_id: string; brand: string; topic: string; day: string; count: number; expected: number; z: number }
export interface Crisis {
  id: string; brand_id: string; brand: string; status: "active" | "resolved"; severity: Severity;
  started_at: string; last_detected_at: string; resolved_at: string | null; peak_negative: number;
  metrics: Record<string, number | string>;
}
export interface Overview {
  brand_id: string | null; days: number; timezone: string; period_start: string; period_end: string;
  series: DayPoint[]; totals: Totals; previous_totals: Totals; reputation: Reputation;
  previous_reputation: Reputation; entities: EntityStat[]; topics: TrendTopic[]; active_crises: Crisis[];
}
export interface Alert {
  id: string; rule_id: string | null; kind: string; severity: Severity; title: string; body: string;
  brand_id: string | null; data: Record<string, unknown>; status: "open" | "acknowledged" | "resolved";
  acknowledged_at: string | null; resolved_at: string | null; created_at: string;
}
export interface AlertSummary { open: number; by_severity: Partial<Record<Severity, number>> }
export type RuleKind = "negative_mention" | "negative_spike" | "crisis" | "emerging_topic" | "competitor_spike" | "connector_failure";
export type Channel = "in_app" | "email" | "webhook";
export interface AlertRule {
  id: string; name: string; kind: RuleKind; brand_id: string | null; params: Record<string, number | boolean>;
  min_severity: Severity; channels: Channel[]; notify_roles: RoleKey[]; webhook_id: string | null;
  enabled: boolean; last_evaluated_at: string | null; created_at: string;
}
export interface Webhook {
  id: string; name: string; url: string; enabled: boolean; last_status: number | null;
  last_error: string | null; last_delivery_at: string | null; created_at: string; secret?: string;
}
export type ReportKind = "daily" | "weekly" | "monthly" | "crisis" | "competitor" | "custom" | "analytics";
export type ReportFormat = "pdf" | "xlsx" | "csv" | "html";
export interface Report {
  id: string; kind: ReportKind; format: ReportFormat; locale: "fr" | "ar" | "en"; brand_id: string | null;
  period_start: string; period_end: string; status: "queued" | "running" | "ready" | "failed";
  filename: string | null; size_bytes: number | null; error: string | null; created_at: string; finished_at: string | null;
  sections?: string[] | null;     // kind "analytics": the Analytics tabs included
  template?: "marketing" | "sales" | null;   // one-page insight report
}
// ---- Milestone 6: browser fleet ---------------------------------------------------------------
export type MissionStatus = "CREATED" | "VALIDATING" | "QUEUED" | "ASSIGNED" | "RUNNING" | "PAUSED"
  | "WAITING_FOR_HUMAN" | "COMPLETED" | "FAILED" | "CANCELLED" | "EXPIRED";
export interface BrowserMission {
  id: string; kind: "render_page" | "check_source"; url: string; domain: string; status: MissionStatus;
  priority: number; mention_id: string | null; source_id: string | null; attempts: number; max_attempts: number;
  error: string | null; result: Record<string, unknown>; created_at: string; started_at: string | null;
  finished_at: string | null; deadline_at: string;
}
export interface MissionEvent { kind: string; from_status: string | null; to_status: string | null; detail: Record<string, unknown>; created_at: string }
export interface BrowserSession { id: string; isolation: Record<string, unknown>; opened_at: string; closed_at: string | null; cleanup_verified: boolean; requests_blocked: number }
export interface Challenge {
  id: string; mission_id: string | null; source_id: string | null; mention_id: string | null; domain: string;
  url: string; via: "http" | "browser"; kind: string; confidence: number; signals: string[];
  state: "DETECTED" | "PAUSED" | "FALLBACK" | "SOURCE_RESTRICTED" | "CANCELLED" | "EXPIRED";
  history: { state: string; at: string }[]; response: { cooldown_until?: string; fallback?: string }; detected_at: string;
}
export interface MissionDetail extends BrowserMission {
  authorization_record: Record<string, unknown>; events: MissionEvent[]; sessions: BrowserSession[]; challenges: Challenge[];
}
export interface MissionPage extends Page<BrowserMission> { by_status: Partial<Record<MissionStatus, number>> }
export interface ChallengePage extends Page<Challenge> { by_kind: Record<string, number> }
export interface Fleet {
  workers: { id: string; name: string; hostname: string; version: string; status: string; max_contexts: number;
    active_contexts: number; metrics: Record<string, number | null>; started_at: string; last_heartbeat_at: string }[];
  cooling_domains: { domain: string; cooldown_until: string; consecutive_challenges: number; last_challenge_kind: string }[];
  capacity: number; busy: number;
}
// ---- Milestone 7: AI agents ------------------------------------------------------------------
export type TaskKind = "brand_health" | "crisis_response" | "competitor_review" | "source_discovery"
  | "respond_to_mention" | "report" | "ask";
export type AiTaskStatus = "queued" | "running" | "waiting_approval" | "completed" | "failed" | "cancelled";
export type ActionStatus = "proposed" | "rejected_by_policy" | "pending_approval" | "approved" | "rejected"
  | "executed" | "failed" | "expired";
export interface AgentFinding {
  agent: string; code: string; kind: "fact" | "inference" | "limitation"; level: "info" | "warning" | "critical";
  values: Record<string, unknown>;
}
export interface AiTask {
  id: string; kind: TaskKind; resolved_kind: TaskKind | null; goal: string; brand_id: string | null;
  status: AiTaskStatus; error: string | null; plan: { agent: string; version: string }[];
  result: { findings?: AgentFinding[]; steps?: Record<string, string>; actions?: Partial<Record<ActionStatus, number>> };
  locale: string; created_at: string; finished_at: string | null;
}
export interface AgentRunOut {
  id: string; position: number; agent: string; agent_version: string;
  status: "running" | "completed" | "failed" | "timeout" | "skipped"; output: Record<string, unknown>;
  tools_used: string[]; llm_calls: number; llm_model: string | null; prompt_version: string | null;
  error: string | null; duration_ms: number | null;
}
export interface AiActionOut {
  id: string; task_id: string; kind: string; params: Record<string, unknown>; rationale: Record<string, unknown>;
  risk: "low" | "medium" | "high"; requires_approval: boolean; status: ActionStatus;
  compliance: Record<string, unknown>; result: Record<string, unknown>; error: string | null;
  created_at: string; executed_at: string | null;
  approval: { id: string; status: string; expires_at: string; decided_at: string | null; comment: string } | null;
}
export interface AiTaskDetail extends AiTask { runs: AgentRunOut[]; actions: AiActionOut[] }
export interface AgentCatalog {
  agents: { name: string; version: string; responsibility: string; tools: string[]; timeout_seconds: number }[];
  playbooks: Record<string, string[]>;
  actions: { kind: string; permission: string; risk: string; requires_approval: boolean }[];
  permission_ceiling: string[];
}

// ---- Milestone 8: billing and platform administration -----------------------------------------
export type Limits = Record<string, number | null>;
export type SubscriptionStatus = "trialing" | "active" | "past_due" | "canceled" | "expired";
export interface BillingAccount {
  legal_name: string; address: string; city: string; postal_code: string; country: string;
  email: string; phone: string; rc: string; nif: string; nis: string; article_imposition: string;
  vat_number: string; currency: string;
}
export interface PlanPriceOut { id?: string; currency: string; billing_interval: "month" | "year"; amount_minor: number }
export interface PublicPlan { key: string; name: string; description: string; /** null: not defined yet */ limits: Limits | null; prices: PlanPriceOut[] }
export type InvoiceStatus = "draft" | "issued" | "paid" | "void";
export interface InvoiceSummary {
  id: string; number: string | null; status: InvoiceStatus; currency: string; issue_date: string | null;
  due_date: string | null; total_minor: number; paid_at: string | null;
}
export interface ClientInvoice extends Omit<InvoiceSummary, "status"> {
  status: "paid" | "pending" | "overdue" | "cancelled"; period_start: string | null; period_end: string | null;
  payment_method: string | null; payment_reference: string;
}
export interface BillingOverview {
  plan: { key: string; name: string; status: SubscriptionStatus; active: boolean; trial_ends_at: string | null; limits: Limits };
  subscription: {
    started_at: string; period_start: string | null; period_end: string | null; renews_at: string | null;
    billing_interval: "month" | "year" | null; currency: string; amount_minor: number | null;
    amount_source: "contract" | "plan" | null; terms: string; ends_at: string | null;
  };
  usage: Record<string, number>;
  account: BillingAccount; missing_fields: string[]; plans: PublicPlan[];
  pending_request: { kind: "change" | "cancel"; plan_key: string; billing_interval: string; created_at: string } | null;
  invoices: ClientInvoice[];
}
export interface PlatformStats {
  tenants: number; users: number; pending_requests: number | null;
  subscriptions: Record<string, number> | null; invoices: Record<string, number> | null;
  outstanding: Record<string, number> | null; paid_last_30d: Record<string, number> | null;
  usage_month: Record<string, number> | null;
}
export interface AdminScannerAccount {
  account_id: string; email: string; full_name: string; account_status: string;
  created_at: string; last_login_at: string | null; anypulse_access: "active" | "revoked";
  access_revoked_at: string | null; access_revoke_reason: string | null; collections: number;
}
// Phase 7: sent Scanner screenshots waiting for an administrator to choose the brands.
export interface ScannerReviewItem {
  item_id: string; collection_id: string; sent_at: string; reason: string; suggested: string[];
  confidence: number | null; platform: string | null; source_url: string | null;
  page_or_group: string; dialog_title: string; validated: boolean; captured_at: string | null;
  has_image: boolean;
  entries: { kind: "post" | "comment" | "reply"; author: string; text: string; image_text: string; time: string }[];
}
export interface ScannerReviewQueue { total: number; items: ScannerReviewItem[] }
export interface ScannerBrandChoice { name: string; organisations: number }
export interface AdminTenantRow {
  tenant_id: string; name: string; slug: string; created_at: string; plan_key: string; plan_name: string;
  status: SubscriptionStatus; trial_ends_at: string | null; members: number; brands: number;
  mentions_month: number; ai_calls_month: number | null; open_invoices: number | null; pending_request: boolean | null;
}
export interface InvoiceLineOut { description: string; quantity: number; unit_minor: number; amount_minor: number }
export interface AdminInvoice extends InvoiceSummary {
  locale: string; period_start: string | null; period_end: string | null; subtotal_minor: number;
  tax_rate: number; tax_minor: number; stamp_duty_minor: number; amount_in_words: string | null;
  notes: string; payment_method: string | null; payment_reference: string | null;
  void_reason: string | null; voided_at: string | null; created_at: string; lines: InvoiceLineOut[];
}
export interface AdminSubscription {
  plan_key: string; plan_name: string; status: SubscriptionStatus; trial_ends_at: string | null;
  current_period_start: string | null; current_period_end: string | null;
  billing_interval: "month" | "year" | null; currency: string | null; notes: string;
  contract_amount_minor: number | null; terms: string; ends_at: string | null;
}
export interface AdminTenantDetail {
  id: string; name: string; slug: string; created_at: string; subscription: AdminSubscription;
  billing_account: Partial<BillingAccount>; missing_billing_fields: string[];
  usage_month: Record<string, number>; invoices: AdminInvoice[];
  /** null for the roles that do not see it */
  ai_budget: { used: number; limit: number | null; blocked: number; cost_per_mention: number; share: number | null } | null;
  requests: { id: string; kind: "change" | "cancel"; reason: string | null; plan_key: string; billing_interval: string; message: string; status: string; created_at: string }[];
  status: "active" | "suspended" | "deleted"; default_locale: "fr" | "ar" | "en";
  limits: { key: string; plan: number | null; override: number | null | "inherit"; effective: number | null; used: number | null }[];
  members: { id: string; email: string; name: string; role: string; status: string; last_login_at: string | null }[];
  brands: { id: string; name: string; products: number; competitors: number }[];
}
export interface AdminPlan {
  key: string; name: string; description: string; is_active: boolean; is_public: boolean;
  is_default: boolean; sort_order: number; entitlements: Limits; unset: string[]; prices: PlanPriceOut[];
}
export interface ConnectorReview {
  key: string; name: string; access_method: string; legal_basis: string; data_categories: string[] | string;
  restrictions: string; retention_days: number | null;
  review_status: "pending_legal_review" | "approved" | "rejected";
  reviewed_by: string | null; reviewed_at: string | null; review_notes: string;
}

// ---- Social sources (Apify, third-party provider; YouTube Data API, official) ------------------
export type SocialKind = "facebook_page" | "facebook_group" | "tiktok_profile" | "tiktok_hashtag" | "tiktok_search"
  | "linkedin_company" | "reddit_community" | "reddit_search" | "youtube_channel" | "youtube_search"
  | "instagram_hashtag" | "instagram_profile";
export type SocialMetric = "facebook_posts" | "facebook_comments" | "tiktok_results" | "reddit_results" | "linkedin_results" | "youtube_results" | "instagram_posts" | "instagram_comments";
export interface SourceSyncInfo {
  id: string; provider: "apify" | "youtube"; stage: "items" | "comments"; trigger: "schedule" | "manual";
  status: "queued" | "running" | "succeeded" | "partial" | "failed" | "skipped"; max_items: number | null;
  items_fetched: number; items_unreadable: number; mentions_new: number; mentions_known: number;
  results_billed: number; api_units: number; provider_cost_usd: number | null; error_category: string | null;
  error: string | null; created_at: string; finished_at: string | null;
}
export interface SocialSource {
  id: string; project_id: string; kind: SocialKind; platform: SocialPlatform; provider: "apify" | "youtube";
  url: string; query: string; name: string; match_mode: "terms" | "brand"; enabled: boolean;
  frequency_minutes: number | null; coverage_status: Coverage; mentions_count: number;
  last_synced_at: string | null; next_sync_at: string | null; last_error: string | null;
  pending_comment_posts: number; last_sync: SourceSyncInfo | null;
  discovered_via: string; auto_term: string | null;
}
export interface SourceSuggestion {
  id: string; tenant_id: string; tenant_name: string; project_id: string; project_name: string; brand_name: string;
  kind: "facebook_page" | "facebook_group" | "instagram_profile"; url: string; title: string; snippet: string;
  terms: string[]; hits: number; status: "pending" | "accepted" | "dismissed";
  first_seen_at: string; last_seen_at: string;
}
export type ChannelKey = "web" | "rss" | "facebook" | "instagram" | "youtube" | "tiktok" | "linkedin" | "reddit";
export type ChannelStatus = "active" | "no_source" | "not_configured" | "blocked";
export type NotReachable = "facebook_search" | "private_groups" | "personal_profiles" | "stories" | "x" | "tiktok_linkedin_comments" | "private_messages";
export interface CoverageChannel { key: ChannelKey; status: ChannelStatus; sources: number; mentions_30d: number; last_success_at: string | null }
export interface CoverageInfo { project_id: string; languages: string[]; not_reachable: NotReachable[]; channels: CoverageChannel[] }
export interface AdminCoverage extends Omit<CoverageInfo, "channels"> {
  auto_social: boolean; facebook_discovery: FacebookDiscovery; discovery_at: string | null;
  channels: (CoverageChannel & { provider: string; auto_sources: number; pending_suggestions: number; scanner_30d: number; note: string })[];
}
export interface DiscoveryResult {
  status: "ok" | "not_configured" | "blocked" | "off" | "error"; queries: number; results: number;
  new: number; seen_again: number; auto_added: string[]; reason: string; auto_sources_created: number;
}
export interface NameVariant {
  alias: string; script: "latin" | "arabic" | "arabizi";
  kind: "transliteration" | "misspelling" | "abbreviation" | "alias"; origin: "rules" | "ai";
}
export interface NameVariants { variants: NameVariant[]; ai: "used" | "not_configured" | "not_authorized" | "quota_reached" | "error" }
export interface SocialOverview {
  sources: SocialSource[];
  usage: { metric: SocialMetric; used: number; limit: number | null }[];
  providers: { key: "apify" | "youtube" | "serper"; configured: boolean; review_status: string; allowed: boolean; note: string; problem?: string | null; problem_at?: string | null }[];
}

// Brand assistant (backend app/brand_assistant, docs/brand-assistant.md)
export type DraftStatus = "generating" | "ready" | "failed" | "submitted" | "approved" | "rejected";
export interface DraftSpelling { alias: string; script: "latin" | "arabic" | "arabizi"; kind: "transliteration" | "misspelling" | "abbreviation" | "alias" }
export interface DraftItem {
  name: string; sector_id: string | null; aliases: DraftSpelling[]; confidence: "high" | "medium" | "low";
  sources: string[]; verify: boolean; selected: boolean;
}
export interface DraftWord { word: string; reason: string; selected: boolean }
export interface DraftProposal {
  search?: { queries: number; results: number; state: string } | null;
  parent: { name: string; aliases: DraftSpelling[] }; sectors: string[];
  products: DraftItem[]; competitors: DraftItem[]; context: DraftWord[]; exclude: DraftWord[];
}
export interface CatalogDraft {
  id: string; brand_id: string | null; name: string; own_brands: string[]; status: DraftStatus;
  proposal: DraftProposal | null; evidence: { n: number; title: string; url: string; snippet: string }[];
  error: string | null; review_note: string; created_at: string; submitted_at: string | null; reviewed_at: string | null;
  monitoring?: boolean | null;
}
