# Catalog: brands, sectors, products, competitors

A brand (the parent, e.g. Cevital) has:

- **Sectors** (migrations 0031, 0032): its lines of business, **picked from the operator's
  reference list** (`sector_groups`, `sector_catalog`: 20 groups, about 200 sectors, names in
  French, English and Arabic, seeded from `backend/migrations/sector_taxonomy.py`). Clients
  cannot type a sector, so every organization uses the same names. They organise the catalog
  and the comparisons and are **not limited** by the plan.
- **Products**: the brands it sells (Elio, Fleurial, Skor…), each in one sector or none.
- **Competitors**: each in one sector (Afia in Huile) or none, meaning it competes with the
  whole brand, in every sector.
- **Keywords**: include, context and exclusion words (docs/relevance.md).

API: `GET /api/v1/sector-catalog` (the list offered); `/api/v1/brands/{id}/sectors` (GET, POST
`{catalog_id}`, DELETE: its products and competitors stay, without a sector); `sector_id` on
products and competitors.

Operator console, tab "Secteurs" (`/api/v1/admin/sector-catalog`, platform administrators):
add groups and sectors, edit the three names, retire an entry (`active=false`): it is no longer
offered, brands that use it keep it. Nothing is deleted. Sectors typed before 0032 were matched
on their French name; the others show "à remplacer".

## Plan limits

| Entitlement | Counts | Starting values (operator console) |
|---|---|---|
| `max_tracked_names` | brands + products of the organization: each name is searched for on its own, so this is what a plan sells | trial 3, starter 3, professional 10, business 30, agency 60, enterprise/unlimited no limit |
| `max_competitors_per_sector` | competitors of one brand in one sector; competitors without a sector are one group | trial 3, starter 3, professional 5, business 8, agency 10, enterprise/unlimited no limit |
| `max_competitors_per_brand` | unchanged | |

Volume quotas (mentions, AI calls, social results) still apply. Items created before a limit
was lowered are kept; only new ones are refused (`plan_limit_reached`, HTTP 402).

## Analytics by sector

`sector=<id>` (with the brand) narrows every tab to the sector's products and competitors,
plus the brand's competitors without a sector. The brand's own generic mentions ("Cevital")
are not in a sector.
