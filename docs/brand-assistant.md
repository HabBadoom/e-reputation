# Brand assistant

Code: `backend/app/brand_assistant/` (migration 0033). Prepares a brand's catalog for the client
to review; **nothing is monitored before the organization's administrator approves it.**

## Screens

- `/brands/assistant` (button "Assistant IA" on the brands page; "Compléter avec l'assistant IA"
  on a brand's page passes `?brand=<id>`): start a proposal, list proposals and their status.
- `/brands/assistant/<id>`: waits while the draft is prepared (polls every 3 s), then shows the
  company's spellings, brands and products, competitors (each with a tick box, editable name,
  sector picker, spellings, confidence, "to verify" flag and source links), context and
  exclusion words, and the sources consulted. A sticky bar shows what approval will use from
  the plan (tracked names, competitors per sector) and the actions: save, submit; for owners and
  administrators of a submitted draft, approve (with an optional note) or reject with a note.

## Flow

1. `POST /api/v1/brand-assistant/drafts` `{name, own_brands[], brand_id?}` (permission
   `brands:write`): checks `max_brand_assistant_runs_per_day` (its own quota, not the monthly AI
   calls) and queues the job `catalog.assist`. Status `generating`.
2. The job searches the web (Serper, at most 6 queries: the company's brands, subsidiaries and
   products, its competitors, each brand typed by the client; after the AI, up to 4 more
   queries, search only, on the main brands of each proposed sector so competitors get
   sources too; at most 45 pages) and sends the name, the typed
   names, the allowed sector keys and the numbered results to the AI (strict JSON schema,
   prompt `brand-assistant-1.1`). Status `ready`, or `failed` with a reason
   (`ai_not_available`, `ai_rate_limited`…).
3. The answer is checked (`service.build_proposal`): names cleaned (no links, tags, e-mails),
   duplicates removed, sectors limited to the operator's reference list, spellings whose script
   does not match their characters dropped, sources limited to the results really given, brand
   names removed from context words. Sources are also found by reading the results: an item
   named in a result gets it as a source, loses "verify", and goes from low to medium
   confidence (ticked). Generic words (produit, marque, alimentaire, Algérie, الجزائر, score…)
   are never proposed; an exclusion word that appears in a result next to one of the company's
   own brands is dropped (the mountain a spring water is named after). The names typed by the client are always kept. Rule-based
   spellings (without accents, without spaces) are added. Items with low confidence or no
   source are flagged `verify`; low-confidence items start unticked.
   The plan is applied when ticking: the client's own brands first, then the surest items, up
   to the tracked names left; competitors up to the per-sector limit. The rest stays listed,
   unticked. `proposal.search` tells the client how the search went (queries, pages read,
   or why it was unavailable).
4. The client edits the whole proposal (`PUT /drafts/{id}`), then submits it
   (`POST /drafts/{id}/submit`).
5. An owner or administrator (`catalog:approve`) approves (`POST /drafts/{id}/approve`) or
   rejects with a note (`POST /drafts/{id}/reject`; the client can edit and submit again).

## Approval

Creates or completes, in one transaction: the brand (or the one named in `brand_id`, or an
existing brand with the same name), its spellings, its sectors (those chosen and those of the
ticked items), the ticked products and competitors (existing ones get the new spellings and a
sector if they had none), the context and exclusion words. Every plan limit is checked on the
way (`max_brands`, `max_tracked_names`, `max_competitors_per_brand`,
`max_competitors_per_sector`, `max_keywords_per_brand`): if one is reached nothing is saved and
the draft stays `submitted`. The brand's mentions are then re-checked (docs/relevance.md).

Monitoring starts at approval: a brand without a monitoring project gets "Veille <brand>"
(active, every 6 hours or the plan's minimum, French and Arabic, competitors included, social
sources reconciled), due at once. If the plan has no room for another project the approval
still succeeds, and the screen says so with a link to the monitoring projects
(`DraftOut.monitoring`).

## Proposal shape

```json
{"parent": {"name": "Cevital", "aliases": [{"alias": "سيفيتال", "script": "arabic", "kind": "transliteration"}]},
 "sectors": ["<sector_catalog id>"],
 "products": [{"name": "Elio", "sector_id": "<sector_catalog id>", "aliases": [], "confidence": "high",
               "sources": ["https://…"], "verify": false, "selected": true}],
 "competitors": [ …same… ],
 "context": [{"word": "huile", "selected": true}],
 "exclude": [{"word": "Schwarzenegger", "reason": "Afia, a person", "selected": true}]}
```

`sector_id` in a draft is a reference-list id; it becomes the brand's own sector on approval.

## Limits and metering

`max_brand_assistant_runs_per_day` (drafts started in the last 24 hours): trial and starter 3,
professional and business 5, agency and enterprise 10, unlimited none. Each AI answer is counted
as `assistant_calls` (operator view), never as `ai_calls`; the searches as `search_queries`.
