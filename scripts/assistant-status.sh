#!/usr/bin/env bash
# Read-only: brand assistant and web search health on this server (docs/brand-assistant.md).
# Prints whether the search key is set (never the key itself), the last proposals with how
# their web search went, and the last search errors in the worker logs.
set -euo pipefail
cd "$(dirname "$0")/.."
C="docker compose -f docker-compose.prod.yml --env-file .env.production --profile scanner"
grep '^REPINTEL_VERSION=' .env.production || true
if grep -q '^REPINTEL_SERPER_API_KEY=..*' .env.production; then
  echo "Cle de recherche web (Serper) : presente"
else
  echo "Cle de recherche web (Serper) : ABSENTE"
fi
$C exec -T postgres psql -U postgres -d repintel <<'SQL'
SELECT left(name, 25) AS proposition, status, error, created_at,
       proposal -> 'search' AS recherche_web, jsonb_array_length(evidence) AS pages
  FROM catalog_drafts ORDER BY created_at DESC LIMIT 6;
SELECT metric, sum(quantity) AS total, max(occurred_at) AS dernier
  FROM usage_events WHERE metric IN ('search_queries', 'assistant_calls')
   AND occurred_at > now() - interval '7 days' GROUP BY 1;
SQL
echo "--- Test direct de la recherche web (une requete) ---"
KEY=$(grep '^REPINTEL_SERPER_API_KEY=' .env.production | cut -d= -f2- | tr -d '"')
if [ -n "$KEY" ]; then
  curl -s -o /tmp/serper-test.json -w "HTTP %{http_code}\n" -X POST https://google.serper.dev/search \
    -H "X-API-KEY: $KEY" -H "Content-Type: application/json" -d '{"q":"Cevital","gl":"dz","num":1}' || true
  head -c 300 /tmp/serper-test.json; echo; rm -f /tmp/serper-test.json
fi
echo "--- Dernieres erreurs de recherche (worker) ---"
$C logs --since 48h worker 2>/dev/null | grep -E "search_failed|serper|brand_assistant" | tail -n 15 || true
