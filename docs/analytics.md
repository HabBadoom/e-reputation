# Reporting & Analytics module

Status: **P0 to P9 done**. The module is complete. The charts arrive phase by phase (plan below). The working prompt lives in the project notes (`prompt-reporting-analytics.md`).

The goal is a `/analytics` page in 5 tabs, on the level of Meltwater, Talkwalker or Brand24, built only on AynPulse's real data. Every chart point opens the mentions it counts (drill-down).

## Principles

- **Real data only.** Numbers come from the database through the API. Fake data sets exist only in tests. When a piece of data does not exist yet, the chart says so; it never simulates it.
- **Server-side aggregation** (FastAPI, PostgreSQL, RLS). The browser receives aggregates and pages of mentions, never the raw history.
- **One filter layer** (`backend/app/analytics/filters.py`) for charts, drill-downs and exports. A point and its drill-down count exactly the same mentions; this is tested for every dimension.
- **Providers stay invisible.** Channels are what the client recognises: Facebook, Instagram, TikTok, YouTube, LinkedIn, Reddit, Web, RSS. Scanner deliveries count under their network. Drill-down lists go through `client_view`.
- **Honest statistics.** Sample sizes are shown. Below `REPINTEL_REPUTATION_MIN_SAMPLE` (10) analysed mentions, NSS and Presence Score are `null` ("sample too small"). `uncertain` and `unanalysed` are always counted and visible.

## Counting rules

These are shared with the rest of AynPulse (docs/REPUTATION_METHODOLOGY.md):

| Rule | Implementation |
|---|---|
| A story counts once | reposts (`duplicate_of IS NOT NULL`) are excluded |
| Homonyms are excluded | `about_target = 'no'` (human correction first) is excluded |
| Humans before the model | sentiment = `corrected_sentiment` else `sentiment` |
| Time of a mention | `published_at`, else `collected_at`, in the analytics timezone (`REPINTEL_ANALYTICS_TIMEZONE`, default `Africa/Algiers`) |
| Whose mentions | by default the brand and its products (`entity_type` brand, product); competitors only where compared (Competition tab, Share of Voice) |
| Period | `[start, end)`; N-1 = the period of the same length just before |

## Dimensions (breakdown keys = drill-down filters)

| Dimension | Values | SQL source |
|---|---|---|
| `channel` | facebook, instagram, tiktok, youtube, linkedin, reddit, web, rss (social without a known network: `social`) | social methods: `platform`, or `raw.scanner.platform` for Scanner; `connector = rss` → rss; otherwise web |
| `sentiment` | positive, negative, neutral, mixed, uncertain, unanalysed | analysis not `done` → unanalysed |
| `language` | `ar-DZ` (Darija), `ar`, `fr`, `en`, `kab`, `mixed`, `other`, `UNCERTAIN`, `unknown` | analysis language, else heuristic, else the mention's own |
| `content` | post, comment, article | `content_type = comment` → comment; social → post; web → article |
| `entity`, `entity_type` | brand, product or competitor name / type | `mentions.entity_name`, `entity_type` |
| `source` | social account (author id or URL) or web site (domain) | the author on social networks, the domain on the web |
| `day`, `hour`, `weekday` | local date, 0–23, 1 (Monday) … 7 (Sunday) | from the mention's time in the analytics timezone |
| `emotion` | anger, frustration, joy, satisfaction, disappointment, fear, sadness, surprise, trust | `mention_analysis.emotions` (list) |
| `topic` | free topics from the analysis | `mention_analysis.topics` (list) |
| `hashtag`, `emoji` | lower-cased hashtags (any script), emoji pictographs | generated columns (0024) |
| `tag` | tag ids | `mention_tag_links` |
| `wilaya` | `01` … `69` | generated column `mentions.wilayas` (0026, 0027) |
| `zone` | `dz`, `unknown`, `foreign` | `mentions.geo` (0028, `docs/relevance.md`); also a page filter (`zone=`) |
| `word` | words of the title and text, lower-cased, 3+ characters, any script | `filters.WORDS`: the word cloud and its drill-down split the text the same way |
| `intent` | complaint, praise, recommendation, purchase_intent, boycott_intent, support_dissatisfaction, escalation_threat, question, information, comparison | corrected intents, else model intents (list) |

