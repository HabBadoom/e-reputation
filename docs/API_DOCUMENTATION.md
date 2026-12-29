# API

Base path `/api/v1`. Interactive docs (non-production): `/api/docs`, schema `/api/openapi.json`.

## Conventions

- **Auth**: browser → httpOnly cookies + `X-CSRF-Token` header (value of the `ri_csrf` cookie) on POST/PATCH/DELETE. API client → send `X-Auth-Mode: token` on login/register/refresh to receive tokens in the body, then `Authorization: Bearer <access_token>`.
- **Tenant**: always the tenant in your token. Switch with `POST /auth/switch-tenant`.
- **Errors**: `{"error": {"code", "message", "request_id", "details?"}}`. Codes include `unauthorized`, `token_expired`, `membership_revoked`, `forbidden`, `csrf_failed`, `not_found`, `conflict`, `duplicate`, `last_owner`, `email_taken`, `email_unverified`, `invalid_token`, `invalid_mfa_code`, `mfa_enabled`, `already_verified`, `session_revoked`, `plan_limit_reached` (402), `run_in_progress`, `invalid_invitation`, `validation_error`, `rate_limited`, `internal_error`.
- **Pagination**: `limit` + `offset`, response `{items, total, limit, offset}`.
- **Request IDs**: send `X-Request-ID` to correlate; always echoed back.
- Resources in another tenant return **404**, identical to non-existent ones.

## Endpoints

Clients never see how a mention was collected (decision 2026-12-03): every social-network mention — Scanner, Apify or YouTube API — is shown as a post of its network: `collection_method` `social`, `verification_status` `social_record`, `connector` `social`, `platform` set, no `provider_fields`, no internal link (`url` empty when the post address is unknown); filter `verification=social_record`. Web mentions keep their generic method with `connector` `web` or `rss`. Run summaries list channels (`web_search`, `rss`), not providers, and omit the platform's automation and discovery work. `GET /connectors` is for platform administrators only. Platform administrators see the full provenance in the console.


