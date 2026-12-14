# Relevance and zone of mentions

Code: `backend/app/collection/relevance.py` (migration 0028). Deterministic, no AI call: it keeps
working when the AI budget is used up, and runs before the AI analysis, so mentions set aside
cost no AI call.

## Zone (`mentions.geo`)

| Value | When |
|---|---|
| `dz` | at least one Algerian sign: a `.dz` site or a known Algerian title (TSA, El Watan, Echorouk…), a site whose name says *algerie/dz*, a source registered as Algerian, "Algérie / algérien / الجزائر / جزائري", a wilaya named (0026/0027), a price in DA / دج / dinars, +213, Darija words (one in Arabic letters, or two in Latin letters) |
| `foreign` | no Algerian sign and a foreign one: a foreign country-code site (`.fr`, `.ma`, `.co.uk`…), a source registered in another country, another country or foreign city named (Maroc, Tunisie, Ghana, Rwanda, Paris…), or a language not used in Algeria: a Latin-letter text of 8 words or more with almost no French (under 5 % French little words) and no Darija (English, Kinyarwanda, Twi…) |
| `unknown` | neither (most social posts and comments) |

An Algerian sign always wins ("Match Algérie – Maroc" is `dz`). "المغرب" alone is not counted
as Morocco (it is also the evening prayer).

## Relevance (`mentions.relevance`)

`ok`, or why the mention is set aside, in this order:

1. `excluded_word`: one of the brand's exclusion words is in the text.
2. `term_not_found`: a search result whose page did not show the brand (snippet only, page not
   found, unavailable or blocked) and whose title and snippet do not contain the brand's name
   (or an alias, product or competitor name of the catalog) either. Search engines also return near
   spellings: "La Belle" for "LaBelle".
3. `no_context`: the brand has context words, none is in the text or was seen on the full
   page at collection (`raw.context_found`), and the zone is not `dz`. In an Algerian text the
   name is enough (a Cevital video about glass or hiring names no "huile" and is still Cevital). Fixes brand names that are also first names or
   common words ("Afia"). Competitors use the brand's context words (they describe the sector)
   unless they have their own.
4. `foreign`: the brand watches Algeria only (`brands.country_only`, default on, brand country
   DZ) and the zone is `foreign`.

Not checked (always `ok`, zone still computed): Scanner deliveries, comments (they answer a
post that named the brand), mentions from the brand's own pages and accounts, pages waiting
for the browser (checked again once rendered).

## Human decisions win

"Not the brand" (`corrected_about_target = no`) hides a mention; "Restore" (`yes`) brings a
set-aside one back and queues its AI analysis. The AI's own "not about the target" stays as
before: listed with its label, left out of analytics.

## Where it applies

- Mentions page: "Kept mentions" (default), "Set aside", "All"; zone filter; reason badge.
- Analytics, dashboards, alerts, reports, agents: set-aside mentions are not counted
  (`filters.VISIBLE`). Analytics has a "Zone" filter and a `zone` dimension / drill-down.
- Re-checked: when a mention is analysed for the first time, after a browser render, and for
  the whole brand (`relevance.assess` job) when its names, aliases, products, competitors,
  keywords or zone setting change. Migration 0028 queues one job per brand.


## Social searches narrowed for noisy names (0.26.1)

Automatic social sources search each brand term and competitor name (app/social/auto.py). A
name whose social mentions of the last 30 days are mostly set aside (at least 10, 60 % or more
not `ok`: a common word such as "Burn", a first name such as "Afia") is searched as
"<name> Algérie" from the next monitoring run (no hashtag source for it); the old source is
disabled. When both apply, "foreign" is now the reason shown before "no_context".


## Comments follow their post (0.26.4)

A comment or reply whose post is set aside (by a rule or a person) gets `parent`; restoring
the post (or marking it "not the brand") re-checks its comments at once. Comments are no
longer fetched for posts that are set aside (YouTube and Apify comment queues), which also
saves the social quotas. Migration 0037 re-checks all mentions.