A mention counts once under **each** value of a list dimension (emotion, topic, intent), and the drill-down of a value returns exactly those mentions.

## Formulas (`backend/app/analytics/metrics.py`)

| Metric | Definition |
|---|---|
| Analysed | positive + negative + neutral + mixed (uncertain and unanalysed excluded) |
| **NSS** | (positive − negative) / analysed × 100, bounded to [−100, +100]; `null` below the minimum sample. Reputation index = 50 + NSS / 2 |
| **Change vs N-1** | (current − previous) / previous; `null` when previous = 0 (shown as "new") |
| **Share of Voice** | entity value / sum over the brand and its followed competitors, in %. Largest-remainder rounding: the shares always add up to exactly 100 |
| **Engagement** | reactions (or likes, or Reddit score) + comments (or replies) + shares, as reported by the source. `null` when the source reports none (web articles): unknown is not 0. Views are reach, not engagement |
| **Engagement rate** | engagement / reach; shown only when reach is known (phase 6) |
| **Presence Score (0–100)** | 30 % volume + 30 % engagement + 20 % channel diversity + 20 % NSS. Volume and engagement are relative to the best of the compared entities (no reliable sector average exists for Algeria); diversity = channels used / channels available; NSS mapped from [−100, 100] to [0, 1]. `null` when the NSS is `null`. Weights live in `PRESENCE_WEIGHTS` |
| **Growth contribution** | waterfall: N-1 total → change per channel (largest first) → current total; previous + Σ changes = current |
| **Hourly anomaly** | baseline = mean and standard deviation of the same hour over the previous 7 days; anomalous when value > mean + 2σ **and** ≥ 5 mentions |
| **Granularity** | hourly up to 48 h, daily beyond |

## Data inventory

| Need | Available today | Notes |
|---|---|---|
| Volume, time, channel, content type, entity | yes | every mention |
| Sentiment (with corrections), language/Darija, sarcasm, about-target | yes | `mention_analysis` |
| Emotions (9), intents (10), topics | yes | `mention_analysis` |
| Engagement | social only | `mentions.engagement`: reactions/likes, comments/replies, shares, views depending on the network |
| Views | YouTube, TikTok, some Facebook | `engagement.views` |
| Crises and emerging topics | yes | `crisis_events`, `trend_events` (chart markers) |
| Authors | id and URL only | `author_external_id`, `author_url` |
| Author followers → reach, influencers | partly (P6) | `mentions.author_followers` when the collector reports it: TikTok (`authorMeta.fans`), Instagram profile items (`ownerFollowersCount`). Facebook, YouTube channels and Reddit report none yet |
| Estimated reach | partly (P6) | views when reported, else followers; the KPI shows the share of mentions it covers |
| Mention tags | yes (P6) | `mention_tags`, `mention_tag_links` (RLS); `/tags`, `PUT/DELETE /mentions/{id}/tags/{tag}`; filter `tag=` and dimension `tag` |
| Event annotations | yes (P6) | `analytics_events` (RLS); `/analytics/events`; drawn on the timeline with crises |
| Hashtags, emojis | yes (P6) | generated columns `mentions.hashtags` and `mentions.emojis`, computed by Postgres for every collector and for existing rows; dimensions `hashtag` and `emoji` |
| Geography (wilayas) | yes (P9), wilayas *named in the text* | migration 0026: `wilayas` reference table (69 wilayas: 58 from the 2019 division, plus 59–69 added by migration 0027 after law n° 26-06 of 4 April 2026) and generated column `mentions.wilayas` (`detect_wilayas()`, French, latin and Arabic spellings; ambiguous names need "wilaya de" / "ولاية", including مسعد (a first name) and القنطرة ("the bridge"); "الجزائر" alone is Algeria, not Algiers). Not the author's location. Shown as ranked bars; a choropleth map needs a licensed GeoJSON of the wilayas embedded in the repository |
| Propagation / patient zero | yes (P9) | reposts (`duplicate_of`): the earliest publication of a story is patient zero; comment threads (`parent_mention_id`): most commented posts. Not a drill-down: reposts are excluded from counts by design, so the cards link to the articles themselves |
| X/Twitter, private groups, personal profiles, stories, private messages | not collected | listed as "not covered", never as a filter |

