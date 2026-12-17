#!/usr/bin/env bash
# Read-only: why Apify refuses the collection (TikTok, Instagram, Facebook…).
# Shows the Apify account's plan and monthly usage, then tries to read each configured actor
# (no run is started, no credit is used). The token is read from .env.production, never shown.
set -euo pipefail
cd "$(dirname "$0")/.."
TOKEN=$(grep '^REPINTEL_APIFY_TOKEN=' .env.production | cut -d= -f2- | tr -d '"' || true)
if [ -z "$TOKEN" ]; then echo "REPINTEL_APIFY_TOKEN : ABSENT"; exit 1; fi
echo "REPINTEL_APIFY_TOKEN : present (${#TOKEN} caracteres)"
api() { curl -s -w "\nHTTP %{http_code}\n" -H "Authorization: Bearer $TOKEN" "https://api.apify.com/v2$1"; }
echo "== Compte"
api /users/me | python3 -c '
import json, sys
raw = sys.stdin.read(); body, code = raw.rsplit("\nHTTP ", 1)
print("HTTP", code.strip())
try:
    d = json.loads(body).get("data") or json.loads(body)
except ValueError:
    print(body[:300]); sys.exit()
if "error" in d: print("Erreur :", d["error"]); sys.exit()
p = d.get("plan") or {}
print("Compte :", d.get("username"), "| offre :", p.get("id"), "| credits mensuels USD :", p.get("monthlyUsageCreditsUsd"))'
echo "== Consommation du mois"
api /users/me/limits | python3 -c '
import json, sys
raw = sys.stdin.read(); body, code = raw.rsplit("\nHTTP ", 1)
print("HTTP", code.strip())
try:
    d = json.loads(body).get("data") or {}
except ValueError:
    print(body[:300]); sys.exit()
print("Periode :", (d.get("monthlyUsageCycle") or {}))
print("Limites :", {k: v for k, v in (d.get("limits") or {}).items() if "Usd" in k})
print("Utilise :", {k: v for k, v in (d.get("current") or {}).items() if "Usd" in k})'
ACTORS=$(docker compose -f docker-compose.prod.yml --env-file .env.production exec -T worker python -c '
from app.connectors.apify import DEFAULT_ACTORS
from app.core.config import get_settings
a = {**DEFAULT_ACTORS, **get_settings().apify_actors}
print(" ".join(sorted({v.replace("/", "~") for v in a.values() if v})))')
echo "== Robots (actors) utilises"
for A in $ACTORS; do
  R=$(api "/acts/$A" | tail -n 1)
  echo "$A : $R"
done
echo "== Dernieres erreurs Apify (worker, 48 h)"
docker compose -f docker-compose.prod.yml --env-file .env.production logs --since 48h worker 2>/dev/null \
  | grep -iE "apify" | grep -iE "error|refused|403|402" | tail -n 8 || true
