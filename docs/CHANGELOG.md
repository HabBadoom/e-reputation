# Changelog

## Unreleased — PDF reports with the AynPulse identity

Migration 0054: re-checks the zone of every brand's mentions in the background (no schema change).

### Removed
- "Limites des données" and "Méthodologie" in the daily to custom reports (PDF, HTML, Excel, CSV), and the recommendations that only spoke of the collection. The methodology stays in docs/REPUTATION_METHODOLOGY.md.

### Changed
- Analytics → Crisis: "Propagation des sujets" shows the whole chain of a story, one story at a time: first publication, relays by time step (exact copies and close texts, articles and posts), comments, reactions and shares of each.
- "Publications les plus commentées" counts the comments the network or the Scanner reports; it only counted comments collected one by one and was often empty. Internal Scanner addresses are never sent.
- Both keep the posts whose text names no country when the story they relay, or a comment under them, is Algerian; the default zone filter used to drop them.
- Analytics → Crisis: new card "D'un média à l'autre" (where stories start, which media relay them), and the chain of a story can be read by medium or by date. A post that shares the link of an article is attached to it, and the article's site is named.
- Country editions of a site ("kw.opensooq.com") are foreign even when their menu lists Algeria; they are one publisher, not relays of each other; search engines are not relays.
- A post read several times by the Scanner is listed once in "Publications les plus commentées"; "facebook.com" is no longer shown as an author.
- In both spread cards, a video or post found by a web search counts for its network (YouTube, Facebook…), not for the press. Switching between "by medium" and "by date" no longer leaves the previous lines on the drawing.
- That rule now holds everywhere (`app/collection/networks.py`): channel filter and charts, posts and articles, authors, press review, reports, mention list. Past periods included, no data changed; totals are the same.
- Word cloud, "Tendances": when collection does not cover the previous period yet, the days collected are cut in two halves and compared (two days at least) instead of showing nothing; the dates compared are written under the cloud. A word also rises when its share of the mentions grows.
- Mentions without a publication date show the day they were found ("repérée le …") instead of "Date de publication inconnue"; the details give both dates when known.
- Clients are no longer told that an analysis was corrected (label, API, export): they see the result only. The label stays in the console.
- Console: new page **Mentions des clients** (`nlp:manage`). The AynPulse team corrects an analysis, sets a mention aside or restores it, and manages tags for any client without being a member of its organisation; every change is audited.
- These actions left the client space, for everyone, and the API no longer offers them there (`/mentions/{id}/analysis`, `/mentions/analyze`, writing `/tags`).
- Mentions set aside are invisible to clients: no list, count or reason, and the API neither lists, opens nor exports them. Mentions the AI judged not about the brand, already out of the figures, left the client's list too; the team finds them under "Écartées" in the console.
- The mention panel shows the author's name, not the network's internal identifier.
- Analytics → Influence & topics: "Influenceurs" becomes "Qui anime la discussion", a ranking of the people and pages whose messages get the most reactions. It was empty on Facebook and YouTube, which give no follower count.
- Client space in plain words (French, Arabic, English): webhooks are presented as a way to connect a CRM or another tool, chart help says what the chart shows in one or two sentences, and no formula, provider, error code, collection method or server setting is shown any more. Alert e-mails use the same words.
- Removed from the client space: the webhook signature section (kept in `docs/API_DOCUMENTATION.md`), the verification and collection badges, filter and details of mentions, the "Verified on page" dashboard card, and raw errors of sources. "Analyse pending mentions" is for the AynPulse team only. `mentions.csv` loses its `published_at_source`, `method`, `verification` and `agreement` columns.

### Fixed
- Choosing the only sector of a brand (or all of them) in Reports or Analytics no longer drops the mentions of the brand itself. With one sector out of several, one-page reports compare its products with the competitors instead of "aucun concurrent suivi", and say so in the header.
- One-page sentences slightly over their length are no longer cut.
- One-page reports no longer show internal evidence codes ("[F12]"). They also had whole insights, summaries and recommendations dropped, the code being taken for an invented figure. Prompts `onepage-marketing-v2` and `onepage-sales-v3`.
- Arabic quotes are no longer slanted.
- When the page was too long, One-Page PDFs could lose all their risks and then say "nothing to report" under a page listing risks. At least one risk and one opportunity now stay, and an empty block is hidden.
- When the AI provider refuses calls (too many in a minute, or no credit left), mentions wait and are analysed later instead of being left aside for good, and one-page reports wait up to 2.5 minutes before going without AI. The two causes are told apart in the logs and by `scripts/ai-status.sh`, which makes one tiny test call. Clients no longer see the provider's error on a mention.

### Added
- One-page reports without AI: a "Recommandations" block, one fixed recommendation per signal, the risks first. The signals are titled "Insights".
- The analysis of mentions leaves 2 % of the monthly AI calls (50 at most) for the reports and insights, so that a month of heavy collection no longer leaves the reports without AI. `scripts/ai-status.sh` and the log line `ai_text_skipped` tell operators why an AI text is missing.
- With a history too short to compare, one-page reports state levels ("79 % of the conversation") instead of changes against an incomplete period.

### Changed
- The three families of PDF reports (Analytics, One-Page Marketing and Sales, daily to custom reports) share one design: navy band with the AynPulse logo, volt line, Space Grotesk and IBM Plex, colours of the interface. Analytics and the daily to custom reports carry the logo and the page number at the foot of every page. The Analytics report is no longer white label; the client's name stays in the header.
- `backend/app/reports/identity.py` holds the logo (outlines), the embedded fonts and the footer; nothing is fetched when printing.

### Fixed
- Crisis severity is translated in the reports, which no longer mention an internal documentation file.

## Unreleased — Client / administration separation, sprint 7: final tests and hardening

No migration.

### Removed
- "Couverture" in the client space: menu, page, button on the projects and its API route. `/coverage` leads to `/monitoring`; the console keeps the coverage of each client. The set-up assistant now ends on "Surveillance".

### Security
- Chart tooltips wrote names read on the internet (authors, hashtags, topics) as HTML: a crafted name could have run a script in the browser of a person hovering the chart. Every tooltip is now escaped.
- Partial Content-Security-Policy on the client space, the console and the Scanner; patched `postcss` inside Next.js.

### Fixed
- "Noms suivis" on the brand sheet and in the brand assistant always read 0 since sprint 5.
- Alerts on phones: the buttons no longer squeeze the text; alert counter readable in dark theme.
- Word cloud and Scanner colours readable in both themes; sector field named for screen readers; printable analytics no longer redraws because of the server's clock.

### Tests
- `test_separation.py`: every API route without an account, by client role, and by the owner of another organisation using real ids; lists and analytics searched for the other client's data.
- Interface check extended to "Influence & thèmes", the printable reports, the brand assistant, alerts, e-mail links and the Scanner. CI job `audit`.

## Unreleased — Client space: change or stop the subscription

Migration 0053: **back up the database before deploying**.

### Added
- **Conditions de l'abonnement**: buttons "Modifier mon abonnement" (opens the plans) and "Arrêter mon abonnement" (form: reason, optional comment, then the request). Owner and billing manager only. The request can be withdrawn while the team has not answered.
- Console, client sheet: stop requests with their reason. Approving keeps the access until the end of the current period or trial (at once if there is none); "Arrêt prévu" can also be set or cleared by hand. On that date collection stops and data stays readable.
- The five plans created by migration 0009 are now active, so clients see them. Until prices and limits are set in the console they read "price on request" and "details on request".

### Changed
- Mentions per month and monitoring frequency are no longer sent to or shown to clients (subscription, plans, settings). The console keeps them and the limits still apply.
- The plans are folded behind a "Voir les offres" button; the texts on manual invoicing are gone.

## Unreleased — Client / administration separation, sprint 6: finishing

No migration.

### Changed
- Times on 24 hours, numbers in the interface language ("56,6", "17 500"), singular and plural ("1 anomalie détectée") in French and English.
- Charts follow the width of the screen on phones; chart axis names and hour labels no longer overlap.
- Mentions filters: the date no longer sits under the zone, lists are wide enough to read; the zone button has the height of the other fields.
- Light theme: darker greens, reds, oranges and greys, readable on every background (contrast 4.5:1).
- Fields that only had a placeholder have a name for screen readers; spelling types and monitoring languages are translated.
- A report that is a file only says so instead of "being prepared"; closed sector groups have no empty strip.

### Tests
- CI job **interface** (`backend/tests/test_ui.py`): the real application in Chromium, sign-in per role, then every page in three languages, two themes and three widths. It fails on: page wider than the screen, controls on top of each other, unreadable contrast, unnamed controls, untranslated client text, browser crash, server error. Screenshots are kept 14 days as an artifact.

## Unreleased — Client / administration separation, sprint 5: subscription and invoices

Migration 0052: **back up the database before deploying**.

### Added
- **Mon abonnement**: plan, status, customer since, current period, renewal date, contract amount, billing frequency, included services, amount to be paid, invoices (paid, pending, overdue, cancelled, with PDF), payment history, conditions. Information the team has not entered reads "Non renseigné".
- Console, client sheet: contract amount excluding tax and conditions shown to the client; internal notes are labelled as such. An invoice prepared from the subscription uses the contract amount, otherwise the plan's price. Changing plan clears the contract amount.

### Changed
- Clients no longer receive AI calls, tokens, searches, browser visits, webhooks or per-network counters, from `/billing`, `/organization/plan` or limit messages: only brands, members, projects, mentions, reports, monitoring frequency and retention. The console still shows everything.
- Sources: rendering mode, browser test, anti-bot checks, connector and technical errors are for the AynPulse team; clients get a plain reason.

## Unreleased — Client / administration separation, sprint 4: roles and security

Migrations 0050 and 0051: **back up the database before deploying**.

### Added
- Internal roles: super administrator, platform manager, technical administrator, support (`docs/ACCESS_CONTROL.md`). Current platform administrators become super administrators. Console menu and pages follow the role.
- Console pages: **Équipe interne** (give or remove an internal role), **Files d'attente** (read only). The audit log covers every organisation, with filters.
- Client role **Responsable facturation** (subscription and invoices only) and permissions per member (Équipe → Droits).
- Opening a client's sheet from the console is written to the audit log.

