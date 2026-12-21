#!/usr/bin/env bash
# Read-only: Scanner's built-in browser (settings, last errors, last thread captures).
# Usage: scripts/scanner-browser-status.sh [hours]   (default: 24)
set -uo pipefail
cd "$(dirname "$0")/.."
C="docker compose -f docker-compose.prod.yml --env-file .env.production --profile scanner"
H="${1:-24}"
grep -E '^REPINTEL_(VERSION|SCANNER_THREAD|SCANNER_MAX_ITEMS|SCANNER_BROWSER)' .env.production || true
echo "== Conteneur"
$C ps scanner-browser --format '{{.Service}} {{.State}} {{.Status}}'
echo "== Réglages vus par le navigateur"
$C exec -T scanner-browser python -c "
from app.core.config import get_settings as g; c = g()
print('thread_max_captures =', c.scanner_thread_max_captures, '| settle_ms =', c.scanner_thread_settle_ms,
      '| max_items_per_session =', c.scanner_max_items_per_session)"
echo "== Erreurs et avertissements (${H} h)"
$C logs --no-color --since "${H}h" scanner-browser 2>&1 \
  | grep -E -i 'warn|error|exception|traceback|thread' | grep -v -i 'GET /health' | tail -60 || true
echo "== Dernières captures de fil enregistrées (audit)"
$C exec -T postgres psql -U postgres -d repintel -c \
  "SELECT created_at::timestamp(0) AS quand, action, metadata
     FROM scanner_audit_logs WHERE action LIKE '%capture%' OR action LIKE '%thread%'
     ORDER BY created_at DESC LIMIT 10"