| Method | Path | Permission | Notes |
|---|---|---|---|
| POST | `/auth/register` | public, rate-limited | Creates user + organization (owner), or joins one with `invitation_token` instead of `organization_name` |
| POST | `/auth/login` | public, rate-limited | Optional `tenant_id` |
| POST | `/auth/login/mfa` | MFA challenge token | `{mfa_token, code}`; code = 6 digits or recovery code. When MFA is on, `/auth/login` returns `{mfa_required: true, mfa_token, expires_in}` instead of a session |
| POST | `/auth/email/verify` | public | `{token}` from the email link |
| POST | `/auth/email/resend` | authenticated, 5/h | 409 if already verified |
| POST | `/auth/password/forgot` | public, rate-limited | Always 202 |
| POST | `/auth/password/reset` | public | `{token, password}`; revokes all sessions |
| POST | `/auth/password/change` | authenticated | `{current_password, new_password}`; returns a fresh session |
| GET | `/auth/mfa` | authenticated | `{enabled, recovery_codes_remaining}` |
| POST | `/auth/mfa/setup` | authenticated | `{secret, otpauth_uri}` (not yet active) |
| POST | `/auth/mfa/enable` | authenticated | `{code}` → `{recovery_codes}` (shown once) |
| POST | `/auth/mfa/disable` | authenticated | `{password, code}` |
| POST | `/auth/mfa/recovery-codes` | authenticated | `{code}` → new `{recovery_codes}` |
| POST | `/auth/refresh` | refresh token | Rotates; reuse revokes family |
| POST | `/auth/logout` | — | Revokes refresh family, clears cookies |
| GET | `/auth/me` | authenticated | User, current tenant, permissions, all tenants |
| POST | `/auth/switch-tenant` | member of target | New token pair |
| GET / PATCH | `/organization` | `tenant:read` / `tenant:update` | |
| GET | `/roles` | authenticated | |
| GET | `/members` | `members:read` | |
| PATCH | `/members/{membership_id}` | `members:manage` | `{role}`; rank rules apply |
| DELETE | `/members/{membership_id}` | `members:manage` (or self = leave) | Last owner protected |
| GET / POST | `/invitations` | `members:manage` | POST returns `token` **once** |
| DELETE | `/invitations/{id}` | `members:manage` | Revoke |
| POST | `/invitations/accept` | authenticated, verified email must match | Joins and switches to that tenant |
| GET / POST | `/brands` | `brands:read` / `brands:write` | `q` searches name + aliases; `status` filter |
| GET / PATCH / DELETE | `/brands/{id}` | read / write / `brands:delete` | |
| POST | `/brands/{id}/aliases` | `brands:write` | `script` auto-guessed if omitted |
| DELETE | `/brands/{id}/aliases/{alias_id}` | `brands:write` | |
| GET | `/dashboard/summary` | `brands:read` | Real counts; unbuilt capabilities flagged `available: false` |
| GET | `/admin/audit-logs`, `/admin/jobs`, `/admin/staff` | internal role | see `ACCESS_CONTROL.md` |
| GET, PUT | `/members/{id}/permissions` | `members:manage` | permissions of one member |
| GET / DELETE | `/auth/sessions` | authenticated | List own sessions; DELETE = sign out all others |
| DELETE | `/auth/sessions/{id}` | authenticated | Sign out one session (immediate) |
| GET | `/organization/plan` | `tenant:read` | Plan, limits (`null` = unlimited) and usage |
| GET / POST | `/brands/{id}/products` | `brands:read` / `brands:write` | `{name, category, description, aliases[]}` |
| PATCH / DELETE | `/brands/{id}/products/{pid}` | `brands:write` | |
| GET / POST | `/brands/{id}/competitors` | read / write | `{name, website, aliases[], notes}`; plan limit per brand |
| PATCH / DELETE | `/brands/{id}/competitors/{cid}` | `brands:write` | |
| GET / POST | `/brands/{id}/keywords` | read / write | `{expression, kind: include\|exclude\|context, language?}`; `context` words narrow the brand: a mention matched through the brand name is kept only if it also names one of them; the query plan shows them in `context` |
| DELETE | `/brands/{id}/keywords/{kid}` | `brands:write` | |
| GET / POST | `/monitoring-projects` | `monitoring:read` / `monitoring:write` | `{name, brand_id, frequency_minutes, include_competitors, languages[], status}`; creating the project or changing `include_competitors` updates the automatic social searches (automation is a platform setting, not a client one) |
| GET / PATCH / DELETE | `/monitoring-projects/{id}` | read / write | Pausing clears `next_run_at`; resuming schedules now |
| POST | `/monitoring-projects/{id}/runs` | `monitoring:write` | 202, queues a manual run; 409 if one is queued/running |
| GET | `/monitoring-projects/{id}/runs` | `monitoring:read` | Latest runs with `summary` |
| GET | `/monitoring-projects/{id}/query-plan` | `monitoring:read` | Exact terms/exclusions a run will search |
| GET | `/monitoring-projects/{id}/coverage` | `monitoring:read` | The client's view: per network (`web`, `rss`, `facebook`, `instagram`, `youtube`, `tiktok`, `linkedin`, `reddit`) `status` (`active` when the platform collects there or mentions arrived in 30 days, else `no_source`), sources, mentions 30 d (all collection methods, Scanner deliveries included), last success; `not_reachable[]`. No provider, agent or review state |
| POST | `/onboarding/variants` | `brands:write` | `{name, context: brand\|competitor\|product}` → `{variants: [{alias, script, kind, origin: rules\|ai}], ai: used\|not_configured\|not_authorized\|quota_reached\|error}`; nothing saved; AI usage metered; 30 per hour |
| GET | `/mentions` | `mentions:read` | Filters: `brand_id, project_id, entity_type, verification, domain, since, until, q, include_reposts, sentiment, language, about_target`; each item has an `analysis` block |
| GET | `/mentions/{id}` | `mentions:read` | Full provenance (canonical URL, connector, provider fields, source) |
| GET | `/mentions/export.csv` | `mentions:read` | Same filters, max 5,000 rows, formula-neutralised |
| GET / POST | `/sources` | `sources:read` / `sources:write` | POST `{kind: rss\|website, url, name?, category?, language?}` checks immediately; websites return discovered feeds |
| POST | `/sources/{id}/check` | `sources:write` | Reachability, robots.txt, feed validity, feed discovery |
| PATCH / DELETE | `/sources/{id}` | `sources:write` | Enable/disable, rename, categorise |
| GET | `/connectors` | `sources:read` | Capabilities, limitations, configured?, compliance status |
| PATCH | `/mentions/{id}/analysis` | `nlp:correct` | `{sentiment?, sarcasm?, about_target?, intents?}`; stored beside the AI output |
| POST | `/mentions/analyze` | `nlp:correct` | Queue analysis of pending/failed/blocked mentions (max 500) |
| GET | `/nlp/status` | authenticated | Per-task validation (latest benchmark vs thresholds) |
| GET | `/nlp/expressions` | authenticated | Seed Darija expression dictionary |
| GET | `/nlp/corpus/stats`, `/nlp/corpus/queue` | platform admin | Corpus counts; gold items awaiting verification |
| POST | `/nlp/corpus/sample` | platform admin | `{n, split}` script-balanced sampling into gold |
| POST | `/nlp/corpus/{id}/verify`, `/reject` | platform admin | `{labels: {sentiment, sarcasm, about_target, language, intents}}` |
| GET / POST | `/nlp/benchmark` | platform admin | Runs (metrics) / start a run |
| GET | `/analytics/overview` | `mentions:read` | `brand_id?, days (1–365)`: daily series, totals vs previous period, reputation index (null below minimum sample), entities with share of voice, emerging topics, active crises |
| GET | `/crises` | `alerts:read` | `brand_id?, status?` |
| GET | `/alerts`, `/alerts/summary` | `alerts:read` | Filters `status, severity, kind, brand_id`; summary = open count by severity |
| POST | `/alerts/{id}/acknowledge`, `/resolve`, `/alerts/acknowledge-all` | `alerts:manage` | |
| POST | `/alerts/evaluate` | `alerts:manage` | 202, queues an evaluation now (once while pending) |
| GET / POST | `/alert-rules` | `alerts:read` / `alerts:manage` | `{name, kind, brand_id?, params{min_count, z_threshold, max_age_days, error_threshold, escalation_only}, min_severity, channels[in_app,email,webhook], notify_roles, webhook_id?}` |
| POST | `/alert-rules/defaults` | `alerts:manage` | Adds recommended rules for missing kinds (idempotent) |
| PATCH / DELETE | `/alert-rules/{id}` | `alerts:manage` | |
| GET / POST | `/webhooks` | `alerts:manage` | POST `{name, url}` (public https only) returns the signing `secret` **once** |
| PATCH / DELETE | `/webhooks/{id}`; POST `/webhooks/{id}/test`, `/rotate-secret` | `alerts:manage` | test sends a signed `ping` |
| POST | `/reports` | `reports:create` | 202 `{kind: daily\|weekly\|monthly\|crisis\|competitor\|custom, format: pdf\|xlsx\|csv\|html, locale, brand_id?, period_start?, period_end?}` (custom needs a period ≤ 366 days, timezone-aware) |
| GET | `/reports`, `/reports/{id}`, `/reports/{id}/download` | `reports:read` | download 409 until `ready`; always an attachment |
| DELETE | `/reports/{id}` | `reports:create` | |
| GET | `/browser/missions`, `/browser/missions/{id}` | `browser:read` | Filters `status, kind`; detail = authorization record, event timeline, sessions, challenges |
| POST | `/browser/missions/{id}/cancel` | `browser:run` | 409 when already final |
| GET | `/browser/challenges` | `browser:read` | Detected challenges with state, fallback and cooldown |
| GET | `/browser/fleet` | platform admin | Workers, capacity, domains cooling down |
| POST | `/sources/{id}/browser-check` | `browser:run` | 202 `{mission_id, status, error}`; refused missions come back `FAILED` with the reason |
| PATCH | `/sources/{id}` | `sources:write` | now also `render_mode: auto\|static\|browser` |
| GET | `/ai/agents` | `ai:read` | Agent catalog (responsibility, tools, timeout, version), playbooks, action policy, permission ceiling |
| POST | `/ai/tasks` | `ai:run` | 202 `{kind: brand_health\|crisis_response\|competitor_review\|source_discovery\|respond_to_mention\|report\|ask, brand_id?, goal?, mention_id?, report_format?, report_kind?, locale}`; 402 when the daily quota is reached |
| GET | `/ai/tasks`, `/ai/tasks/{id}` | `ai:read` | Detail: plan, agent runs, findings, actions with approval state |
| GET | `/ai/approvals` | `ai:read` | Actions waiting for approval (expired ones are closed) |
| POST | `/ai/actions/{id}/approve`, `/reject` | `ai:approve` | `{comment?, reply?}` — `reply` edits a draft before approval; 409 if not pending |
| PATCH | `/brands/{id}` | `brands:write` | now also `response_tone`, `response_guidelines` |
| GET | `/billing` | `billing:read` | Plan, status, limits, usage (counters + this month), public plans with prices, pending request, issued invoices, billing details and what is missing |
| PUT | `/billing/account` | `billing:manage` | Billing details (RC, NIF, NIS, article d'imposition…) |
| POST / DELETE | `/billing/plan-request` | `billing:manage` | `{plan_key, billing_interval: month\|year, message?}`; 409 if one is pending; notifies `REPINTEL_PLATFORM_NOTIFY_EMAILS` |
| POST | `/billing/cancel-request` | `billing:manage` | `{reason, message?}`; replaces a pending change; 409 if a stop is already pending or planned; access stays until the period ends once approved |
| GET | `/billing/invoices/{id}/pdf` | `billing:read` | Issued / paid / void invoices only |
| GET | `/admin/stats`, `/admin/tenants`, `/admin/tenants/{id}` | platform admin + MFA | Platform figures; organisations with plan, usage, open invoices; one organisation's subscription, billing details, usage, invoices, requests |
| PATCH | `/admin/tenants/{id}/subscription` | 〃 | `{plan_key?, status?, trial_ends_at?, current_period_start?, current_period_end?, billing_interval?, currency?, notes?}`; audited in the organisation; closes matching requests |
| POST | `/admin/tenants/{id}/requests/{rid}` | 〃 | `{status: done\|declined}` |
| POST / PUT | `/admin/tenants/{id}/invoices[/{iid}]` | 〃 | Draft `{lines: [{description, quantity, unit_minor}], currency, tax_rate?, stamp_duty_minor?, locale, period_start?, period_end?, notes}` or `{from_subscription: true}` (needs an active price) |
| POST | `/admin/tenants/{id}/invoices/{iid}/issue`, `/paid`, `/void` | 〃 | issue needs seller identity + buyer identifiers (422 otherwise); paid `{method, reference?, paid_at?}`; void `{reason}` (a draft is deleted) |
| GET | `/admin/tenants/{id}/invoices/{iid}/pdf` | 〃 | Drafts too (marked as such) |
| GET / PATCH | `/admin/plans`, `/admin/plans/{key}` | 〃 | name, description, active, public, order |
| PUT | `/admin/plans/{key}/entitlements` | 〃 | `{key: int\|null}`; unknown keys or negatives → 422 |
| POST / DELETE | `/admin/plans/{key}/prices[/{id}]` | 〃 | `{currency, billing_interval, amount_minor}` replaces the active price |
| GET / PATCH | `/admin/connectors[/{key}]` | 〃 | `{review_status, review_notes}` — record of the legal review |
| GET | `/metrics` | bearer `REPINTEL_METRICS_TOKEN` | Prometheus text, aggregates only; 404 when disabled or wrong token |
| GET | `/admin/social/suggestions?status=pending\|accepted\|dismissed&limit=` | platform admin | Agents' review queue across organisations (definer function `admin_source_suggestions`): Facebook Pages, groups not followed automatically and Instagram accounts found by discovery, with organisation, brand and project names |
| POST | `/admin/tenants/{tid}/suggestions/{sid}/accept` | platform admin | `{match_mode: terms\|brand}` → creates (or links) the social source; 409 `already_decided`; audited in the organisation's log |
| POST | `/admin/tenants/{tid}/suggestions/{sid}/dismiss` | platform admin | 409 `already_decided` |
| GET | `/admin/tenants/{tid}/monitoring-projects` | platform admin | Projects with their automation settings (`auto_social`, `facebook_discovery`, `discovery_at`) |
| PATCH | `/admin/tenants/{tid}/monitoring-projects/{pid}/automation` | platform admin | `{auto_social?, facebook_discovery?: auto\|suggest\|off}` |
| GET | `/admin/tenants/{tid}/monitoring-projects/{pid}/coverage` | platform admin | Agents' view: client fields + provider, automatic sources, pending candidates, Scanner share, provider note |
| POST | `/admin/tenants/{tid}/monitoring-projects/{pid}/discover` | platform admin | Discovery now + automatic searches update; `{status, queries, results, new, seen_again, auto_added[], reason, auto_sources_created}`; 3 per day per project |
| GET | `/admin/tenants/{tid}/social-sources?project_id=` | platform admin | Social sources of the organisation with last sync, usage per platform vs caps, provider status. Clients have no social-source route (decision 2026-12-03) |
| POST | `/admin/tenants/{tid}/social-sources` | platform admin | `{project_id, kind, url? \| query?, name?, match_mode: terms\|brand, frequency_minutes?}`; kinds: `facebook_page`, `facebook_group`, `instagram_profile` (`instagram.com/name` or `@name`), `instagram_hashtag`, `youtube_channel`, `youtube_search`, `tiktok_profile`, `tiktok_hashtag`, `tiktok_search`, `linkedin_company`, `reddit_community`, `reddit_search`; addresses validated and normalised; 409 if the project already follows it |
| PATCH / DELETE | `/admin/tenants/{tid}/social-sources/{id}` | platform admin | `{name?, enabled?, match_mode?, frequency_minutes?}`; delete keeps the mentions; a deleted automatic search is never recreated |
| POST | `/admin/tenants/{tid}/social-sources/{id}/sync` | platform admin | Collect now (202); 409 if a sync is running; 6 per hour per source |
| GET | `/admin/tenants/{tid}/social-sources/{id}/syncs` | platform admin | Sync history: stage (posts / comments), status, items read / unreadable, mentions new / known, results billed, YouTube units, cost reported by Apify, error category |
| GET | `/healthz`, `/readyz` | public | Liveness; readiness checks DB + Redis |

## AynPulse Scanner

Separate accounts and tokens, mounted when `REPINTEL_SCANNER_ENABLED=true`. Browsers use the `sc_*` cookies and `X-CSRF-Token` = `sc_csrf`. Full table in [SCANNER.md](SCANNER.md#api).

| Method | Path | Notes |
|---|---|---|
| POST | `/scanner/auth/register`, `/scanner/auth/login`, `/scanner/auth/refresh`, `/scanner/auth/logout` | Same conventions as `/auth/*` (`X-Auth-Mode: token` for API clients) |
| GET | `/scanner/auth/me` | Scanner account |
| GET | `/scanner/anypulse` | May this agent send collections (revoked only by platform admins) |
| GET | `/scanner/sessions/current`, `/scanner/sessions`, `/scanner/sessions/{id}` | Most recent open collection (created if none), history, one collection |
| POST, GET | `/scanner/sessions`, `/scanner/sessions/open` | Start another collection (≤ 5 open per agent), list the open ones |
| PATCH / POST | `/scanner/sessions/{id}` `{title}`; `/scanner/sessions/{id}/cancel` | Rename; discard (409 `session_not_open`) |
| POST | `/scanner/sessions/{id}/screenshots` | Multipart `files`; per-file results |
| GET / PUT | `/scanner/sessions/{id}/items`, `/scanner/sessions/{id}/items/order` | Items in order; reorder |
| DELETE | `/scanner/items/{id}` | Remove an item and its file |
| GET | `/scanner/files/{id}/content` | Sanitised image, owner only |
| GET / DELETE | `/scanner/browser`, `/scanner/browser/profile` | Built-in browser availability and WebSocket URL; forget the saved session |
| WS | `/scanner/browser/ws` | Built-in browser (scanner-browser service); protocol in SCANNER.md |
| GET / POST | `/scanner/extraction`, `/scanner/items/{id}/entries`, `/scanner/items/{id}/extract`, `/scanner/sessions/{id}/extract` | Phase 4: extraction status, entries read from a screenshot, read again, queue pending |
| PATCH / DELETE | `/scanner/entries/{id}` | Agent correction of author or text; removal |
| POST | `/scanner/items/{id}/validate` | Agent validates (or withdraws) the reading of a screenshot |
| POST | `/scanner/sessions/{id}/links` | Phase 5: record a pasted link (opened in the built-in browser by the app) |
| POST | `/scanner/sessions/{id}/send`, `/resend` | Phase 7: send the collection to AynPulse; retry a failed sending |
| GET | `/admin/scanner/review`, `/admin/scanner/brands`, `/admin/scanner/items/{id}/image` | Platform admins: screenshots to attribute, followed brands, image |
| POST | `/admin/scanner/review/{item_id}` | `{brands: [...]}` deliver, or `{discard: true}` |
| GET / POST | `/admin/scanner/accounts`, `/admin/scanner/accounts/{id}/revoke`, `/restore` | Platform admin + MFA |

## Example (API client)

```bash
curl -s -X POST localhost:8000/api/v1/auth/login -H 'content-type: application/json' \
  -H 'x-auth-mode: token' -d '{"email":"me@example.dz","password":"…"}'
# → {"access_token":"…","refresh_token":"…","expires_in":900,"tenant_id":"…"}
curl -s localhost:8000/api/v1/brands -H "authorization: Bearer $ACCESS"
```

## Webhooks

Each new alert is POSTed as JSON (`event: "alert.created"`, `id`, `tenant_id`, `created_at`, `alert{kind, severity, title, body, brand_id, status, data, url}`), with headers:

| Header | Value |
|---|---|
| `X-RepIntel-Event` | `alert.created` or `ping` |
| `X-RepIntel-Delivery` | alert id (idempotency key) |
| `X-RepIntel-Timestamp` | Unix seconds |
| `X-RepIntel-Signature` | `sha256=` + hex HMAC-SHA256(secret, `"{timestamp}.{raw body}"`) |

Verify in constant time and reject timestamps older than ~5 minutes. Non-2xx answers, redirects and timeouts are retried with backoff (5 attempts), and the last status/error is shown in the UI.

```python
import hmac, hashlib, time
def verify(secret: str, headers, body: bytes) -> bool:
    ts = headers["X-RepIntel-Timestamp"]
    if abs(time.time() - int(ts)) > 300:
        return False
    mac = hmac.new(secret.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    return hmac.compare_digest("sha256=" + mac, headers["X-RepIntel-Signature"])
```


## Upgrades and the client sheet (0.25.0)

- A `plan_limit_reached` error (HTTP 402) is shown with a "Choisir une offre supérieure" button that
  leads to `/subscription#plans`; the owner or an administrator (`billing:manage`) sends
  `POST /api/v1/billing/plan-request`. The account keeps working with its current plan meanwhile.
- `POST /api/v1/admin/tenants/{id}/requests/{rid}` `{"status": "done"}` now **applies** the requested
  plan and billing interval (a trial, expired or cancelled subscription becomes active);
  `declined` leaves the plan unchanged.
- Client sheet (platform administrators): `GET /api/v1/admin/tenants/{id}` also returns `status`,
  `default_locale`, `limits` (per key: plan value, this client's override or `"inherit"`,
  value applied, usage), `members` and `brands`.
  - `PATCH /api/v1/admin/tenants/{id}` `{name, status: active|suspended, default_locale}`
    (an operator cannot suspend their own organization).
  - `PUT /api/v1/admin/tenants/{id}/billing-account`: the client's legal details.
  - `PUT /api/v1/admin/tenants/{id}/limits` `{"overrides": {"max_tracked_names": 15,
    "max_webhooks": null}}`: limits for this client only (`null` = no limit; absent keys follow
    the plan; migration 0034, `subscriptions.limit_overrides`). They apply everywhere the plan's
    limits do.
