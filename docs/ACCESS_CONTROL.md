# Access control

One domain name, two spaces: the client workspace and the administration console (`/admin`).
Menus only follow the rights below; the API checks them on every request.

## AynPulse team (`users.platform_role`, migration 0050)

Source: `backend/app/modules/admin/roles.py`. Routes ask for a capability; anything not listed is refused. Two-step verification is required (`REPINTEL_ADMIN_REQUIRE_MFA`).

| Capability | super_admin | platform_manager | technical_admin | support |
|---|---|---|---|---|
| `overview:read`, `customers:read` | yes | yes | yes | yes |
| `customers:write`, `subscriptions:read/write`, `plans:manage`, `sectors:manage` | yes | yes | – | – |
| `connectors`, `social`, `collectors`, `scanner`, `agents`, `nlp` (`:manage`), `queues:read` | yes | – | yes | – |
| `audit:read`, `staff:manage` | yes | – | – | – |

- `customers:read` gives identity, plan name and status, members and brands. Invoices, limits and billing details need `subscriptions:read`; AI budget and usage need that or `agents:manage`. Mentions are never part of it.
- Correcting an analysis, setting a mention aside or restoring it, tags and the analysis backlog exist only in the console (**Mentions des clients**, `/admin/tenants/{id}/mentions…`, capability `nlp:manage`), without being a member of the client's organisation. So does the list of mentions set aside: `/mentions`, its detail and its export never return them. Opening the list writes `platform.mentions_viewed` (once per 30 min), each correction `platform.mention_corrected`.
- Opening a client's sheet writes `platform.client_viewed` to the audit log (once per person and 30 min).
- `super_admin` is given on the server only: `UPDATE users SET platform_role = 'super_admin' WHERE email = '…'` (the former `is_platform_admin = true` still works and means the same). The three other roles are given in **Équipe interne**.
- The API's database role can change neither column (trigger). `admin_staff`, `admin_set_staff_role`, `admin_audit_logs` and `admin_jobs` check the role in the database too.
- Known limit: the older `admin_*` SQL functions and row policies (0005–0048) check team membership, not the precise role. For those the role is enforced by the API only.

## Client organizations

| Role | May |
|---|---|
| `owner` | everything in the organization |
| `admin` | everything except deleting the organization and managing billing; **sees** the subscription and invoices (decision 2026-12-28) |
| `analyst` | reads; edits brands, monitoring, sources, alerts, reports, saved views and events; asks for reply drafts |
| `viewer` | reads |
| `billing` | subscription and invoices only |

Permissions of one member (`membership_permissions`, migration 0051) are added to or withdrawn from the role; the delegable list is in `backend/app/modules/tenancy/permissions.py`. Nobody gives what they do not hold, changes themselves, an owner or an equal role. A role change clears them. Changes are audited (`member.permissions_changed`).

`/billing` and `/organization/plan` send clients the commercial scope only (`CLIENT_LIMITS` in `billing/entitlements.py`); `/sources` hides how a site is read.

Not reachable by clients, owner included: `/tags` (internal capability `nlp:manage`), `/admin/*` (audit log and queues included), `/browser/*`, `/ai/agents`, AI tasks other than replies to mentions, `/nlp/validation`, `/nlp/expressions`, `/nlp/corpus/*`. Replies are returned without agents, models, plans or checks.

Tests: `backend/tests/test_separation.py` (every route: without an account, by client role, with the ids of another client), `test_platform_roles.py` (every console route × every role), `test_rbac.py`, `frontend/src/lib/navigation.test.ts`.
