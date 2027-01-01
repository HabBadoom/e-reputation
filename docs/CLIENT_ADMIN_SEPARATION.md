# Client workspace / administration console: final report

Branch `feature/aynpulse-client-admin-separation`, from `main` at 4414bb3 (0.35.1). Sprints 1 to 7, 28–29 December 2026. Not merged.

## 1. Before

One Next.js application with a single layout and menu for everyone; 246 API routes; a yes/no platform administrator flag. Browser fleet, AI agents and language pages, and their APIs, were readable by every client role. The billing page showed AI calls, tokens, searches and browser visits. Already sound and kept: sessions, two-step verification, permission check on each request, row-level security per organisation.

## 2. Now

- One domain. `/dashboard`, `/mentions`, `/subscription`… for clients; `/admin/…` for the AynPulse team, with its own layout and compulsory two-step verification. The Scanner keeps its address and accounts.
- After signing in: `/admin` for the team, `/dashboard` for clients, `/subscription` for a billing manager.
- Former addresses redirect: `/billing` → `/subscription`, `/coverage` → `/monitoring`, `/browser` → `/admin/collectors`, `/ai-agents` → `/admin/agents`, `/nlp` → `/admin/nlp`, `/audit` → `/admin/audit`, `/admin/tenants/:id` → `/admin/organizations/:id`.

| Client menu | |
|---|---|
| Pilotage | Tableau de bord, Marques |
| Monitoring | Surveillance, Mentions, Alertes |
| Intelligence | Analyses, Rapports |
| Mon organisation | Sources, Équipe, Paramètres, Mon abonnement |
| Compte personnel | Mon compte |

| Console menu | |
|---|---|
| Vue plateforme | Tableau de bord global, Clients et organisations, Abonnements et revenus |
| Supervision technique | Connecteurs, Sources sociales, Navigateurs et collecteurs, Scanner, Agents IA, Files d'attente, Langue (TAL) |
| Gestion plateforme | Offres et fonctionnalités, Secteurs, Équipe interne, Journal d'audit |

The "Administration" button in the client space is shown to the AynPulse team only.

## 3. Rights

See [ACCESS_CONTROL.md](ACCESS_CONTROL.md): four internal roles, five client roles, permissions of one member.

## 4. Migrations

| | |
|---|---|
| 0050 | Internal roles, audit log and queues across the platform |
| 0051 | Billing role, permissions of one member, audit log closed to clients |
| 0052 | Contract amount and conditions |
| 0053 | Stop requests, planned end, five existing plans made active |

All reversible; data is kept on the way up. Going back removes what these columns hold (individual permissions, contract amounts, stop requests).

## 5. Subscription interface

- `GET /billing`: plan, status, dates, contract amount, conditions, usage, invoices with a client status, billing details, public plans, pending request. Nothing about costs, providers, AI or browsers.
- `POST/DELETE /billing/plan-request`, `POST /billing/cancel-request`, `PUT /billing/account`: owner and billing manager.
- Approving a stop keeps access until the end of the period or trial; without one it applies at once. Invoicing and payment recording stay manual.

## 6. The 13 required tests

| | Requirement | Checked by |
|---|---|---|
| 1 | Clients cannot open `/admin` | `test_ui.py` (real browser), `test_rbac.py` |
| 2 | Nor call the technical APIs | `test_platform_roles.py`, `test_separation.py` |
| 3 | No data of another client | `test_separation.py`, `test_tenant_isolation.py`, `tests/sql` |
| 4 | No invoice of another client | `test_separation.py`, `test_rls_billing.sql` |
| 5 | Analyst: no billing without a permission | `test_separation.py`, `test_platform_roles.py` |
| 6 | Reader: changes nothing | `test_separation.py` |
| 7 | Owner sees its subscription | `test_subscription.py`, `test_ui.py` |
| 8 | Team reaches the console | `test_platform_roles.py` (every route × every role) |
| 9 | Hiding is not authorising | `test_separation.py` calls the API without the interface |
| 10 | Existing functions still work | whole backend and frontend suites |
| 11 | French, Arabic, English | `test_ui.py`, `i18n.test.ts` |
| 12 | Right to left | `test_ui.py` |
| 13 | Light and dark | `test_ui.py` |

## 7. Limits

- The older `admin_*` SQL functions (0005–0048) check that the caller belongs to the team, not the precise internal role; for those the API alone enforces the role.
- Scripts are not restricted by the Content-Security-Policy.
- No dependency lock files: each build takes the latest compatible versions.
- `echarts` 5 has a moderate advisory (GHSA-fgmj-fm8m-jvvx) on a chart type not used here; the fix is a major version.
- Interface checks run in Chromium only, on test data. AI replies and provider collection are simulated in tests.
- Connector compliance texts in the console are in English.
- Not built: support and incidents, configuration screen, partial payments, online payment.

## 8. Preproduction

1. Back up: `scripts/backup.sh` (0050–0053 change the database).
2. `git checkout <commit>`, `scripts/merge-env.sh --set REPINTEL_VERSION=<image>`, `scripts/start-server.sh`; wait for "AynPulse is up". Migrations run by themselves.
3. Going back to a version older than the current schema needs `alembic downgrade` first, with the new image.