### Changed
- Closed to clients, owner included: `/browser`, `/ai/agents`, AI tasks other than replies, `/nlp/expressions`, corpus; `/nlp/status` returns only which labels are validated. Replies to mentions are unchanged, without the agents' internals.
- `/audit-logs` is replaced by `/admin/audit-logs`; permission `audit:read` removed; "recent activity" leaves the client dashboard. Existing logs are kept.
- The language console (corpus, benchmark) now requires two-step verification like the rest of the console.
- A page outside the person's rights says so instead of showing an error.

## Unreleased — Client / administration separation, sprint 3: administration console

### Changed
- The administration console has its own space at `/admin`, with its own frame and menu (three groups); the client workspace no longer contains any administration page. Shared frame: `components/shell.tsx`; menus: `lib/navigation.ts`.
- The former tabs are pages: `/admin` (figures, pending requests), `/admin/organizations`, `/admin/subscriptions`, `/admin/connectors`, `/admin/social`, `/admin/scanner`, `/admin/plans`, `/admin/sectors`. Technical pages moved: `/browser` → `/admin/collectors`, `/ai-agents` → `/admin/agents`, `/nlp` → `/admin/nlp`, `/audit` → `/admin/audit`, `/admin/tenants/{id}` → `/admin/organizations/{id}`. Former addresses redirect.
- A client opening `/admin…` sees "Accès réservé"; an administrator without two-step verification is told to turn it on. A console page is drawn only once the API has accepted the account.
- After signing in, administrators land on `/admin`, clients on `/dashboard` (a requested page still comes first).
- Audit, agents and browser missions still show one organisation at a time; the page says which.
- Test: every `/api/v1/admin` route answers 403 to a client. **Still open to clients until sprint 4**: the APIs `/browser`, `/ai`, `/nlp/status`, `/nlp/expressions`, `/audit-logs`.

## Unreleased — Client / administration separation, sprint 2: client navigation

Branch `feature/aynpulse-client-admin-separation`. One domain name, two accesses (decision 2026-12-28).

### Changed
- Client menu in sections: Pilotage, Monitoring, Intelligence, Mon organisation, Compte personnel (`frontend/src/lib/navigation.ts`, one definition for the side bar and the phone drawer, tested).
- "Facturation" is now **Mon abonnement**, at `/subscription`; `/billing` redirects there (API paths unchanged). E-mails and links updated.
- Audit log, browsers, AI agents and language (NLP) leave the client menu. Platform administrators find them under "Administration". Pages, APIs and data are unchanged. **Hiding is not protection**: the pages still open by address and their APIs still answer clients until sprints 3 and 4.
- AI replies to mentions stay with clients, inside Mentions: the draft opens under the mention, and a **Réponses** view lists what waits for approval and previous requests. Same API and permissions as before.

## 0.35.1 — Phone navigation (2026-12-26)

### Fixed
- On phones only three menu entries were reachable, and neither the theme, the language nor sign-out. The header now has a ☰ button opening a drawer with the whole menu (same content as the side bar: organization, every section, theme, language, sign-out), larger touch targets; it closes on a choice, outside, with ✕ or Escape. The header stays visible while scrolling.
- Content area uses `overflow-x: clip` instead of `hidden` (0.34.1), which broke sticky elements; Analytics filters stick on computers only.
- Key-figure gradient spans the figure instead of the whole card (it looked plain white); no more vertical scrollbar beside the Analytics tabs; "AynPulse" wordmark written without a gap.

## 0.35.0 — Tech titles, gradient key figures, menu icons, Scanner restyled (2026-12-26)

### Changed
- **Titles in Space Grotesk** (shipped with the apps, SIL OFL 1.1, floriankarsten/space-grotesk @ 03507d0; Arabic titles fall back to IBM Plex Sans Arabic), bolder and tighter.
- **Key figures larger with a gradient** (`.kpi-num`): ink to emerald in light, white to volt in dark — dashboard tiles, Analytics KPIs, press review; red or green figures keep their colour (`.kpi-num-plain`). Printed reports keep plain dark figures.
- **Icons in the navigation** (line icons drawn for AynPulse, no icon library), turning volt on the active page and on hover; wordmark in Space Grotesk.
- Tabs: the focus outline no longer overflows the tab.
- **Scanner** gets the same look: colour variables, dark header with the pulsing volt dot and a "Scanner" badge, volt pill buttons and tabs, Space Grotesk titles, **dark mode** (☀ ☾ ◐ in the header), sign-in panel with the volt glow.

## 0.34.1 — Fluo buttons, startup look (2026-12-26)

### Changed
- Primary buttons and calls to action are **volt (fluo green) in both themes**, pill-shaped, dark text, glow on hover, slight press effect; secondary buttons pill-shaped too.
- Active tabs underlined in volt; segmented choices (period, cloud mode, metric, language, theme) filled in volt; fields get a volt focus ring; text selection in volt.
- Cards with larger corners; a soft volt glow behind the page header; tighter page titles.

## 0.34.0 — New look: Talkwalker-like, fluo green, dark mode (2026-12-26)

### Changed
- AynPulse's look, in the manner of Talkwalker with a startup signature: dark navigation in both themes with a **volt (fluo green, #b6ff3b)** active marker and glow, "Ayn•Pulse" wordmark with a pulsing volt dot, cool greys and navy ink, white cards with a soft shadow, 8 px corners. Primary buttons: emerald (light) / volt (dark). Charts: vivid palette readable on light and dark (sentiment colours unchanged in meaning).
- Sign-in pages: dark panel with the volt glow.

### Added
- **Dark mode**: Clair / Sombre / Auto (follows the system) in the navigation, remembered on the device, applied before the first paint (no flash). Charts are redrawn in the theme's colours. PDF reports and printable pages always stay light.
- Colours are CSS variables (`globals.css`, `--c-*`, light under `:root`, dark under `html.dark`); Tailwind `darkMode: "class"`.

## 0.33.4 — Word cloud: "Tendances" mode (2026-12-26)

### Added
- Word cloud: **Fréquence | ▲ Tendances** switch. "Tendances" shows the words, hashtags or emojis used by more mentions than in the previous period of the same length (at least 2 mentions now), sized by the increase, coloured by tone; hover shows "+N (période précédente M)" or "Nouveau sur la période". Shown only once collection covers the previous period ("Historique insuffisant" otherwise). CSV export adds the previous period.
- API `/analytics/audience`: `trends` {comparable, words, hashtags, emojis} with `previous` per term (60 each).

## 0.33.3 — Analytics: Talkwalker-style word cloud (2026-12-26)

### Changed
- Analytics → Influence & audience → word cloud, in the manner of Talkwalker's theme cloud: a packed cloud with the most used terms largest in the centre (laid out in the page, no overlap, same picture in the PDF reports), colour = net tone of the mentions using the term (green: at least 20 points more positive than negative, red: the reverse, grey: balanced or neutral), with a legend. Hover: mentions, share of the period's mentions, positive / neutral / negative split; click: the mentions.
- Three tabs: **Mots** (100 words, was 60), **Hashtags** and **Emojis** (60 each, with their sentiment). Counts are mentions (a mention repeating a term counts once). CSV export follows the tab shown.
- API `/analytics/audience`: `hashtag_cloud`, `emoji_cloud` (term, count, positive, negative, neutral).

## 0.33.2 — Scanner: clearer buttons (2026-12-26)

