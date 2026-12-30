#!/usr/bin/env bash
# Read-only: can the AI write the insights and recommendations of the reports?
# Prints the monthly budget of each organisation, the last AI texts, and why any was skipped.
set -uo pipefail
cd "$(dirname "$0")/.."
C="docker compose -f docker-compose.prod.yml --env-file .env.production --profile scanner"
grep '^REPINTEL_VERSION=' .env.production || true
if grep -q '^REPINTEL_OPENAI_API_KEY=..*' .env.production; then echo "Cle IA : presente"; else echo "Cle IA : ABSENTE"; fi
$C exec -T postgres psql -U postgres -d repintel <<'SQL'
SELECT left(t.name, 28) AS organisation, s.status AS abonnement, p.name AS offre,
       (SELECT coalesce(sum(quantity), 0)::int FROM usage_events u WHERE u.tenant_id = t.id
          AND metric = 'ai_calls' AND occurred_at >= date_trunc('month', now() AT TIME ZONE
          'Africa/Algiers') AT TIME ZONE 'Africa/Algiers') AS appels_du_mois,
       coalesce(s.limit_overrides ->> 'max_ai_calls_per_month',
                (SELECT value::text FROM plan_entitlements e WHERE e.plan_id = p.id
                    AND e.key = 'max_ai_calls_per_month'), 'illimite') AS limite,
       (SELECT count(*) FROM mention_analysis a WHERE a.tenant_id = t.id
          AND a.status IN ('pending', 'failed')
          AND a.error IN ('ai_quota_reached', 'rate_limited', 'quota_exceeded')) AS en_attente
  FROM tenants t JOIN subscriptions s ON s.tenant_id = t.id JOIN plans p ON p.id = s.plan_id
 ORDER BY 4 DESC LIMIT 15;
SQL
echo "--- Test direct de l'IA (un appel minuscule) ---"
$C exec -T worker python - <<'PY'
import httpx
from app.core.config import get_settings
s = get_settings()
model = s.insights_model or s.agent_model or (s.nlp_models or [""])[0]
try:
    r = httpx.post(s.openai_base_url.rstrip("/") + "/chat/completions", timeout=60,
                   headers={"authorization": "Bearer " + s.openai_api_key.get_secret_value()},
                   json={"model": model, "messages": [{"role": "user", "content": "ok"}]})
    err = (r.json().get("error") or {}) if r.status_code != 200 else {}
    print("Modele :", model, "| HTTP", r.status_code, "|", err.get("code") or err.get("type") or "OK")
    for h in ("limit-requests", "remaining-requests", "limit-tokens", "remaining-tokens"):
        print("  " + h, ":", r.headers.get("x-ratelimit-" + h, "-"))
    if err.get("code") == "insufficient_quota":
        print("=> Credit OpenAI epuise : rechargez le compte OpenAI.")
    elif r.status_code == 429:
        print("=> Trop d'appels cette minute : relancez dans une minute.")
except httpx.HTTPError as e:
    print("Pas de reponse :", type(e).__name__)
PY
echo "--- Textes IA non produits (7 jours) ---"
$C logs --no-color --since 168h worker api 2>/dev/null | grep "ai_text_skipped" | tail -n 15 || true
