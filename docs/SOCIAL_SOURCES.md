# Social sources (0.11)

Public social-network content is collected per **monitoring project** (which gives the brand,
its products, competitors and exclusion terms) from two providers:

| Provider | Access | Sources |
|---|---|---|
| **Apify** (third-party provider) | Actors run **logged out**: no account, no cookies, public content only | Facebook Pages, public Facebook groups (+ comments), TikTok accounts / hashtags / searches, LinkedIn company pages, Reddit communities / searches |
| **YouTube Data API v3** (official) | API key | Channels (uploads), keyword searches (region DZ), comment threads with replies |

**Decision record.** The product owner chose Apify on 2026-11-25 to reach public Facebook Pages
and groups, which no official API exposes. The platforms' terms prohibit automated collection,
and authors' and commenters' names are personal data under Law 18-07. Both connectors
(`apify`, `youtube`) are created as `pending_legal_review`: **blocked in production** until a
platform administrator records the legal review in the admin console. This deviates from the
Phase 2/3 brief's rule against scraping that breaches platform terms; it is the owner's choice.

## How a sync works

1. The scheduler (`schedule_social_syncs`) enqueues `social.sync` for enabled sources of
   active projects whose `next_sync_at` is due (active subscriptions only). "Collect now"
   enqueues a manual sync (6 per hour per source).
2. Checks, in order: source enabled → project active → subscription active → connector allowed
   (compliance record) → provider configured → **monthly budget** for the platform. A refused
   sync is recorded as `skipped` with its reason.
3. **Apify**: the actor is started with `maxItems` (results billed) and `maxTotalChargeUsd`
   (`REPINTEL_APIFY_MAX_RUN_USD`); `social.poll` checks the run every
   `REPINTEL_APIFY_POLL_SECONDS` and reads its dataset when it ends (a run still going after
   `REPINTEL_APIFY_MAX_WAIT_MINUTES` is aborted and its partial results kept). After the first
   sync, the date filter starts from the newest post already collected.
4. **YouTube**: synchronous; each call's quota units are recorded before the call and the sync
   stops cleanly when the platform's daily quota (`REPINTEL_YOUTUBE_DAILY_QUOTA_UNITS`, reset at
   midnight Pacific time, shared by all organisations) would be exceeded.
5. Items become mentions (`collection_method` `third_party_provider` / `platform_api`,
   verification `provider_record` / `platform_api_record`) and are analysed by the NLP pipeline.

### Attribution

- `match_mode = terms` (default; groups, third-party pages, searches): a post is kept only when
  it names a tracked name of the project (brand, product, competitor — in that priority) and no
  exclusion term. Its comments are kept with it. Under a post that is not kept, a comment is kept
  only if it names a tracked name itself (stored without parent).
