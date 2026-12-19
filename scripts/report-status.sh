#!/usr/bin/env bash
# Read-only: why the last reports failed (status, stored error, worker traceback).
# Usage: scripts/report-status.sh [hours of worker logs]   (default: 3)
set -euo pipefail
cd "$(dirname "$0")/.."
C="docker compose -f docker-compose.prod.yml --env-file .env.production --profile scanner"
grep '^REPINTEL_VERSION=' .env.production || true
echo "== 5 derniers rapports"
$C exec -T postgres psql -U postgres -d repintel -c \
  "SELECT left(id::text, 8) AS id, kind, options->>'template' AS template, status,
          left(coalesce(error, ''), 160) AS error, (options ? 'data') AS data,
          created_at::timestamp(0) AS created
     FROM reports ORDER BY created_at DESC LIMIT 5"
echo "== Erreurs du worker (${1:-3} h)"
$C logs --no-color --since "${1:-3}h" worker 2>&1 \
  | grep -E -A40 'Traceback|report\.generate.*(fail|error)|ReportRenderError' | tail -120 || true