## API contract

Implemented in P1: `GET /api/v1/analytics/executive` and `GET /api/v1/analytics/drilldown` (`backend/app/modules/analytics/explore.py`). The other tabs follow the same parameters.

`executive` returns:
- `period`: start, end, previous_start, previous_end, granularity (`hour` up to 48 h, else `day`), timezone.
- `kpis.volume|engagement|nss|presence|reach`: `{value, previous, change, available, reason, sample, coverage, series}`. `reason` is `sample_too_small`, `choose_brand` (presence with several brands and none selected) or `not_collected_yet` (reach until phase 6). `coverage` is the share of mentions whose source reports engagement. `series` feeds the sparklines.
- `timeline`: zero-filled buckets `{t, volume, engagement}` in the analytics timezone.
- `events`: crises started in the period (chart markers).
- `presence`: value and previous value for the brand, plus `compared` (the brand and its competitors with score, volume, engagement, channels, NSS).
- `sentiment`: counts per sentiment, total, analysed.
- `nss`: value, previous value, samples, minimum sample.
- `growth`: waterfall steps `{key, base, value, delta}`.

`sentiment` (P3) returns:
- `total`, `analysed`, and `others` (mixed, uncertain, unanalysed). Product decision: the charts draw positive, neutral and negative; the other mentions are counted and reported under the charts.
- `by_channel`: positive, neutral, negative and other per channel.
- `timeline`: zero-filled buckets per sentiment.
- `emotions`, `intents`: `{key, count, share}`, where `share` = mentions with that value / analysed mentions.
- `sankey_nodes` and `sankey_links`: channel → topic → sentiment, on the 8 most frequent topics. A mention with several topics flows into each of them; links into mixed or uncertain are not drawn.
- `topics_shown`, `topics_total`.

`competition` (P4) compares the brand with its followed competitors. Products are left out (like for like), and a brand must be resolvable (`reason: choose_brand` otherwise). It returns:
- `entities`: volume, engagement, Share of Voice by volume and by engagement, sentiments, analysed, NSS.
- `timeline`: per bucket, counts and shares per entity.
- `medians`: volume and NSS of the entities that have an NSS; they draw the quadrant lines.
- `topics`: the 8 most frequent topics, with counts and share of each entity's mentions.

A Competition drill-down carries `entity_type=brand&entity_type=competitor`, so it counts the same mentions as the chart.

`crisis` (P5) returns:
- `velocity`: the last 72 whole hours of the period. Each hour carries its count, the mean of the same hour over the 7 previous days, the threshold (mean + 2σ) and whether it is an anomaly (above the threshold and at least 5 mentions).
- `anomalies`: the number of anomalous hours.
- `detractors`: the 15 accounts or sites with the most negative mentions. The source key is the author id or URL on social networks, else `name:<author>` for Scanner deliveries, and the domain on the web; the Scanner's internal host never appears.
- `crises`: crisis events active during the period.

The live feed of negative mentions is the drill-down endpoint itself (`d_sentiment=negative`, sorted by date), refreshed every minute.

`audience` (P7) returns:
- `topics`: the 30 largest, with volume, sentiments and NSS.
- `words`: the top 60, without grammar words of French, English, Arabic or Darija (`app/analytics/stopwords.py`) and without the names and spellings of the organization's brands, products and competitors.
- `hashtags` and `emojis`: the top 10, with average engagement.
- `heatmap`: weekday × hour.
- `sources`: the top 15 accounts or sites, with volume, engagement and NSS.
- `influencers`: who drives the discussion on social networks, ranked by engagement received (reactions, comments, shares, plus comments collected under their posts; Scanner counts included) + their own messages. Followers and rate only when the network gives them. Left out: fewer than 3 messages without any reaction, unnamed or anonymous authors (Facebook group nicknames such as "WarmBlueberry9058" included), and the pages named like the organisation's brands or products.