- `match_mode = brand` (the brand's own page or channel): every post is kept for the brand.

### Comments

- Facebook: a second run of the comments actor, on kept posts at least
  `12 hours` old (comments have accumulated), up to `REPINTEL_APIFY_COMMENTS_PER_POST` (30) per
  post, `REPINTEL_APIFY_COMMENT_POSTS_PER_SYNC` (20) posts per sync, **once per post**. Group
  results also include the actor's "top comments" at no extra cost.
- YouTube: up to `REPINTEL_YOUTUBE_COMMENTS_PER_VIDEO` most recent threads per video, with the
  replies YouTube includes; once per video. Channels that disable comments are skipped.
- TikTok, LinkedIn, Reddit: posts/videos only in this version.

### Idempotency and duplicates

- An item is stored once per brand (`platform` + `external_id`, unique). Seen again, only its
  counts (`engagement`) and `last_seen_at` / `seen_count` change.
- **Scanner**: when the same Facebook post (same address) or comment (same post, same text) was
  already received from a Scanner capture, the new mention is marked `duplicate_of` it and is
  counted once (and vice versa for Scanner's own dedup). Different address formats for the same
  post (share links) are not matched.
- Long identical texts (≥ 40 characters) are marked as reposts, as for web mentions.

## Budgets (plan entitlements)

| Entitlement | Trial / tiers (test) | Usage metric |
|---|---|---|
| `max_facebook_posts_per_month` | 3,000 | `facebook_posts` |
| `max_facebook_comments_per_month` | 10,000 | `facebook_comments` |
| `max_tiktok_results_per_month` | 2,000 | `tiktok_results` |
| `max_reddit_results_per_month` | 1,000 | `reddit_results` |
| `max_linkedin_results_per_month` | 500 | `linkedin_results` |
| `max_youtube_results_per_month` | unlimited (metered) | `youtube_results` (+ `youtube_units`) |

Usage counts **results returned by the provider** (what Apify bills), not mentions kept.
Scheduled runs request at most their share: what is left of the monthly cap ÷ runs left this
month ÷ sources of that platform; a manual run may use up to the per-run maximum. The monthly
mention quota (`max_mentions_per_month`) still applies to what is stored.

**Cost.** Apify prices per actor change; at the time of writing, Apify-maintained Facebook
posts/groups actors cost about $4–5 per 1,000 posts on the Starter plan, comments about $1.40–2.50
per 1,000, TikTok about $1.70, Reddit about $2.50, LinkedIn (harvestapi) about $1.50–2 per 1,000.
At the trial caps that is roughly $35–50 per organisation per month if every cap is used. Each
sync records the cost reported by Apify (`provider_cost_usd`). **Set a monthly spending limit
in the Apify console** as the final safeguard.

## Actors (configuration, not code)

`REPINTEL_APIFY_ACTORS` maps a source kind to an actor (`user~actor`):

| Key | Default |
|---|---|
| `facebook_page` | `apify~facebook-posts-scraper` |
| `facebook_group` | `apify~facebook-groups-scraper` |
| `facebook_comments` | `apify~facebook-comments-scraper` |
| `tiktok` | `clockworks~tiktok-scraper` |
| `reddit` | `apify~reddit-scraper` |
| `linkedin_company` | `harvestapi~linkedin-company-posts` (no Apify-maintained actor works without cookies) |

Adapters (`app/connectors/apify.py`) read the documented output fields and their known
alternatives. An actor can change its format at any time: every sync records
`items_unreadable`, and a sync where most items could not be read is `partial` with category
`parse`. Replacing an actor with one whose input differs needs an adapter change.

**Not verified live.** The adapters were written from the actors' published documentation and
tested against fake servers; they have not yet run against Apify with a real token. The first
syncs after configuration should be watched (Social sources → History).

## Data and limits

- Stored per mention: text (original, never rewritten), permalink, publication time (when the
  provider gives it — never guessed), author display name, author profile link and id,
  interaction counts as returned (interactions, not unique people), page/group/channel name,
  provider run ids.
- Not collected: private groups, content behind login, private messages, profile enrichment,
  followers lists.
- No keyword search on Facebook (pages and groups must be listed).
- Retention: plan retention applies (daily purge); connector policy retention 365 days.

## Autonomous monitoring (0.12)

The client only enters names; the platform decides where to look in Algeria and its agents
manage the sources (product-owner decisions 2026-12-02 and 2026-12-03). Clients see the
coverage of their projects, never sources, candidates or providers.

- **Automatic searches** (`app/social/auto.py::reconcile`): the first
  `REPINTEL_AUTO_SOCIAL_BRAND_TERMS` (3) terms of the brand and, when the project includes
  competitors, up to `REPINTEL_AUTO_SOCIAL_COMPETITORS` (3) competitor names become
  `youtube_search` (region DZ), `tiktok_search`, `tiktok_hashtag` and `instagram_hashtag` (when
  the term is one word once spaces are removed). Created only when the provider is configured
  (YouTube key; Apify token with the actor). Recomputed at project creation, when
  `include_competitors` or the platform setting `auto_social` changes, and at every monitoring
  run. Sources whose term disappeared are disabled (`sync_state.auto_disabled`) and re-enabled if
  the term comes back; a source an agent disables stays disabled; a deleted one is remembered in
  `auto_excluded` and never recreated. They share the monthly caps like any source.
- **Discovery** (`discover`): Facebook and Instagram have no keyword search we may use, so
  Google (Serper, `gl=dz`, up to 2 interface languages) is asked
  `site:facebook.com/groups "<term>"`, `site:instagram.com "<term>"` and
  `site:facebook.com "<term>"`, `site:tiktok.com "<term>"` and `site:youtube.com "<term>"`
  (every term in the first language first, at most `REPINTEL_FACEBOOK_DISCOVERY_QUERIES` = 20
  queries). TikTok accounts (`/@name`) and YouTube channels (`/@name`, `/channel/UC…`) found
  this way wait in the agents' queue like Pages and Instagram accounts (0.27.1). A free Serper account refuses `site:`
  ("Query pattern not allowed for free accounts"): discovery then asks plain words
  (`<term> groupe facebook`, `<term> instagram`, `<term> page facebook`, `<term> tiktok`,
  `<term> youtube`) and keeps only the
  Facebook / Instagram links, for 12 hours without trying `site:` again. When no query answers,
  the next attempt is the next day, not a week later. The refusal is shown on the Serper card of
  the console (table `connector_health`, never to clients). Result links are reduced to the Page,
  group or account address (`facebook_candidate`, `instagram_candidate`: posts, reels, tags,
  `watch`, `profile.php`… and other hosts are rejected) and stored as `source_suggestions` with
  title, snippet, terms and hits. Runs every `REPINTEL_FACEBOOK_DISCOVERY_DAYS` (7) after the web
  collection, or on demand from the console (3 per day). Modes (platform setting per project):
  `auto` (default: public **groups** followed automatically, at most
  `REPINTEL_FACEBOOK_DISCOVERY_AUTO_MAX` = 3 per search), `suggest` (everything to the agents),
  `off`. **Facebook Pages and Instagram accounts are never followed automatically**: their
  address looks like a personal profile's, and personal profiles are never followed. They wait
  in the agents' queue (console → Sources sociales). Google only indexes part of these networks:
  discovery finds what is indexed, not everything.
- **Coverage**: the client sees, per network, whether AynPulse covers it and how many mentions
  arrived in 30 days, whatever collected them (Apify, YouTube API, Scanner, web search); agents
  see providers, automatic sources, candidates and the Scanner share.
- **One search**: Scanner deliveries are shown to clients as posts of their network
  (`app/modules/mentions/present.py`): no Scanner wording, agent or collection ids, or internal
  links.
- **Setup assistant** (`POST /onboarding/variants`): spelling suggestions (rules, then the AI
  if configured and authorised — strict schema, the name is passed as data, output filtered:
  2–60 characters, no links or markup, script label consistent with the characters, at most 12).
  Suggestions only: nothing is saved until the client checks them.

## Instagram (0.12, migration 0022)

- Actors (configuration): `instagram_hashtag` → `apify~instagram-hashtag-scraper`
  (`{hashtags, resultsType: posts, resultsLimit}`), `instagram` → `apify~instagram-scraper`
  (`{directUrls: [account], resultsType: posts, resultsLimit, onlyPostsNewerThan}`),
  `instagram_comments` → `apify~instagram-comment-scraper` (`{directUrls: [posts],
  resultsLimit, includeNestedComments: false}`). Logged out: public accounts and hashtags only,
  comments visible to logged-out visitors only, no stories, no private accounts.
- Posts keep the latest comments the actor returns (`latestComments`); posts with comments get
  one comments run once they are 12 h old (as Facebook). Hidden like counts (`-1`) are dropped,
  never invented.
- Monthly caps: `max_instagram_posts_per_month` (trial 2,000) and
  `max_instagram_comments_per_month` (trial 5,000); about 2.3 $ per 1,000 results on Apify's
  Starter plan (pricing pages, 2026-12-03).
- **Not verified live**: adapters follow the actors' published input schemas and sample outputs
  and are tested against fake servers. The comment actor's field naming the post is not
  documented; comments are linked through `postUrl` / `inputUrl` when present.

## API

See API_DOCUMENTATION: `/admin/tenants/{tid}/social-sources…` (platform agents),
`/admin/social/suggestions`, `/admin/tenants/{tid}/suggestions/{sid}/accept|dismiss`,
`/admin/tenants/{tid}/monitoring-projects/{pid}/automation|coverage|discover`; for clients
`/monitoring-projects/{id}/coverage` and `/onboarding/variants`.


## Websites found by the web search (0.27.1)
Every collection registers the website of each mention the web search finds (`sources.kind =
'website'`, `discovered_via = 'search'`, `SourceRegistry`), so the list of the client's websites
grows by itself. These websites are listed in the console (organisation → Sources sociales →
"Sites web trouvés automatiquement", `GET /admin/tenants/{id}/websites`) and never in the
client's Sources page. When the client adds one of them himself, the existing source becomes his
(`discovered_via = 'manual'`).
