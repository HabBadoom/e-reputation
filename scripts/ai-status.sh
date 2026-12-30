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
          AND a.status = 'pending' AND a.error = 'ai_quota_reached') AS bloquees
  FROM tenants t JOIN subscriptions s ON s.tenant_id = t.id JOIN plans p ON p.id = s.plan_id
 ORDER BY 4 DESC LIMIT 15;
SQL
echo "--- Textes IA non produits (7 jours) ---"
$C logs --no-color --since 168h worker api 2>/dev/null | grep "ai_text_skipped" | tail -n 15 || true
