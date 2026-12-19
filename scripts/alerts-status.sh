#!/usr/bin/env bash
# Read-only: why the Alerts tab is empty (rules, evaluations, today's levels per brand).
# Usage: scripts/alerts-status.sh [brand name]   (default: Cevital)
set -euo pipefail
cd "$(dirname "$0")/.."
C="docker compose -f docker-compose.prod.yml --env-file .env.production --profile scanner"
BRAND="${1:-Cevital}"
grep '^REPINTEL_VERSION=' .env.production || true
IDS=$($C exec -T postgres psql -U postgres -d repintel -At -c \
  "SELECT tenant_id || ' ' || id FROM brands WHERE lower(name) = lower('$BRAND') LIMIT 1")
if [ -z "$IDS" ]; then echo "Marque introuvable : $BRAND"; exit 1; fi
T=${IDS%% *}
P="$C exec -T postgres psql -U postgres -d repintel -c"
echo "== Règles d'alerte du client"
$P "SELECT name, kind, enabled, min_severity, channels, last_evaluated_at::timestamp(0)
      FROM alert_rules WHERE tenant_id = '$T' ORDER BY created_at"
echo "== Alertes et crises enregistrées"
$P "SELECT (SELECT count(*) FROM alerts WHERE tenant_id = '$T') AS alertes,
           (SELECT count(*) FROM crisis_events WHERE tenant_id = '$T') AS crises,
           (SELECT count(*) FROM trend_events WHERE tenant_id = '$T') AS sujets_emergents"
echo "== Dernières évaluations (jobs alerts.evaluate)"
$P "SELECT status, attempts, left(coalesce(last_error, ''), 100) AS erreur,
           created_at::timestamp(0)
      FROM jobs WHERE tenant_id = '$T' AND kind = 'alerts.evaluate'
      ORDER BY created_at DESC LIMIT 3"
$C exec -T -e IDS="$IDS" -e BRAND="$BRAND" worker python - <<'PY'
import os, uuid
from app.analytics import queries as q
from app.analytics.stats import assess_crisis, detect_spike
from app.core.config import get_settings
from app.db.session import session_scope, set_context
tenant, brand = (uuid.UUID(x) for x in os.environ["IDS"].split())
n = get_settings().trend_baseline_days + 1
with session_scope() as db:
    set_context(db, tenant_id=tenant, user_id=None)
    rows = q.daily(db, tenant, brand, n, dated=True)
    neg = [r["negative"] for r in rows]
    print(f"\n== {os.environ.get('BRAND', 'Marque')} : négatives par jour ({n - 1} jours d'historique, puis aujourd'hui)")
    print("  historique :", neg[:-1])
    print("  aujourd'hui :", neg[-1], "négatives sur", rows[-1]["total"], "mentions")
    print("  moyenne historique :", round(sum(neg[:-1]) / max(1, len(neg) - 1), 2), "/ jour")
    print("  pic de négatives (règle « Hausse ») :", detect_spike(neg))
    print("  crise (au moins 5 négatives et 40 % du jour) :",
          assess_crisis(neg, rows[-1]["total"], domains=0, escalation_share=0.0))
PY
