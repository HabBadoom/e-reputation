#!/usr/bin/env bash
# Read-only: where the relevance check (docs/relevance.md) stands on this server.
# Usage: scripts/relevance-status.sh
set -euo pipefail
cd "$(dirname "$0")/.."
C="docker compose -f docker-compose.prod.yml --env-file .env.production --profile scanner"
grep '^REPINTEL_VERSION=' .env.production || true
$C exec -T postgres psql -U postgres -d repintel <<'SQL'
SELECT version_num AS migration FROM alembic_version;
SELECT status, attempts, left(last_error, 400) AS error, created_at, finished_at
  FROM jobs WHERE kind = 'relevance.assess' ORDER BY created_at DESC LIMIT 8;
SELECT relevance, geo, count(*), max(relevance_checked_at) AS last_checked
  FROM mentions GROUP BY 1, 2 ORDER BY 1, 2;
SELECT count(*) FILTER (WHERE relevance_checked_at IS NULL) AS never_checked,
       count(*) FILTER (WHERE collected_at > now() - interval '1 day') AS collected_24h
  FROM mentions;
SQL