`geography` (P9) returns the total, the number of mentions naming a wilaya, and per wilaya the count, positive, negative and NSS. `propagation` (P9, `app/modules/analytics/spread.py`) returns up to 10 stories: the first publication, then every relay in order of date (exact copies, and close texts: half of the title's words in common, 4 at least, within 7 days, or a post giving the address of an article of the story, `via`), each with its delay and its comments, reactions and shares; who copied whom is not known and not claimed. A post nobody relayed counts when it was commented or shared. `flows` counts, over all stories, the relays from the medium where stories started to each medium that relayed them, with the median delay. Editions of one site are one publisher; search engines are ignored. It also returns the 10 most commented posts: comments reported by the network or the Scanner, or collected, whichever is higher; posts that do not name the brand are listed for the comments that do. Zone filter: a publication of unknown zone is kept when its story, or a comment under it, is in the chosen zone. The latest 3,000 publications of the period are read.

Specification for the other tabs:

All endpoints require `mentions:read` and are tenant-scoped.

- `GET /api/v1/analytics/{tab}`: aggregates of one tab. Tabs: `executive`, `sentiment`, `competition`, `crisis`, `audience`. Query parameters:
  - `start`, `end` (ISO), or `period` = `24h` | `7d` | `30d` | `90d`;
  - `compare=true` (N-1);
  - `brand_id`, `project_id`;
  - `entity_type[]`, `entity[]`, `channel[]`, `sentiment[]`, `language[]`, `content[]`, `emotion[]`, `topic[]`, `intent[]`.

  Each chart block carries its own sample size and an `available` flag with a reason.
- `GET /api/v1/analytics/drilldown`: the same parameters plus the point's filter (`d_channel`, `d_sentiment`, `d_language`, `d_content`, `d_emotion`, `d_topic`, `d_intent`, `d_entity`, `d_entity_type`, `d_source`, `d_day`, `d_hour`, `d_weekday`), `sort=recent|engagement`, `limit`, `offset`. It returns `{total, items}`, the items being mentions as `client_view` shows them.
- `GET /api/v1/analytics/{tab}.csv` and `/drilldown.csv`: UTF-8 with BOM, configurable separator (P8).

## Chart → drill-down filter

Each chart has a pure `toDrilldown(params)` (frontend, tested) that produces the filter below; the global filters always apply too.

| # | Chart | Filter produced by a click |
|---|---|---|
| 1 | Mentions and engagement over time | `day` (or `day` + `hour` in hourly mode) |
| 3 | Sentiment donut | `sentiment` |
| 5 | Growth contribution | `channel` |
| 6 | Sentiment by channel | `channel` + `sentiment` |
| 7 | Sentiment over time | `day` + `sentiment` |
| 8 | Emotions | `emotion` |
| 9 | Intents | `intent` |
| 10 | Sankey channel → topic → sentiment | node: `channel` / `topic` / `sentiment`; link: both ends |
| 11 | Share of Voice | `entity` |
| 12 | Share of Voice over time | `entity` + `day` |
| 13 | Positioning matrix | `entity` |
| 14 | Sentiment by competitor | `entity` + `sentiment` |
| 15 | Topics compared | `entity` + `topic` |
| 16 | Hourly velocity and anomalies | `day` + `hour` |
| 17 | Detractors | `source` + `sentiment = negative` |
| 20 | Topic treemap | `topic` |
| 23 | Day × hour heatmap | `weekday` + `hour` |
| 24 | Top sources and media | `source` |

## Frontend (P2)

- `src/lib/echarts.ts` is the only ECharts import. It registers only the charts and components in use (tree-shaken `echarts/core`) and holds the AynPulse theme (semantic sentiment colours, categorical palette, dark tooltip).
- `src/components/analytics/`:
  - `EChart`: loaded on demand, never on the server; resize; aria; reduced motion; PNG export.
  - `ChartCard`: methodology "?", menu with PNG, raw data table and CSV, full screen.
  - `KpiCard`: change shown as arrow plus signed text, sparkline, reason when a value is missing.
  - `FilterBar`: sticky; period presets or custom days; N-1; brand; channels, sentiment, languages, content; chips; reset.
  - `DrilldownDrawer`: chips of the point's filter, total, paginated list, sort, sentiment correction; Escape, focus trap, focus restored.
  - `ExecutiveTab`: charts #1 to #5 and the 5 KPIs.
- `src/lib/analytics/`: `filters.ts` (URL ⇄ state ⇄ API query), `drilldown.ts` (one pure `…Drill` function per chart), `format.ts` (Intl, CSV with BOM). Covered by Vitest (`npm test`, run in CI).
- Sharing (P8, `backend/app/modules/analytics/share.py`):
  - `GET /analytics/export.csv?tab=…&sep=;|,|tab` exports every block of a tab with the page filters (UTF-8 with BOM, spreadsheet formulas neutralised).
  - `GET /analytics/insights` returns rule-based findings: anomalies, changes of 30 % or more on a base of at least 10, NSS moves of 10 points or more, the channel bringing the largest change, a channel with at least 40 % negative mentions, boycott or escalation intents, complaints, emerging topics, the dominant emotion. Each comes with its drill-down. They are computed from the same aggregates as the charts, with no AI call: free, instant and checkable. The AI agent can later rephrase them.
  - `/analytics/views` stores saved views (named page filters shared in the organization, at most 50). A view can be e-mailed weekly (last 7 days) or monthly (last 30 days) to members, by the daily maintenance: key figures and a link to the view.
  - `/print/analytics` is the printable report with the AynPulse identity (`ReportHeader`: navy band, logo, volt line): the client's organization, the period, the tabs one per page, without buttons. It opens the print dialog once the charts are drawn ("Save as PDF"). It uses the browser rather than a server PDF engine, so the charts stay the same as on screen.
- The previous `/analytics/overview` page is removed. Its contents now live in the tabs: entities in Competition, crises and emerging topics in Crisis & real time.
- The filter state is the URL (`/analytics?tab=…&period=…&channel=…`), so a view can be shared as a link. The previous analytics page stays at `/analytics/overview` until its content has moved into the tabs.

## Phases

| Phase | Content | Status |
|---|---|---|
| P0 | Framing: this document, `metrics.py`, `filters.py`, tests | done |
| P1 | API of tab 1 and drill-down | done |
| P2 | Frontend foundations (ECharts, URL filters, cards, drawer) and tab 1 | done |
| P3 | Tab 2: sentiment, emotions, intents | done |
| P4 | Tab 3: competition | done |
| P5 | Tab 4: crisis and real time | done |
| P6 | Data enrichment: followers and reach, hashtags and emojis, tags, events | done |
| P7 | Tab 5: influence, topics, audience | done |
| P8 | Exports, saved views, scheduled sending, findings, accessibility and performance pass | done |
| P9 | Propagation, geography | done |

How to plug another data source later (for example OpenSearch): keep `filters.py` as the single definition of filters and dimensions, and implement the same `count`, `breakdown` and `mention_ids` signatures on the new store.


## Tab "Revue de presse" (0.26.0)

`GET /api/v1/analytics/press` (same filters as the other tabs, plus `sort=recent|engagement`,
`limit`, `offset`): web articles and social-network posts of the period (`content` article or
post, never comments; a `content` filter on the page narrows it), set-aside mentions excluded.
Returns the number of articles and of posts, the sentiment counts, the 10 sources that published
most and a page of mentions (as the drill-down). The screen groups them by day when sorted by
date; the printed report includes the first 100; the CSV export (`tab=press`) the first 200.

## Tab "Insights" (0.28.0, strategic since 0.28.1)
Since 0.28.1 the tab is written for a board, a CEO, a CMO or a CCO: `strategic()` sends the AI a
sample of the mentions themselves (up to 120: the 30 most engaging, the 35 latest negative, the
20 latest positive, the 15 latest, 6 per main topic; competitors included; excerpts of 300
characters, scanner titles left out) with the breakdowns and the quantitative signals below.
It returns at most five insights: headline, category (product, price, distribution,
customer_service, communication, competition, reputation, employer, crisis), tone (risk,
opportunity, watch → info), what people say and why, business implication, recommended action,
the sample mentions that support it, the topics it is about. Checks: fewer than two real
supporting mentions → dropped; topics unknown to the period → ignored; the mention count, the
share and the drill-down come from the database (`af.count` on the topics), the excerpts shown
are the mentions' own text (3 at most). Cached by a hash of everything sent (prompt
`insights-v2`, `REPINTEL_INSIGHTS_MODEL`, default the agent model), 40 generations a day per
organization. Without AI the response has `mode = "signals"` and the tab shows the signals
below.

