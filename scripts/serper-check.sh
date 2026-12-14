#!/usr/bin/env bash
# Why does web search return nothing? Shows the errors of the last monitoring runs, then sends
# 5 test searches to Serper (5 credits) with the settings the collection uses, printing only the
# HTTP status, Serper's message and the number of results (never the key).
# Usage: scripts/serper-check.sh
set -euo pipefail
cd "$(dirname "$0")/.."
C="docker compose -f docker-compose.prod.yml --env-file .env.production --profile scanner"
$C exec -T postgres psql -U postgres -d repintel <<'SQL'
\echo '== Errors of the last 3 monitoring runs'
SELECT r.finished_at, left(e.value #>> '{}', 300) AS error
  FROM (SELECT * FROM monitoring_runs ORDER BY queued_at DESC LIMIT 3) r,
       LATERAL jsonb_array_elements(COALESCE(r.summary -> 'errors', '[]'::jsonb)) e
 LIMIT 15;
\echo '== Project languages'
SELECT left(name, 40) AS project, languages, frequency_minutes FROM monitoring_projects;
SQL
echo '== Test searches'
$C exec -T worker python - <<'PY'
import httpx
from app.core.config import get_settings
s = get_settings()
key = s.serper_api_key.get_secret_value()
tests = [
    ("search", {"q": "Cevital", "gl": "dz", "hl": "fr"}),
    ("search", {"q": "Cevital", "gl": "dz", "hl": "fr", "num": s.search_results_per_query}),
    ("search", {"q": "Cevital", "gl": "dz", "hl": "fr", "tbs": "qdr:d"}),
    ("news", {"q": "Cevital", "gl": "dz", "hl": "fr", "num": s.search_results_per_query}),
    ("search", {"q": "Cevital", "gl": "dz", "hl": "ar"}),
]
for endpoint, body in tests:
    try:
        r = httpx.post(f"https://google.serper.dev/{endpoint}", json=body,
                       headers={"X-API-KEY": key}, timeout=20)
        try:
            data = r.json()
        except ValueError:
            data = {"message": r.text[:200]}
        n = len(data.get("news" if endpoint == "news" else "organic") or [])
        print(endpoint, {k: v for k, v in body.items() if k != "q"}, "->", r.status_code,
              str(data.get("message") or "")[:200], f"results={n}",
              f"credits={data.get('credits', '?')}")
    except Exception as e:  # noqa: BLE001
        print(endpoint, body, "->", type(e).__name__)
PY
