#!/usr/bin/env bash
# Read-only: where automatic source discovery stands on this server
# (websites found by web search, Facebook / Instagram discovery, automatic social searches).
# Usage: scripts/sources-status.sh
set -euo pipefail
cd "$(dirname "$0")/.."
C="docker compose -f docker-compose.prod.yml --env-file .env.production --profile scanner"
grep '^REPINTEL_VERSION=' .env.production || true
for k in REPINTEL_SERPER_API_KEY REPINTEL_APIFY_TOKEN REPINTEL_YOUTUBE_API_KEY; do
  if grep -q "^$k=." .env.production; then echo "$k: present"; else echo "$k: MISSING"; fi
done
$C exec -T postgres psql -U postgres -d repintel <<'SQL'
\echo '== Monitoring projects (discovery settings)'
SELECT left(name, 40) AS project, status, auto_social, facebook_discovery,
       discovery_at, last_run_at, next_run_at
  FROM monitoring_projects ORDER BY created_at;
\echo '== Sources by kind / origin (project = social source)'
SELECT kind, discovered_via, (project_id IS NOT NULL) AS social, enabled, count(*)
  FROM sources GROUP BY 1, 2, 3, 4 ORDER BY 1, 2, 3, 4;
\echo '== Discovered Facebook / Instagram suggestions'
SELECT kind, status, count(*), max(last_seen_at) AS last_seen
  FROM source_suggestions GROUP BY 1, 2 ORDER BY 1, 2;
\echo '== Last 10 monitoring runs: web search, auto sources, discovery'
SELECT r.finished_at, r.status, left(r.error, 120) AS error,
       r.summary -> 'connectors' AS connectors,
       r.summary -> 'auto_sources' AS auto_sources,
       r.summary -> 'facebook_discovery' AS discovery
  FROM monitoring_runs r ORDER BY r.queued_at DESC LIMIT 10;
\echo '== Mentions in the last 30 days by platform'
SELECT platform, count(*) AS mentions, count(DISTINCT domain) AS domains
  FROM mentions WHERE collected_at > now() - interval '30 days'
  GROUP BY 1 ORDER BY 2 DESC;
SQL