### Quantitative signals
`GET /analytics/top-insights?<page filters>&lang=fr|en|ar` (`app/modules/analytics/insights.py`),
the second tab. The five most important signals of the period, with the page's filters,
compared with the previous period of the same length:

| Kind | When |
|---|---|
| `volume_up` / `volume_down` | ≥ 10 mentions before and a change of ≥ 25 % |
| `nss_up` / `nss_down` | both NSS defined (`min_sample`), change ≥ 8 points |
| `topic_rising` | ≥ 5 mentions, +3 and +50 % (or new); tone from its negative / positive share |
| `topic_negative` / `topic_positive` | ≥ 5 negative (≥ 40 %) / ≥ 5 positive (≥ 60 %) |
| `threats` | ≥ 2 boycott or escalation intents |
| `complaints`, `purchase`, `recommendations` | ≥ 5 mentions with that intent |
| `channel_negative` | ≥ 10 analysed on a channel, ≥ 40 % negative |
| `sov_up` / `sov_down` | brand vs followed competitors, ≥ 5 points |
| `competitor_rising` / `competitor_better` | a competitor +50 % (≥ +5) / NSS ≥ 15 points above |
| `viral` | the post or article with the most engagement, ≥ 100 and ≥ 5× the median |

Impact = mentions concerned × (1 + size of the change, at most 3), × 1.2 for a risk; the five
largest are kept, at most two of a family and one per topic, channel or competitor; the score
is shown out of 100 (relative to twice the period's mentions). Each insight carries its
drill-down (`drill`, or the post's `url`).

Sentences: one AI call writes them from the numbers only (system prompt: no invented number,
cause or name, no provider); cached in `analytics_insight_texts` (migration 0045) by a hash of
the numbers, the brand and the language for 24 h, so the same numbers never cost a second call.
Counted in the plan's monthly AI calls (`ai_calls`, prompt `insights-v1`), at most 60
generations a day per organization. Without AI (not configured, not authorised, budget used,
daily cap, error) the interface writes the sentence from its template (`an.insight.<kind>`),
with the same numbers; the client is never told why. CSV export and the printed report include
the tab.

## PDF report (0.29.0)
Reports → "Rapport Analytics (PDF)": `POST /reports {"kind": "analytics", "format": "pdf",
"locale", "query": "<Analytics filters as in the page address>", "sections": [tabs] | null}`
(null = every tab). Only the filter parameters are kept from `query` (`clean_query`); the brand
must belong to the organization; the report's period is computed from `period` / `start` /
`end`. The `report.generate` job (`app/reports/analytics_pdf.py`) opens
`{REPINTEL_REPORT_WEB_URL}/print/analytics?<query>&sections=…&server=1` in Chromium with a
session made for it (refresh-token family "AynPulse report (PDF)", 10 minutes, revoked after)
and a read-only access token, waits for `data-report-ready="1"` (every query settled, then 2.5 s
for the charts), and prints A4 with page numbers. Counted in `reports_generated`.

## Crisis & real time: found on the period (0.29.2)
`GET /analytics/crisis` also returns `themes` and `detected`, computed on the period shown with
the page's filters (`app/modules/analytics/watch.py`), because the background detector only
tests "today": subjects = topics (merged spellings), products, the 40 most frequent words (stop
words and the brands' names removed). Theme: ≥ 5 mentions and new (when the previous period has
data), +50 % and +3, or under fire (≥ 5 negative, ≥ 50 %). Crisis "sustained": ≥ 10 negative,
≥ 50 % negative, ≥ 15 % of the period's negative mentions; severity CRITICAL (≥ 50 negative and
≥ 10 sources, or ≥ 5 threats), HIGH (≥ 25, ≥ 5 sources or ≥ 2 threats), else MEDIUM. Crisis
"spike": `assess_crisis` on each day against the 28 days before, consecutive days merged.
Subjects whose mentions overlap by 60 % or more with one already listed are dropped (product,
then topic, then word wins).

## One-page reports (0.30.0: Marketing, 0.31.0: Sales)
Reports → "Rapports d'insights": `POST /reports {"kind": "analytics", "format": "pdf",
"template": "marketing", "query": "period=30d|90d|custom&start&end&brand=…&zone…"}`. Brand
required; 24 h / 7 days, sections or more than 366 days → 422. The period is frozen at the
request: whole days ending yesterday in `analytics_timezone`, stored as
`period=custom&start=…&end=…`; zone absent = Algeria, `zone=all` = every zone.

`report.generate` builds the data first, in a session of its own, before the row is marked
running (`app/reports/one_page.py::build`): KPIs from `explore.executive` (mentions, net
sentiment, engagement, estimated reach) and the share of voice from `explore.competition_tab`
(F1–F5), the period-on-period change only when the brand's first collected mention is older
than the previous period ("historique insuffisant" otherwise); visuals (timeline, sentiment,
channels, share of voice); `insights.signals` / `rank`; `watch.scan` themes and crises; under
`reputation_min_sample` analysed mentions: no score, no AI ("échantillon insuffisant").
Otherwise one AI call (prompt `onepage-marketing-v2`, common base + Marketing block, `facts`
F1…, signals, emerging themes, crises and `insights.sample`), cached 24 h by its data, within
the plan's AI calls and 20 a day. Checks (`check_answer`): limits cut at a sentence (or between
words), evidence must exist (one fact or two sample mentions), any number must be one of the
facts (value, previous, change %), of a brand or competitor name, or of the period's dates;
otherwise the element is dropped. Cited mentions are stored as ids; `GET /reports/{id}/one-page`
returns the frozen data and the mentions' own text with links, e-mails, @accounts, phone
numbers and the author's handle masked. Without AI the page shows the ranked signals.