### Changed
- "Mes collectes en cours": each collection has three buttons, **Ouvrir**, **Ouvrir dans un nouvel onglet** and **Annuler** (with confirmation). In a collection, "← Mes collectes en cours" and "Abandonner cette collecte" are buttons too (user's request: more visible for agents).

## 0.33.1 — Scanner on phones (2026-12-26)

### Fixed
- On iPhone the Scanner pages ended up zoomed in and wider than the screen (cut on both sides): iOS Safari zooms into any field under 16 px when it gets the focus (address bar of the built-in browser, its hidden typing field, link, brand, login) and stays zoomed. Fields are now 16 px on phones (14 px from the `sm` breakpoint), in Scanner and in AynPulse; card titles can shrink instead of widening the page.

## 0.33.0 — Scanner: several posts in parallel (2026-12-24)

### Added
- An agent works on **several posts in parallel**: one collection per post, up to 5 open at once (`REPINTEL_SCANNER_MAX_OPEN_COLLECTIONS`), each at its own address (`/collect/<id>`) so it can be open in its own tab, named after the collection. `/collect` is now **"Mes collectes en cours"**: each open collection with its state (reading in progress, video being cut, to check, ready to send), "Nouvelle collecte" (here or in a new tab), "Ouvrir dans un nouvel onglet". Reading and video cutting run on the server, so the agent moves on without waiting.
- API: `POST /scanner/sessions` (409 `too_many_open_collections`), `GET /scanner/sessions/open`; counters `reading` and `videos`. Migration 0049 drops the "one open collection" unique index.
- An image already in another open collection of the agent is still added but flagged ("Déjà dans une autre de vos collectes en cours", with a link), so one post is not sent twice by mistake.

### Changed
- The built-in browser stays one per agent; opened in another collection, it leaves the first one with a clearer message. `GET /scanner/sessions/current` returns the most recently changed open collection.

## 0.32.1 — Scanner: screen recordings from a computer (2026-12-23)

### Fixed
- A computer-screen recording (post photo still on the left, comments scrolling on the right) gave only 2 images: the whole screen was compared, so the scrolling column, a quarter of the screen, looked at rest. The cutting now finds the **area that scrolls** in a first pass and compares only that area; a second pass saves the full screen of the images kept. On the user's 27-second recording: 11 overlapping images covering the whole thread instead of 2.
- The last image is kept as soon as 5 % of the area scrolled after the previous one (was 15 %), so the end of the thread is not lost.

## 0.32.0 — Scanner: screen recordings (2026-12-23)

### Added
- Scanner: import a **screen recording** (MP4, MOV, WebM; 5 minutes, 300 MB at most) in the same zone as screenshots. Sent in 8 MB parts, each retried, resumable after a reload. The worker cuts it into still images (rest points on new content, and every 70 % of a screen while scrolling so images overlap; 80 at most), each added as a screenshot named with its time in the video and its capture time; the video is then deleted. Decoding runs in a child process with CPU-time and memory limits (PyAV / FFmpeg). Sound is ignored.
- Migration 0048: `scanner_video_uploads` (own agent only, RLS) and `scanner_stale_video_uploads()` for the daily clean-up of abandoned parts (24 h).
- API: `POST /scanner/sessions/{id}/videos`, `GET /scanner/sessions/{id}/videos`, `GET /scanner/videos/{id}`, `PUT /scanner/videos/{id}/parts/{n}`, `POST /scanner/videos/{id}/complete`, `DELETE /scanner/videos/{id}`.
- Dependencies: `av` (PyAV, bundles FFmpeg) and `numpy`.

## 0.31.8 — Scanner: "Capturer tout le fil" scrolls the right area (2026-12-21)

### Fixed
- "Capturer tout le fil" took one capture and stopped when the area moved by the wheel was not the one under the last click (Facebook nests its scrolling areas; a post opened from a link). It now follows whatever actually scrolled (the last scroll event), and if the wheel moved nothing it scrolls the area directly, then the page; it stops only when nothing can move.
- Thread capture failures are logged with their traceback; `scripts/scanner-browser-status.sh` (settings, errors, last captures).

## 0.31.7 — Scanner: brands attributed entry by entry (2026-12-21)

### Changed
- Sending a collection attributes brands **post by post and comment by comment**, automatically: each entry goes to the screenshot's subject (the brand named by the agent, else the brands named in the post, else the model) plus every followed brand it names itself; a reply also goes to the brands its parent comment names. A comment about a competitor under a brand's post now reaches that competitor's followers, without the rest of the thread. Before, the whole screenshot went to the subject only (brand named by the agent) or to every brand named anywhere in it.
- Without the agent's brand, the subject comes from the page or group name and the post; captures with no post (later captures of a thread) keep using the whole text.
- Exclude keywords apply per entry. The admin review queue applies the same rule to the brand it picks.

## 0.31.6 — Scanner: brand list to scroll (2026-12-20)

### Changed
- "Marque concernée" is now a drop-down list: every brand already entered by agents (alphabetical, scrollable), narrowed as letters are typed (names starting with them first, accents and case ignored), arrow keys and Enter supported. A new name can still be typed; it joins the list when the collection is sent. `GET /brand-labels` without `q` returns the full list (up to 300).

## 0.31.5 — Scanner: brand of the collection, validate all (2026-12-20)

### Added
- Scanner: **"Marque concernée"** before sending (required). Suggestions as the agent types: only names already typed by agents (shared by all agents, saved at sending; first letters first, accents and case ignored). AynPulse's followed brands are never shown to agents.
- At sending, the brand named by the agent comes first: a followed brand of that name or alias receives the screenshots (attribution method `agent`); an unknown name sends them to the admin review queue with that name as the reason.
- Scanner: **"Tout valider"** validates every screenshot already read in one click (confirmation first).
- Migration 0047: `scanner_collection_sessions.brand_label`, table `scanner_brand_labels` (any signed-in agent, RLS), attribution method `agent`.

## 0.31.4 — Scanner: whole threads of several hundred comments (2026-12-20)

### Changed
- "Capturer tout le fil" goes up to 120 captures (was 20; `REPINTEL_SCANNER_THREAD_MAX_CAPTURES`, at most 300) and scrolls by 85 % of a screen (was 75 %): fewer captures for the same thread, 15 % overlap so no comment is cut. A collection holds up to 500 items (was 200).
- Live view frames at JPEG quality 50 (was 60): lighter frames on slow links; captures stay sharp PNG.

### Added
- Scanner: `?stats=1` in the address shows frames per second and frame size over the built-in browser (to measure the link).

## 0.31.3 — Scanner: faster built-in browser, real size (2026-12-19)

### Changed
- Scanner's built-in browser on a computer takes the size of the agent's window (up to 1920×1200) and is shown at real size, wider than the page column, instead of 1280×800 shrunk to fit.
- Fluidity: frames are acknowledged to Chromium after they are sent (no more frames encoded then dropped, which slowed the page), drawn on a canvas off React, and scrolls are added up per displayed frame (page) and merged when they queue up (server), so the view no longer lags behind the wheel or the finger.

## 0.31.2 — One-Page Sales: availability and brand focus (2026-12-19)

### Changed
- Demand lexicon (availability): « وين راه / راهي / راهو », « win rah(i/ou) », « fin rah(i) », « où est passé », « où sont passés », « on ne trouve plus », « on trouve plus ». "Où est l'huile ?" now counts in "Demande par type".
- One-Page Sales (prompt `onepage-sales-v2`): insights, risks, objections and recommendations must rest on mentions about the brand or its products; one that cites only competitors' mentions is dropped, and an objection's quote must be about the brand. Only "Conquête" may rest on competitors.

## 0.31.1 — PDF reports print again (2026-12-19)

### Fixed
- One-page and Analytics PDF reports failed ("La génération a échoué"): the worker's Chromium opened `http://web:3000` over TLS (`ERR_SSL_PROTOCOL_ERROR`) although plain HTTP answered. The worker now opens the web app as `http://aynpulse-web:3000` (network alias of `web`), and Playwright is pinned (1.63.0) so an image rebuild no longer brings an untested Chromium.
- `scripts/report-status.sh` (last reports and worker errors) and `scripts/print-check.sh` (can the worker open the printable page).

## 0.31.0 — One-Page Sales report (2026-12-19)

### Added
- Reports → insight reports: **One-Page Sales**, for sales directors, on the same periods, brand, sectors, zone and language as the Marketing page. KPIs: demand signals, purchase intents, frictions (complaints, service dissatisfaction, boycott calls), products' net sentiment, share of voice; each opens its mentions. Panels: demand by type, products mentioned, top 5 wilayas cited, brand vs competitors (with net sentiment). AI sections: "Conquête" (where to win customers, including dissatisfaction with competitors), "Risques de perte", up to three objections each with an anonymised customer quote, and recommendations by area (network, price, pitch, service, product). The AI reads the mentions that speak of buying first (purchase, question, comparison, frictions; brand and competitors). Footer: demand expressed online, unrelated to actual sales. No migration.
- Demand lexicon (availability): « متلقاها », « ما تلقاهاش », « matel9ahach ».

## 0.30.3 — Sectors in Reports (2026-12-19)

### Added
- Reports (Analytics PDF and insight reports): after the brand, the brand's sectors in a list of checkboxes; none ticked = all ("Tout"). Several sectors add up (their products and competitors). The Analytics API takes `sector` more than once; the Analytics page keeps one sector.

## 0.30.2 — Demand signals (one-page Sales, step 1) (2026-12-19)

### Added
- Analytics dimension `demand`: purchase intent and comparisons (from the analysis), and questions of price, availability, point of sale, delivery and promotion found in comments with the validated lexicon (French, Arabic, Darija, Arabizi). Computed when read, no migration; drill-down `d_demand`.
- `scripts/demand-check.sh`: time of the 90-day breakdown and 100 detected comments to check by hand.

## 0.30.1 — One-page fixes (2026-12-19)

### Fixed
- One-Page Marketing: the share of voice was shown multiplied by 100 ("9870 %" instead of 98.7 %).

### Changed
- Reports: the "Insight reports (one page)" card comes after the summary report.

## 0.30.0 — One-Page Marketing report (2026-12-17)

### Added
- Reports → **Rapports d'insights (une page)**: the **One-Page Marketing** report for a brand, over the last 30 or 90 whole days (ending yesterday) or custom dates, with zone (Algeria by default) and language. One 9:16 page: verdict and three lessons, five KPIs with their change when the history allows it (mentions, net sentiment, share of voice, engagement, estimated reach), four visuals (mentions over time, sentiment, channels, share of voice), up to five insights, opportunities and risks, weak signals, three to five recommendations, the sample and the date. Read it in the app (`/reports/{id}`, every figure opens its mentions) or download the PDF (exactly one 1080 × 1920 page).
- Written by the AI from figures computed by the platform; every element must cite existing evidence and may only use the figures given, otherwise it is dropped; verbatims are the mentions' own words, anonymised. Under the minimum sample, no score and no written analysis; without AI, the period's signals. `GET /reports/{id}/one-page`. No migration.

## 0.29.4 — Apify monthly budget guard (2026-12-17)

### Added
- Before every Apify run the worker reads the Apify account's spend of the month (at most every 10 minutes): from 80 % of the limit (`REPINTEL_APIFY_BUDGET_SOFT_PCT`) the automatic searches and hashtags wait and only the sources chosen by people go on (an agent can still start one by hand); at 100 % nothing starts until the next Apify cycle, the sources wait until then. The limit is the account's own (`REPINTEL_APIFY_BUDGET_USD` to set a lower one). The operator console's Apify card says why ("Apify monthly budget reached (5.12 / 5.00 USD), resumes 2027-01-14"); clients see nothing.

### Changed
- Cost cap per Apify run lowered from 2 USD to 0.50 USD (`REPINTEL_APIFY_MAX_RUN_USD`), and never above what is left of the month's budget.

## 0.29.3 — Apify refusals explained (2026-12-17)

### Fixed
- An Apify refusal showed "Apify refused the token (403)" whatever the reason. The connector now reads Apify's own error: an actor that must be rented or paid is reported as `subscription`, an exhausted monthly limit or credit as `quota`, with Apify's message; a real token problem stays `auth`.

### Added
- `scripts/apify-status.sh` (read-only): the Apify account's plan and monthly usage, whether each configured actor can be read, the last Apify errors of the worker. Starts no run, never prints the token.

## 0.29.2 — Emerging themes and crises found on the period (2026-12-17)

### Fixed
- Crisis & real time showed "no emerging theme / no crisis" while a brand was under sustained criticism: the background detector only tests "today" against the usual level, so criticism that lasts (a high usual level), late collection and subjects named in people's own words were missed.

### Added
- The tab now also scans the period shown, with the page's filters (`app/modules/analytics/watch.py`):
  - **Emerging themes**: topics, products and frequent words that are new or grow by half against the previous period (≥ 5 mentions), or that are **under fire** (≥ 5 negative, ≥ 50 %); words and topics carried by the same mentions are shown once.
  - **Crises**: a **sustained crisis** on a subject with ≥ 10 negative mentions, ≥ 50 % negative, carrying ≥ 15 % of the period's criticism (severity from volume, sources and boycott / escalation threats); and **surges** — every day of the period tested like the detector against the 28 days before, consecutive days merged.
  - Each line opens its mentions. The detector's own crises and daily surges are still listed.

## 0.29.1 — Positioning matrix with small samples (2026-12-17)

### Changed
- Competition → positioning matrix: every brand and competitor with at least one analysed mention is placed (NSS on what was analysed, `matrix_nss`), instead of requiring two with 10 analysed mentions. Under 10 analysed mentions the point is pale with a dashed border and a "*" (indicative position, sample shown in the tooltip). KPIs and rankings keep the minimum sample.

## 0.29.0 — Analytics PDF reports (2026-12-17)

### Added
- Reports → **Analytics report (PDF)**: all of Analytics, or a custom selection of tabs ticked in a list (Overview, Insights, Sentiment, Competition, Crisis, Influence & topics, Press review), with the period, brand, zones (Algeria by default) and language. The PDF has the charts as on screen, one section per page, page numbers; it is listed with the other reports and downloadable. "Preview / print" opens the printable page at once.
- Rendering: the worker's Chromium opens the web app's printable page (`REPINTEL_REPORT_WEB_URL`, default `http://web:3000`, `http://aynpulse-web:3000` since 0.31.1; the worker joins the `edge` network) as the requester, with a session made for this one rendering (10 minutes, revoked when printed) and a read-only access token (`ro`: anything but GET is refused). Migration 0046 (`reports.kind = 'analytics'`, `reports.options`).

## 0.28.1 — Strategic insights for the board (2026-12-17)

### Changed
- The Insights tab now reads the conversation itself: the AI receives a representative sample of the period's mentions (most engaging, negative, positive, recent, per main topic, competitors included) with the figures, and writes at most 5 board-level insights — headline, category (product, price, distribution, customer service, communication, competition, reputation, employer brand, crisis), risk / opportunity / watch, what people say and why, what it means for the business, a recommended action, and the mentions that support it (their own text, openable).
- Every insight must cite at least two real mentions; its mention count, share and link come from the database. One AI call per set of data, cached 24 h. Without AI, the quantitative signals of 0.28.0 are shown.

## 0.28.0 — Analytics "Insights" tab (2026-12-17)

### Added
- **Insights** tab in Analytics (second tab): the top 5 signals of the period, ranked by impact, with the page's filters (period, brand, zone…) against the previous period — rising or criticised topics, strengths, complaints and boycott threats, purchase intent, a channel turning negative, net sentiment and share of voice moving, a competitor gaining ground or better perceived, a post that took off. Each shows its key numbers, an impact score out of 100, the mentions concerned and a link to them (or to the post).
- One plain sentence per insight written by the AI from the numbers only, cached by those numbers (24 h; migration 0045 `analytics_insight_texts`), counted in the plan's AI calls; a template sentence otherwise. Included in the CSV export and the printed report. `GET /analytics/top-insights`, docs/analytics.md.

## 0.27.6 — English texts that name Algeria (2026-12-17)

### Fixed
- An English text that only names Algeria ("Malik Rebrab – CEO, Cevital Group (Algeria)" in a list of North African nominees) is in zone foreign, not Algérie. French and Arabic texts naming Algeria stay Algerian; Darija, the Algerian flag, an Algerian site or a wilaya still make any text Algerian.
- Foreign press about the brand itself (or its products) that names Algeria stays kept, in zone foreign; for a competitor's name it is set aside.
- Every brand is re-checked (migration 0044).

## 0.27.5 — Place names, competitor words, zone Algeria by default (2026-12-17)

### Fixed
- A tracked name used as a place ("Météo Ifri", "Cette nuit à Tizi N'Berber", "Auberge de jeunes N'Gaous", "Batna, N'Gaous, Algeria") is set aside (`no_context`) unless the text has a context word, even in Algeria.
- A competitor's name on a web page needs a context word, a price or a quantity (DA, دج, kg, litre…), even in Algeria: "Amazigh (Berber) women…", "Gâteaux Sola | N'Gaous" are set aside; "فرينة لابال … 150 دج" stays. Social networks are unchanged.
- Every brand is re-checked (migration 0043).

### Changed
- Zone filter is a list of checkboxes with **Algérie checked by default**, in Mentions and in Analytics; unchecking every zone shows all of them (`zone=all` in an Analytics link). The mentions API accepts several `zone` values.

## 0.27.4 — Zone of comments, neighbouring dialects (2026-12-15)

### Fixed
- A comment or reply under an Algerian post is in zone Algérie unless it is written in another language: "le rachat d'Evcon en Allemagne", "يا مصر…" or "تونس" under an Algerian video were labelled Étranger.
- Moroccan and Tunisian dialect ("ديال", "دابا", "تيعاون", "برشا"…) without an Algerian-only word ("تاع", "درك", "واش"…) is foreign: a Moroccan football snippet that named "لابال" was in zone Algérie.
- English with a couple of French-looking words ("a", "des") is English.
- Every brand is re-checked (migration 0042).

## 0.27.3 — Foreign comments under Algerian posts (2026-12-15)

### Fixed
- A comment or reply written in English (or another language not used in Algeria), or stating another nationality ("المملكة المغربية"), is set aside (`foreign`) even under an Algerian post. A French or Arabic comment that only names another country ("le rachat d'Evcon en Allemagne") stays.
- "Djazaïr" / "El Djazair" and the Algerian flag 🇩🇿 are Algerian signs: "Tahia El Djazaïr 🇩🇿" was marked foreign.
- Every brand is re-checked (migration 0041).

## 0.27.2 — Foreign threads set aside (2026-12-15)

### Fixed
- English replies under YouTube videos that a common word ("Burn") brought in were kept: a reply's parent is a comment, which was never checked, so the reply did not follow its post. Replies now follow their post through the whole thread, and a foreign comment or reply under a post that is not Algerian is set aside (`foreign`) for a brand that watches Algeria only. Comments under an Algerian post or on the brand's own pages stay, whatever their language; a person's decision still wins. Every brand is re-checked (migration 0040).
- "About the brand: yes/no" on a comment now re-checks its replies too.
- English with a few words French spells the same ("a", "on") is recognised as English (foreign).

## 0.27.1 — Automatic discovery, operator console only (2026-12-14)

### Added
- Weekly discovery also looks for **TikTok accounts** and **YouTube channels** (`site:tiktok.com`, `site:youtube.com`, or `<name> tiktok` / `<name> youtube` on a free search account); they wait in the agents' queue like Facebook Pages and Instagram accounts and become TikTok / YouTube sources when accepted. 20 searches per discovery (was 12). Migration 0039.
- Console → organisation → Sources sociales: **websites found automatically** by the web search, with their mentions and coverage.

### Changed
- Websites registered automatically by the web search are no longer shown in the client's Sources page (the client sees only the sources he added). If he adds one of them, it becomes his.

## 0.27.0 — Web search on a free Serper account (2026-12-14)

### Fixed
- A free Serper account refuses advanced queries (`OR`, `-word`, `site:`): every web search and every Facebook / Instagram discovery since early December returned nothing while the run said "ok". The collection and the discovery now switch to plain words (one tracked name per query, Arabic names searched in Arabic; `<name> groupe facebook`, `<name> instagram`, `<name> page facebook`) and keep doing so for 12 hours. Exclusions and context words still apply, on the results.
- A web search whose every query was refused is reported as an error, with the reason.
- A discovery that got no answer tries again the next day instead of a week later.

### Added
- Operator console → Sources sociales: a Serper card with the last lasting problem reported (free account, credits, key) — migration 0038 `connector_health`. Clients see nothing.

## 0.26.5 — Fonts shipped with the app (2026-12-14)

### Changed
- IBM Plex Sans, Sans Arabic and Mono are part of the app (`frontend/src/app/fonts`, SIL Open Font License 1.1) instead of being downloaded from Google at build time: the frontend build no longer fails now and then on the font download, and pages make no request to Google.

## 0.26.4 — Comments follow their post (2026-12-14)

### Fixed
- Comments and replies under an irrelevant post (a foreign "Burn" video…) were kept: they were never checked on their own. They now follow their post: set aside with it ("publication d'origine écartée"), back with it when the post is restored. Their comments are no longer fetched at all, saving YouTube and Apify quotas. Migration 0037 re-checks all mentions.

## 0.26.3 — Comments never counted as posts (2026-12-13)

### Fixed
- Replies (YouTube, TikTok, Facebook) and Scanner comments were counted as posts, so they appeared in the press review and under the "posts" content filter. A comment is now anything with the comment or reply type, a parent post, or a Scanner comment/reply. Scanner deliveries get their content type (migration 0036 fills it for past ones).

## 0.26.2 — Relevance checked at collection (2026-12-13)

### Fixed
- New mentions are checked (abroad, homonym, brand name missing…) as soon as they are collected — web runs, social and YouTube syncs, Scanner deliveries — instead of waiting for the AI analysis job, which can lag for hours when its queue or the AI budget is full; meanwhile they showed as kept. Migration 0035 re-checks all mentions.

## 0.26.1 — Fewer irrelevant social results (2026-12-13)

### Changed
- Social searches for names that bring mostly irrelevant results (a common word like "Burn", a first name like "Afia") are narrowed to "<name> Algérie" automatically, from the next monitoring run.
- A set-aside mention from abroad now shows "hors Algérie" as its reason (rather than "aucun mot de contexte").

## 0.26.0 — Analytics: press review tab (2026-12-13)

### Added
- **Revue de presse** tab: web articles and social-network posts of the period (comments left out), grouped by day or sorted by engagement, with counts, tone and the most active sources; in the printed report and the CSV export.

## 0.25.2 — Web search errors named (2026-12-13)

### Fixed
- Serper's HTTP 400 answers are read: "Not enough credits" now stops the run as `quota_exhausted` (instead of a silent `http_error` on every query), and other 400s carry Serper's message. The brand assistant shows "Recherche web indisponible (quota_exhausted)". `scripts/assistant-status.sh` makes one test query and prints Serper's answer.

## 0.25.1 — Brand assistant: monitoring starts at approval (A4) (2026-12-13)

### Added
- Approving a proposal for a brand without a monitoring project creates "Veille <brand>" (every 6 hours or the plan's minimum, competitors included), so collection starts at once; if the plan has no room for another project, the screen says so with a link.
- Review screen: items grouped by sector, "Tout cocher / Tout décocher".

## 0.25.0 — Upgrade requests and the client sheet (2026-12-13)

### Added
- **"Choisir une offre supérieure"** on every plan-limit error and in the brand assistant's limit bar, leading to the plans of the billing page; the account keeps working with its current plan until the request is handled.
- Operator console, **client sheet**: organization (name, access active/suspended, default language), plan requests with **Approve (apply the plan)**, subscription, **limits for this client only** on top of the plan (number or ∞; migration 0034), legal details editable, members and brands.

### Changed
- Approving a plan request applies the plan and billing interval at once.

## 0.24.2 — Brand assistant: sources for competitors, plan-aware ticking (2026-12-13)

### Changed
- After the AI, a search-only pass on each proposed sector's main brands in Algeria gives competitors their sources.
- Items are ticked within the plan (own brands first, then the surest; competitors up to the per-sector limit); the others stay listed, unticked.
- The review screen says how the web search went (queries and pages read), or why it was unavailable.

## 0.24.1 — Brand assistant: first real run (A4) (2026-12-13)

### Changed
- Sources: items named in the search results get those results as sources, lose "to verify" and are ticked (Tchina, Elio… were all "to verify").
- Context words: generic words (produit, alimentaire, Algérie, الجزائر…) are no longer proposed. Exclusion words: common words (score, match…) and words seen next to the company's own brands (Djurdjura for Lalla Khedidja) are no longer proposed; reasons are written in French.
- Prompt `brand-assistant-1.1`: clearer rules on confidence, context and exclusion words.

## 0.24.0 — Brand assistant screens (A3) (2026-12-13)

### Added
- **Brand assistant screens**: "Assistant IA" on the brands page and "Compléter avec l'assistant IA" on a brand's page; a review screen where the client ticks, corrects names, sectors (searchable picker) and spellings, adds items and words, sees the sources and what approval will use from the plan, saves and submits; owners and administrators approve (catalog created) or reject with a note.

## 0.23.1 — Sector search (2026-12-13)

### Changed
- Choosing a sector: type the first letters (French, English or Arabic, accents and Arabic letter variants ignored; a group name finds its sectors) or browse the whole grouped list. Keyboard: ↑ ↓, Enter, Escape.

## 0.23.0 — Brand assistant, server side (A2) (2026-12-13)

### Added
- **Brand assistant API** (`docs/brand-assistant.md`, migration 0033): from a company name and the brand names the client types, a web search and the AI prepare a draft catalog — brands by sector (from the reference list), spellings in French, Arabic, Arabizi and common misspellings, competitors by sector, context and exclusion words — each with sources and a confidence; unsourced items are flagged "to verify". The client edits and submits; an owner or administrator approves (the catalog is created, all plan limits checked, all or nothing) or rejects with a note.
- Permission `catalog:approve` (owner, admin); plan limit `max_brand_assistant_runs_per_day`, separate from the monthly AI calls; usage metric `assistant_calls`.

## 0.22.1 — Sectors from a reference list (2026-12-13)

### Changed
- Sectors are picked from a **reference list managed by the platform operator** (20 groups, about 200 sectors in French, English and Arabic: FMCG food, beverages and care in detail, banking and insurance, health — pharma, parapharmacy, supplements, clinics… —, automotive — cars, LCV, heavy trucks, motorcycles, spare parts, after-sales… —, and every other sector). Clients can no longer type a sector: same names for everyone, no misspelled duplicates (migration 0032).
- Operator console: new "Secteurs" tab to add, rename (FR/EN/AR) and retire entries.

## 0.22.0 — Catalog: sectors and plan limits (A1) (2026-12-13)

### Added
- **Sectors** for each brand (Huile, Margarine, Sucre…): products and competitors are grouped by sector on the brand page; a competitor without a sector competes in all of them (migration 0031, `docs/catalog.md`).
- Plan limits **tracked names** (brands + products) and **competitors per sector**, with starting values per plan, editable in the operator console. The brand page shows "Noms suivis : X / Y".
- Analytics: **Sector** filter (once a brand is chosen) to compare a sector's products with its competitors.

## 0.21.4 — Analytics: cleaner word cloud and themes (2026-12-11)

### Fixed
- Word cloud: Scanner titles ("Commentaire de …", "Réponse de …") and the author's or page's name are no longer read as words, so "commentaire", "réponse" and commenters' first names are gone. More French, English, Arabic and Darija little words, and social-network words (abonnez, chaîne, vidéo…), are left out.
- Themes: spellings that differ only by case or accents are merged; the brands' own names and the country ("Algérie") are no longer themes. Long themes wrap instead of being cut, and cells without enough analysed mentions are a darker grey, readable with white text.

## 0.21.3 — Relevance: context words only for doubtful cases (2026-12-11)

### Fixed
- Algerian posts naming the brand were set aside for lack of a context word (Cevital videos about glass, hiring or its founder). Context words are now required only when the text shows no Algerian sign. Migration 0030 re-checks all mentions.

## 0.21.2 — Relevance: foreign languages, competitors (2026-12-11)

### Fixed
- English, Kinyarwanda or Twi videos were tagged Algeria and Darija: numbers such as "12PM" or "29th" were read as Arabizi. Numbers with a unit or ordinal are no longer Arabizi, the Algeria zone needs real Darija words, and a long Latin-letter text with almost no French and no Darija is now "abroad".
- Competitors use the brand's context words, so a competitor whose name is also a first name ("Afia", "LaBelle") is set aside without them.
- Mentions page: kept / set aside / all are now tabs above the filters, with the number set aside.

## 0.21.1 — Fix migration 0028 (2026-12-11)

### Fixed
- Migration 0028 failed on databases that already had brands ("cannot enqueue a job for another tenant"): the re-check jobs are now queued under each brand's own tenant.

## 0.21.0 — Relevance: Algeria only, homonyms set aside (2026-12-10)

### Added
- **Relevance of mentions** (migration 0028, `docs/relevance.md`). Each mention gets a zone (Algeria, abroad, not located) and is set aside when the brand name is not really in it (near spellings returned by search engines: "La Belle" for "LaBelle"), when none of the brand's context words is in it (first names and common words: "Afia"), when it contains an exclusion word, or when it comes from abroad.
- Brand setting **"Algeria only"** (on by default).
- Mentions page: kept / set aside / all views, zone filter, reason badge, "Restore" and "Not the brand" buttons.
- Analytics: **Zone** filter.

### Changed
- Set-aside mentions are not counted anywhere (analytics, dashboard, alerts, reports, agents) and cost no AI call.

## 0.20.1 — Analytics: 69 wilayas (2026-12-10)

### Changed
- Wilaya detection now covers the **69 wilayas** of the 2026 division (law n° 26-06 of 4 April 2026). Migration 0027 adds codes 59–69: Aflou, Barika, El Kantara, Bir El Ater, El Aricha, Ksar Chellala, Aïn Oussara, Messaad, Ksar El Boukhari, Bou Saâda and El Abiodh Sidi Cheikh. In Arabic, مسعد and القنطرة only count with "ولاية". Existing mentions are re-read, so a town that is now a wilaya is counted under its own code.

## 0.20.0 — Analytics: wilayas and propagation (2026-12-09)

### Added
- Reporting & Analytics, phase P9:
  - **Wilayas named in the mentions** (migration 0026). Detection covers the 58 wilayas in French, latin and Arabic spellings, with guards for ambiguous names. A `wilaya` dimension and drill-down are added, and the Audience tab gets a ranked bar chart coloured by NSS.
  - **Propagation** (Crisis tab):
    - stories taken up by other sites, shown as a force graph with "patient zero" (the first publisher) highlighted, plus how long the story took to spread;
    - the most commented posts.

## 0.19.0 — Analytics: exports, saved views, findings (2026-12-09)

### Added
- Reporting & Analytics, phase P8:
  - **CSV export** of each tab (`/analytics/export.csv`, BOM, choice of separator).
  - **Printable PDF report in white label** (`/print/analytics`: organization name, period, the five tabs one per page).
  - **Saved views** shared in the organization (`/analytics/views`, migration 0025, RLS), each optionally **e-mailed weekly or monthly** by the daily maintenance.
  - A **"What to remember"** block: rule-based findings, each linked to its mentions.
  - **Emerging topics** in the Crisis tab.

### Removed
- The previous `/analytics/overview` page: its contents now live in the tabs.

## 0.18.0 — Influence, topics & audience tab (2026-12-09)

### Added
- Reporting & Analytics, phase P7: the **Influence, topics & audience** tab (`GET /api/v1/analytics/audience`). It shows:
  - a topic treemap (size = volume, colour = NSS);
  - a word cloud in HTML, so Arabic and arabizi render natively, coloured by dominant sentiment, without grammar words or brand names;
  - top hashtags and top emojis with average engagement;
  - a day × hour heatmap;
  - top sources and media;
  - an influencer scatter (followers on a log scale × engagement rate).

  The new `word` dimension makes every word drill down to exactly its mentions (tested).

## 0.17.0 — Analytics data enrichment (2026-12-09)

### Added
- Reporting & Analytics, phase P6, data enrichment (migration 0024):
  - **Estimated reach.** Views when the network reports them, else the author's public followers (TikTok, Instagram profile items). The KPI shows the share of mentions it covers.
  - **Hashtags and emojis.** Generated columns computed by Postgres, for every collector and for existing rows. They are new analytics dimensions and drill-downs.
  - **Mention tags** (`/tags`, `PUT/DELETE /mentions/{id}/tags/{tag}`, RLS). Tags can be added, created or removed from the drill-down panel and used as a page filter.
  - **Event annotations** (`/analytics/events`, RLS). They can be added on the timeline card and are drawn next to crises.

## 0.16.0 — Crisis & real time tab (2026-12-09)

### Added
- Reporting & Analytics, phase P5: the **Crisis & real time** tab (`GET /api/v1/analytics/crisis`), refreshed every minute. It shows:
  - hourly velocity over the last 72 h, with the usual-level band (mean ± 2σ of the same hour over 7 days), red anomaly points and a counter;
  - the detractors: the accounts or sites with the most negative mentions;
  - a live feed of the latest negative mentions;
  - the crises detected in the period.

  Every point and line opens exactly its mentions (tested).

### Fixed
- The analytics `source` dimension never exposes the Scanner's internal host: Scanner deliveries are keyed by their author's name.

## 0.15.0 — Competition tab (2026-12-09)

### Added
- Reporting & Analytics, phase P4: the **Competition** tab (`GET /api/v1/analytics/competition`) compares the brand with its followed competitors, products apart. It shows:
  - Share of Voice by volume or engagement, with a clickable legend;
  - Share of Voice over time;
  - a positioning matrix (volume × NSS, bubble = engagement, median lines and four named quadrants; brands below the minimum sample are listed, not placed);
  - sentiment by competitor;
  - topics compared (share of each brand's mentions).

  Each point opens exactly its mentions (tested); the drill-down sends `entity_type` brand + competitor.

## 0.14.0 — Sentiment & emotions tab (2026-12-09)

### Added
- Reporting & Analytics, phase P3: the **Sentiment & emotions** tab (`GET /api/v1/analytics/sentiment`) with five charts:
  - sentiment by channel (100 % stacked bars);
  - sentiment over time (stacked areas);
  - the 9 emotions;
  - intents (complaint, praise, purchase intent, boycott threat…);
  - a channel → topic → sentiment Sankey on the 8 most frequent topics.

  Charts draw positive, neutral and negative; mixed, uncertain and not-yet-analysed mentions are counted and reported above them. The sentiment filter offers those three values. Every bar, point, node and flow opens exactly its mentions (tested). The shared filter layer gains `cross()` for cross-tabs.

## 0.13.2 — AI budget for operators (2026-12-09)

### Added
- Monthly AI budget, for platform operators only (`app/nlp/budget.py`). The organisation page of the admin console shows the AI calls used out of the plan limit and how many mentions wait because the budget is used up, with a "queue them now" button (audited as `platform.ai_requeued`). The daily maintenance queues blocked mentions again as soon as there is room (new month or raised limit), and e-mails `REPINTEL_PLATFORM_NOTIFY_EMAILS` when an organisation crosses 80 % and 100 %. Clients never see the reason: the analysis `error` no longer carries `ai_quota_reached`, they only see "pending".

## 0.13.1 — Readable analytics charts (2026-12-09)

### Fixed
- Analytics charts: ECharts now draws text with the page's real font. Measuring with a different font made legends overlap.
- The sentiment donut shows positive, neutral and negative, with a clear clickable legend (count and %). Mixed, uncertain and not-yet-analysed mentions are reported under it, not drawn.
- The NSS card shows the current and previous values in large type above a compact bullet chart.
- The waterfall has wider bars and bolder labels.

## 0.13.0 — Reporting & Analytics, executive view (2026-12-09)

### Added
- Reporting & Analytics, phase P2: new `/analytics` page with 5 tabs (the executive view is complete, the other tabs arrive phase by phase). Filters live in the URL: period presets or custom days, N-1, brand, channels, sentiment, languages, content type. The executive view shows the 5 KPIs (reach marked "coming soon"), mentions and engagement over time with crisis markers, Presence Score against competitors, sentiment donut, NSS bullet with N-1, and growth waterfall by channel. Each chart card has a methodology note, PNG download, data table with CSV export and full screen. Clicking a point opens the matching mentions in a side panel, with sorting and sentiment correction. ECharts 5 is tree-shaken and loaded on demand; Vitest covers the pure functions (`npm test`, in CI). The previous page moved to `/analytics/overview`.
- Reporting & Analytics, phase P1: `GET /api/v1/analytics/executive` (KPIs with N-1 and sparklines, zero-filled timeline in the analytics timezone, crisis markers, Presence Score against followed competitors, sentiment, NSS, growth waterfall; missing values come with a reason instead of a number) and `GET /api/v1/analytics/drilldown` (the mentions of a chart point, global filters + point filter, sorted by date or engagement, providers hidden). Tests check that every point opens exactly its mentions.
- Reporting & Analytics, phase P0 (framing, no interface yet): `docs/analytics.md` (counting rules, dimensions, formulas, data inventory, API contract, chart → drill-down table, phase plan); `app/analytics/metrics.py` (NSS, change vs N-1, Share of Voice adding up to 100, engagement, Presence Score, waterfall, hourly anomalies) and `app/analytics/filters.py` (one filter layer for charts, drill-downs and exports; channels without provider names), with tests that every breakdown key drills down to the same count.

### Changed
- PostgreSQL image pinned to `pgvector/pgvector:0.8.7-pg16-trixie` (compose, production, CI): the floating `pg16` tag moved to a newer Debian, whose C library changes collation versions under an existing database.

## 0.12.1 — Context words, deployment fixes (2026-12-09)

### Added
- **Context words** for a brand (brand page → Keywords → "Must also mention", or the `/start` assistant): "Cevital AND (huile OR sucre …)". Web searches carry them (`("Cevital" OR …) ("huile" OR …)`); a fetched page or a feed item, and a social post or comment matched through the brand's name, is kept only if it also names one of them. Products, competitors, the brand's own followed pages, comments under a kept post and Scanner captures are not filtered. Migration 0023 (`brand_keywords.kind` = `context`).

### Fixed
- Deployment: `.env.production.example` no longer puts comments after values. Docker Compose kept them as part of the value, so an empty `REPINTEL_SENTRY_DSN=  # …` turned Sentry on with a bogus DSN and the API did not start.
- `scripts/merge-env.sh` cleans existing files on every run (comments after values removed, list settings such as `REPINTEL_PLATFORM_NOTIFY_EMAILS` turned into JSON from `a@x.dz, b@x.dz`); with no argument it only cleans.
- Brands: a new brand whose spellings were typed as a search expression (`OR`, `AND`, brackets) or as one line over 200 characters was silently not saved; the form now says why and how to enter spellings.
- `scripts/init-env.sh`: the Contabo example uses the real endpoint (`eu2.contabostorage.com`, region `us-east-1`).

## 0.12.0 — Autonomous monitoring, Instagram, one search (2026-12-04)

### Added
- **Automatic social searches**: the brand's first 3 terms (name, then aliases) and up to 3 competitor names become YouTube searches (region DZ), TikTok searches and hashtags and Instagram hashtags, created only for configured providers (`discovered_via = auto`). Kept in step at project creation, when competitors are switched on/off, when the platform changes the automation and at every monitoring run; a source deleted from the console is never recreated, one disabled by an agent stays disabled.
- **Discovery of Facebook Pages/groups and Instagram accounts**: Google searches (Serper, country DZ, project languages, at most 12 queries) `site:facebook.com/groups`, `site:instagram.com` and `site:facebook.com` with each term, weekly after the web collection or on demand from the console (3 per day). Public groups are followed automatically (up to 3 per search); Facebook Pages and Instagram accounts go to the **platform agents' review queue** (console → Sources sociales), because their address cannot be told from a personal profile's. Reserved paths, posts, reels, tags, `profile.php` and other sites are rejected.
- **Instagram through Apify** (logged out): hashtags, public accounts, latest comments and a comments run per post; caps `max_instagram_posts_per_month` (trial 2,000) and `max_instagram_comments_per_month` (trial 5,000).
- **Coverage page** for clients (`/coverage`): per network whether AynPulse covers it and the mentions of the last 30 days, whatever collected them; what cannot be reached.
- **Setup assistant** (`/start`, linked from the dashboard): brand name with suggested spellings (rule-based variants, plus Arabic-script, Arabizi and misspellings from the AI when configured, authorised and within quota — output validated, never saved without the client's check), competitors and exclusions, languages; creates brand, aliases, competitors, exclusions and project, then starts the first collection.
- Console: tab **Sources sociales** (agents' queue across organisations) and, per organisation, automation settings, agents' coverage (providers, automatic sources, candidates, Scanner share), sources, usage and sync history.
- Migrations 0021 (`auto_social`, `facebook_discovery`, `discovery_at`, `auto_excluded`, `sources.auto_term`, `source_suggestions` with RLS) and 0022 (Instagram kinds, metrics and plans, `admin_source_suggestions()`, discovery default `auto`); endpoints in API_DOCUMENTATION.

### Changed
- **Clients no longer see or manage social sources** (product-owner decision 2026-12-03): the "Sources sociales" page moved to the administration console (`/admin/tenants/{tid}/social-sources…`, platform administrators only); automation options are platform settings, not project fields.
- **One search for the client, no provider visible**: every social-network mention — AynPulse Scanner, Apify or the YouTube API — is shown as a post of its network (method "Réseau social", no provider, actor, run, agent or collection ids, internal links or provider fields) in the list, detail, CSV export, filters, dashboard and coverage; web mentions show "web"/"rss" instead of the provider; run summaries list channels and hide the platform's automation work; the connector list (`/connectors`) and the AI compliance agent report channels, not providers, to clients. Platform administrators keep the full provenance.
- The monitoring run summary includes `auto_sources` and `facebook_discovery`.

### Not yet verified
- Instagram actors are tested against fake servers built from their published input schemas and sample outputs; watch the first real syncs (the comment actor's field naming the post is not documented).

## 0.11.0 — Social sources, AynPulse name, preproduction stack (2026-11-26)

### Added
- Social sources per monitoring project (page "Sources sociales"): public Facebook Pages and groups, TikTok accounts / hashtags / searches, LinkedIn company pages and Reddit communities / searches through **Apify** (third-party provider, actors run logged out); YouTube channels and searches through the **official YouTube Data API**. Product-owner decision 2026-11-25; both connectors pending legal review (blocked in production until approved).
- Facebook comments fetched once per kept post (up to 30, once the post is 12 h old), YouTube comment threads with replies; comments threaded under their post (`parent_mention_id`), replies under comments.
- Attribution through the project's query plan (`terms`) or everything for the brand's own page/channel (`brand`); idempotent by platform id; Scanner captures and social items of the same post or comment counted once, in both directions.
- Monthly caps per platform (trial: Facebook posts 3,000, comments 10,000, TikTok 2,000, Reddit 1,000, LinkedIn 500; YouTube metered), shared over the month by scheduled runs; every Apify run carries `maxItems` and a cost cap; YouTube quota units tracked platform-wide.
- Sync history per source (results billed, cost reported by Apify, unreadable items, errors); mentions show platform, type (post, comment, reply), author link and interactions.
- Migration 0019, `source_syncs`, jobs `social.sync` / `social.poll`, `/social-sources` API, docs/SOCIAL_SOURCES.md.

### Preproduction and product name (2026-11-26)
- Final product name **AynPulse** in every interface (AynPulse, AynPulse Scanner), e-mails, two-step verification issuer and crawler (`AynPulseBot`, public page `/bot`); technical identifiers unchanged. Migration 0020 renames the Scanner connector's display name.
- Production stack serves Scanner: `SCANNER_DOMAIN` Caddy host (only `/api/v1/scanner/*` reaches the API, WebSocket to `scanner-browser`), `scanner-web` service, both under `--profile scanner`; `scanner-browser` now gets `REPINTEL_SCANNER_BASE_URL` for its Origin check.
- `REPINTEL_ENV` selectable (`staging` for preproduction); `scripts/init-env.sh` generates `.env.production` with every secret; egress firewall allows DNS to the host's resolvers (private on Scaleway); S3 client sends checksums only when required (Scaleway, OVH).
- docs/DEPLOYMENT_SCALEWAY.md: preproduction on Scaleway (`preprod.aynpulse.com`, `scanner-preprod.aynpulse.com`).

### Not yet verified
- The Apify adapters follow the actors' published formats and are tested against fake servers only; watch the first real syncs.

## 0.10.0 — Aynpulse Scanner, phases 1 to 7 (2026-11-26)

Scanner collection module (separate web app and accounts): built-in browser with dedicated
accounts and whole-thread capture, screenshot upload, extraction by a vision model with review
and validation, pasted links, retention, and sending to AnyPulse with brand attribution and the
administrators' review queue. Migrations 0010–0018. See docs/SCANNER.md.

### Aynpulse Scanner, Phase 7: sending to AnyPulse

#### Added
- "Envoyer ma collecte à AnyPulse" (unvalidated screenshots allowed, marked as such) and "Renvoyer" after a failure; job `scanner.transmit`.
- Attribution of each screenshot to followed brands by names, aliases and include keywords across organisations, then an optional routing model (`REPINTEL_SCANNER_ATTRIBUTION_MODEL`); delivery to every organisation following the brand as one mention per post, comment or reply (`collection_method = scanner`, `scanner_validated` / `scanner_unvalidated`), analysis queued.
- Admin console: "Scanner — à attribuer" review queue (image, text, suggestion; deliver to chosen brands or discard).
- Migration 0018 (mention checks, `aynpulse_scanner` connector policy, `scanner_attributions`, `scanner_brand_catalogue()`).

### Aynpulse Scanner, Phase 6: retention

#### Added
- Daily Scanner retention in the platform maintenance job: images of sent collections deleted 30 days after sending; unsent collections deleted after 30 days without activity, with a warning banner 7 days before (migration 0017, `app/scanner/retention.py`, `expires_at` / `expires_soon` on collections). Reviewing counts as activity.

### Aynpulse Scanner, Phase 5: pasted links

#### Added
- "Coller un lien": the link is recorded once per collection (tracking parameters removed, mobile host variants merged) and opened in the built-in browser; captures taken from it are attached to it (migration 0016 `link_item_id`, `url_key`; `POST /scanner/sessions/{id}/links`; WebSocket `link` message and `start.link_item_id`).
- "Capturer tout le fil" in the built-in browser: on the agent's request, scrolls the thread under their last click and captures it to the end (limit, stop button, progress), with or without an active link.
- Link cards in the collection (captures taken, "Ouvrir pour capturer"), link banner with "Détacher" in the browser.

### Aynpulse Scanner, Phase 4: extraction

#### Added
- Screenshots are read by a vision model (OpenAI Structured Outputs, model from `REPINTEL_SCANNER_EXTRACTION_MODEL`) in a `scanner.extract` background job: posts, comments and replies with authors, times, counters and text inside images, verbatim in the original script; no analysis.
- Migration 0014: `scanner_extractions`, `scanner_extracted_entries` (RLS per account; only author and text correctable).
- Capture time from screenshot file names; relative and absolute Facebook times converted with their precision; duplicates across overlapping screenshots linked and not counted; tall captures sent in overlapping parts.
- Review screen in the Scanner app (image next to the entries, corrections, removal, read again) and live statuses on the collection screen.
- "Valider" on the review screen (migration 0015 `validated_at`, `POST /scanner/items/{id}/validate`): marks a screenshot checked and opens the next one; progress shown on the collection screen.
- `python -m app.scanner.extraction.bench`: compares models on a folder of screenshots (HTML report, cost, scores against hand-written expected text).

### Aynpulse Scanner, Phase 3: built-in browser and screenshot upload

#### Added
- **Built-in browser, the main collection action**: the agent opens Facebook (or another network) inside Scanner, signs in with a dedicated collection account and captures what they see; captures go through the screenshot pipeline with their page address and platform. Phone (touch, mobile layout) and computer modes.
- `scanner-browser` service (`app/scanner/browser/`): one Chromium, an isolated context per agent, CDP screencast over a WebSocket, request filter to public http(s) only, Origin + cookie + live-session checks, idle timeout, one browser per agent, service-wide limit.
- Migration 0013: `scanner_browser_profiles` — the agent's signed-in session (cookies, local storage) encrypted, never passwords; `GET /scanner/browser`, `DELETE /scanner/browser/profile`.
- Compose: `scanner-browser` (dev port 8100; production under `--profile scanner` on the firewalled `browser` network, reached by Caddy over the internal `scanner-edge` network).
- Tests: `test_scanner_browser.py` (real Chromium), profile isolation in `test_rls_scanner_uploads.sql`.
- Migration 0012: `scanner_uploaded_files` (private storage key, sanitised metadata, SHA-256 unique per collection, difference hash) and `possible_duplicate_of` on items.
- Upload pipeline (`app/scanner/images.py`, `uploads.py`, `storage.py`): limits before decoding, format from bytes (PNG/JPEG/WebP), re-encoding without metadata after EXIF orientation, exact-duplicate refusal and near-duplicate flag, private S3-compatible storage (filesystem backend for tests).
- Endpoints: upload screenshots, list and reorder items, remove an item, read a file back (owner only).
- Scanner collection screen: drag and drop, file picker, camera on phones, per-file progress, retry, confirmation, ordered screenshot grid with move and remove.
- RustFS (S3-compatible) in development compose and CI; dependencies `pillow`, `python-multipart`, `boto3`.
- Tests: `test_scanner_images.py`, `test_scanner_uploads.py`, `tests/sql/test_rls_scanner_uploads.sql`.

### Aynpulse Scanner, Phase 2: AnyPulse access

#### Added
- Migration 0011: AnyPulse access on `scanner_accounts`, granted at creation, changed only by platform administrators (`admin_scanner_set_access()`, `admin_scanner_accounts()`).
- `GET /scanner/anypulse`; notice on the collection screen when access is revoked; admin console **Scanner** tab (revoke with reason, restore), audited in the account's Scanner trail.

#### Changed
- Scanner users are collection agents: no AnyPulse organization, invitation or brand choice; collections will go to a central RepIntel space where RepIntel's AI attributes brands (option A).
- AnyPulse sign-in keeps the query string when redirecting back after login.
- Scanner accounts: one account type for everyone.

### Aynpulse Scanner, Phase 1: foundation

#### Added
- Migration 0010: `scanner_accounts` (separate from AnyPulse users; one account type), `scanner_refresh_tokens`, `scanner_collection_sessions` (one open session per account), `scanner_collection_items`, append-only `scanner_audit_logs`; RLS forced on all of them, keyed on `app.scanner_account_id`; narrow `scanner_auth_find_*` lookups.
- Scanner API `/api/v1/scanner/*`: register, login, refresh (rotation + reuse detection), logout, me; current collection, history, rename, discard. Scanner tokens (`typ=scanner_access`, audience `aynpulse-scanner`) and `sc_*` cookies are not accepted by AnyPulse, and AnyPulse's are not accepted by Scanner.
- `scanner/`: Scanner web app (Next.js, French first, Arabic RTL and English): sign-in, sign-up, screenshot-first collection screen with collection counters, history.
- Tests: `tests/sql/test_rls_scanner.sql`, `tests/test_scanner.py`; CI job and image build for the Scanner web app.
- `docs/SCANNER.md`.

#### Changed
- DB session context: `set_scanner_context()` beside `set_context()`; each clears the other, so one request never carries both an AnyPulse and a Scanner context.
- `REPINTEL_SCANNER_ENABLED` (default `false`; on in development and tests).

## 0.9.0 — Milestone 8: Commercialisation and production readiness (2026-11-09)

### Added
- Migration 0009: plan catalogue (`description`, `is_public`, `sort_order`; tiers starter, professional, business, agency, enterprise created **inactive and without prices**), `plan_prices`, new entitlements (monthly mentions, AI calls, reports; webhooks; concurrent browser missions; retention days), `billing_accounts` with Algerian identifiers (RC, NIF, NIS, article d'imposition), `invoices` / `invoice_lines` with gapless yearly numbering and immutable issued invoices, `usage_events`, `plan_change_requests`, subscription status `expired`; admin-only writes enforced by RLS and triggers; `admin_tenants()`, `admin_platform_stats()`, `platform_metrics()`, `expire_trials()`, daily maintenance scheduling; browser concurrency per organisation from the plan; permission `billing:read`.
- Usage metering in the same transaction as the work (mentions, search queries, AI calls and tokens, reports, browser missions, agent tasks, e-mails) and monthly quotas: collection stops storing at the mention quota, AI analysis leaves mentions pending at the AI quota, reports refused at the report quota; webhook limit. Expired or cancelled subscriptions stop new work (402) while data stays readable.
- Manual invoicing: drafts (free lines or from the subscription's price), issue with seller/buyer snapshots, VAT and stamp duty, amount in words in French, paid / void, PDF in French, Arabic (RTL) or English via headless Chromium.
- Customer **Billing** page: plan and usage bars, plan catalogue with prices or "price on request", plan change request (e-mailed to the platform team), billing details, invoices with PDF.
- Platform **Administration** console (platform admins with two-step verification): platform figures, organisations, subscription editor, plan requests, invoices, plan limits and prices, connector legal reviews; every change audited in the organisation's own log.
- Daily maintenance job: trial expiry with e-mail to owners, retention purge per plan (ceiling `REPINTEL_RETENTION_MAX_DAYS`), usage history pruning.
- `/metrics` (Prometheus, token-protected, aggregates only) and optional Sentry.
- Production deployment: `docker-compose.prod.yml` (Caddy TLS, internal data network, separate egress networks), `scripts/egress-firewall.sh`, `scripts/backup.sh` / `restore.sh` (verified, optional age encryption), `infra/postgres/prod-init.sh`, `.env.production.example`, release workflow building images to GHCR with SBOM and provenance; CI backup → restore round-trip.

### Changed
- Settings links to Billing; the "upcoming" navigation section is gone (all milestones delivered).
- Collection, NLP, agents, reports and browser missions check the subscription and quotas before starting.

### Needs human validation
- Invoice template and VAT/stamp duty (accountant); EU hosting under law 18-07 and connector approvals (lawyer); tier limits and prices (you).

## 0.8.0 — Milestone 7: Multi-agent system (2026-11-09)

### Added
- Migration 0008: `ai_tasks`, `agent_runs`, `ai_actions`, `approval_requests` (RLS); triggers that refuse executing approval-required actions without an approval decided by an allowed member, and decided approvals from changing; `brands.response_tone` / `response_guidelines`; `ai:read`, `ai:run`, `ai:approve`; plan quota `max_ai_tasks_per_day`.
- Orchestrator and 13 agents (monitoring, collection, discovery, language, entity, sentiment, reputation, trend, crisis, competitor, response, reporting, compliance) with typed outputs, tool allowlists, permission ceiling, timeouts and versions; findings labelled fact / inference / limitation.
- Compliance policy for actions: low-risk actions run within the member's rights, sensitive ones wait for human approval and are re-checked at execution.
- Response agent drafting replies in Darija (Arabic or Latin script), Arabic, French or English in the brand's tone; output validation; never published.
- Free-text requests routed to an allowlisted playbook only.
- API `/ai/*`, worker job `ai.task`; UI "AI agents" (tasks, steps, findings, actions, approvals with editable reply drafts, agent catalog and rules), "Draft a reply" on mentions, brand reply tone and guidelines.
- Prompt-injection evaluation suite (French, Darija/Arabizi, Arabic, mixed; compromised-model simulations).

### Changed
- "Run now" for monitoring projects shares one service function with the Monitoring agent.

## 0.7.0 — Milestone 6: Browser fleet (2026-11-08)

### Added
- Migration 0007: `browser_workers`, `browser_domain_policies`, `browser_domain_state`, `browser_missions` (state machine trigger + audit trigger), `browser_sessions`, `browser_session_events`, `captcha_events`; claim, heartbeat, recovery and back-off functions; `sources.render_mode` and challenge counters; mention states `pending_render`, `blocked_by_challenge` and `verified_with`; `browser:read` / `browser:run`; plan quota `max_browser_missions_per_day`; `browser` connector compliance record.
- Browser worker (`python -m app.browser.worker`, compose `browser-worker`) with Playwright Chromium, isolated contexts, address checks on every request and redirect hop, health and cleanup.
- Automatic challenge detection on static fetches and rendered pages, autonomous response without bypass.
- Collection hands JavaScript pages to the fleet; sources can be set to automatic / HTML only / always browser; "check with browser".
- APIs `/browser/missions`, `/browser/challenges`, `/browser/fleet`, `/sources/{id}/browser-check`; UI "Browser fleet" page, source reading mode and challenge info, plan usage.

### Decided
- CAPTCHAs and anti-bot checks are never solved or bypassed; no human intervention flow (founder's choice for full autonomy). See `CAPTCHA_INTERVENTIONS.md`.

## 0.6.0 — Milestone 5: Reputation intelligence (2026-11-08)

### Added
- Migration 0006: `webhooks`, `alert_rules`, `alerts`, `crisis_events`, `trend_events`, `reports` (RLS), `schedule_alert_evaluations()`, `request_alert_evaluation()`, `alerts:read/manage`, `reports:read/create` permissions.
- Analytics: daily series by sentiment, reputation index with minimum sample and previous period, share of voice, products, emerging topics — on dated, de-duplicated, on-topic mentions (`docs/REPUTATION_METHODOLOGY.md`).
- Potential-crisis lifecycle per brand (open, escalate, resolve after 48 h quiet).
- Alert rules (6 kinds, thresholds, minimum severity, brand scope), recommended defaults, de-duplication and flood cap; channels in-app, e-mail digest (fr/ar/en) and HMAC-signed webhooks with retries; evaluation every 15 min and after each analysis batch.
- Reports in PDF (sandboxed headless Chromium), Excel, CSV and HTML, in French, Arabic (RTL) and English, with rule-based recommendations and explicit data limitations.
- UI: Analytics page, Alerts (feed, crises, rules, webhooks), Reports, notification bell, dashboard reputation/crisis/alert tiles.

### Changed
- Worker image installs Chromium and Latin/Arabic fonts; CI installs Chromium for PDF tests.

## 0.5.0 — Milestone 4: Algerian language intelligence (2026-11-06)

### Added
- Migration 0005: `mention_analysis`, `language_annotations`, `language_evaluation_runs`, `dialect_expressions` (30 seed entries), protected `users.is_platform_admin`, `tenants.nlp_corpus_opt_in`, `openai` compliance record, `nlp:correct` permission.
- Deterministic layer: script, heuristic language, Darija markers, code-switching, Darija/Arabizi normaliser with traceability.
- OpenAI provider (structured outputs) and ensemble: 3 annotators (models × prompt variants), majority vote, arbitration, UNCERTAIN; injection-safe prompts; outputs re-validated.
- Analysis jobs after each monitoring run; backlog analysis; corrections stored beside AI labels; sentiment/language/homonym filters; CSV columns.
- Corpus with opt-in and purge; gold-set sampling and verification screen; `ALGERIAN_NLP_BENCHMARK` runs; validation status per task drives "not validated" labels in the UI.
- UI: analysis badges and correction form on mentions, sentiment card on the dashboard, corpus opt-in in settings, "Language (NLP)" page (status, gold review, benchmark, dictionary).

## 0.4.0 — Milestone 3: Source intelligence (2026-11-06)

### Added
- Migration 0004: `connector_policies`, `sources`, `mentions`; `mentions:read`, `sources:read`, `sources:write` permissions.
- Connectors: Serper (Google news + web, `gl=dz`, `hl` per project language), RSS/Atom, web page reader; unified interface and compliance gate.
- Collection pipeline in monitoring runs: exclusions, verification on the real page (robots.txt honoured), excerpt around the match, publication dates with their origin, URL canonicalisation, repost detection, source auto-registration with coverage states; already-known URLs are not re-fetched.
- SSRF-safe fetcher, Arabic-aware term matching, HTML/RSS parsing (stdlib only).
- APIs and UI: Mentions inbox (filters, provenance, CSV export), Sources (add, check, enable, feed discovery, connectors and their compliance status), dashboard statistics.

### Changed
- Monitoring runs now end `completed`, `skipped` (with reason) or `failed`; summary includes per-connector results.
- Dashboard: mentions/sources available; sentiment explicitly unavailable until Milestone 4.

## 0.3.0 — Milestone 2: Brands & monitoring (2026-11-06)

### Added
- Migration 0003: products, competitors, brand keywords, monitoring projects & runs, plans / entitlements / subscriptions, PostgreSQL job queue with scheduler function; `monitoring:read` / `monitoring:write` permissions.
- Background worker (`python -m app.jobs.worker`, compose service `worker`): scheduler tick, retries with exponential backoff, dead-letter, stale-job recovery.
- Emails (verification, reset, invitations) now go through the queue; invitation emails; sign-up through an invitation joins that organization without creating a new one.
- Monitoring projects: frequency, languages, competitors toggle, pause/resume, run now, run history, query-plan preview. Runs record what would be searched and end as "nothing collected" until connectors exist (Milestone 3).
- Sessions: list, sign out one device, sign out everywhere else; logout and revocation are immediate.
- Plan limits from the database (brands, projects, members incl. pending invitations, fastest frequency, competitors and keywords per brand), plan & usage view.
- UI: brand catalog (products, competitors, keywords), Monitoring page, sessions, plan & usage, translated error messages.

### Changed
- Access tokens carry `sid`; tokens without it are rejected (clients refresh transparently).
- Dashboard summary adds catalog/project counts and the last run.
- **Deviation from spec**: job queue in PostgreSQL instead of RabbitMQ (see ARCHITECTURE.md decisions).

## 0.2.0 — Milestone 1.1: Account security (2026-11-06)

### Added
- Migration 0002: `user_tokens`, `user_mfa`, `mfa_recovery_codes` (own-row RLS), `users.email_verified_at`, `auth_find_user_token()`.
- Transactional email via **Brevo** behind a provider interface (console for dev, memory for tests); templates in French, Arabic (RTL) and English.
- Email verification (sent at registration, resend, required to accept invitations).
- Password reset by email and password change; both revoke other sessions.
- TOTP two-step verification with QR setup, replay protection, 10 single-use recovery codes, secrets encrypted at rest (Fernet, rotatable keys).
- UI: login MFA step, forgot/reset/verify pages, "My account" page, unverified-email banner.
- Tests: RFC 6238 vectors, user-table RLS suite, account-security API suite.

### Changed
- `/auth/login` may return an MFA challenge instead of a session.
- `/auth/me` includes `email_verified` and `mfa_enabled`.
- New required setting `REPINTEL_ENCRYPTION_KEYS`.

## 0.1.0 — Milestone 1: Foundation (2026-11-05)

### Added
- Monorepo: FastAPI backend, Next.js frontend, Docker Compose (Postgres+pgvector, Redis, RabbitMQ, optional OpenSearch), GitHub Actions CI.
- Schema migration 0001: tenants, users, RBAC (4 roles, 10 permissions), memberships, refresh tokens, invitations, append-only audit log, brands, brand aliases. RLS forced on all tenant tables; restricted API role; narrow SECURITY DEFINER auth lookups.
- Auth: register, login, refresh rotation with reuse detection, logout, switch tenant; cookie + CSRF for browsers, bearer for API clients; Argon2id; rate limiting.
- Organization settings, members (role changes with rank rules), invitations with one-time links.
- Brands with multi-script aliases (Arabic, Latin, Arabizi, Tifinagh), search, pagination.
- Dashboard summary with honest "not available yet" states for mentions/sentiment/sources.
- UI in French, Arabic (RTL) and English.
- Tests: SQL RLS suite (run), API suites for isolation/auth/RBAC/brands (CI).

### Notes
- Master prompt §9 said the AI "must automatically solve or bypass CAPTCHA"; treated as a typo for "must not", consistent with the rest of §9 and rule 22.12.
- `argon2-cffi` replaced by `cryptography`'s Argon2id (one fewer native dependency).