Rendering: `/print/one-page?report=…&server=1` printed at 1080 × 1920 px, no margin (named CSS
page `onepage`), exactly one page: while it overflows, the last items of the lists are dropped
(weak signals, opportunities, risks, insights, then recommendations down to 3). In the app,
`/reports/{id}` shows the same page; every KPI and bar opens its mentions (same days and
filters).

**Sales** (`"template": "sales"`, prompt `onepage-sales-v3`, common base + Sales block):
F1 demand signals (`af.count` with `Drilldown(demands=KEYS)`), F2 purchase intents
(`intent=purchase_intent`), F3 frictions (`complaint`, `support_dissatisfaction`,
`boycott_intent`, drill `d_intent` several times), F4 products' net sentiment (entity type
`product`; "aucun produit suivi" when none), F5 share of voice; changes under the same history
rule. Panels (`visuals.panels`): demand by type, products mentioned, top 5 wilayas cited
(`explore.geography`: the place written about, not the author's), brand vs competitors with
their net sentiment. Facts add each panel's values and the competitors' frictions. The AI
sample is taken first among mentions with a sales intent (purchase, question, comparison,
frictions; brand and competitors), the plain sample if fewer than 5. Extra list `objections`
(≤ 3): each must cite a sample mention (`quote_id`) whose anonymised text is shown, else it is
dropped. Recommendation areas: network, price, pitch, service, product. Footer: demand
expressed online, unrelated to actual sales. Figures in fact labels (e.g. a product "5L") are
allowed numbers.

## Dimension `demand` (0.30.2, one-page Sales)
`app/analytics/demand.py`, read like `WORDS` (no column): `purchase` (intent purchase_intent)
and `comparison` (intent comparison) on every mention; `price`, `availability`,
`point_of_sale`, `delivery`, `promotion` from a lexicon (French, Arabic, Darija, Arabizi,
validated on 2026-12-19) on **comments only**. The text is lower-cased, accents and Arabic
letter variants folded, harakat and tatweel dropped; a term matches between non-letters.
`filters.DEMAND`, breakdown `demand`, drill-down `d_demand`. `scripts/demand-check.sh` times
the 90-day breakdown per brand and prints 100 detected comments for the precision check
(≥ 80 % right).
