#!/usr/bin/env bash
# Read-only: why "Crises détectées" is empty for a brand (docs/analytics.md, crisis tab).
# Usage: scripts/crisis-status.sh [brand name] [days]   (default: Cevital 30)
set -euo pipefail
cd "$(dirname "$0")/.."
C="docker compose -f docker-compose.prod.yml --env-file .env.production --profile scanner"
BRAND="${1:-Cevital}"
DAYS="${2:-30}"
grep '^REPINTEL_VERSION=' .env.production || true
IDS=$($C exec -T postgres psql -U postgres -d repintel -At -c \
  "SELECT tenant_id || ' ' || id FROM brands WHERE lower(name) = lower('$BRAND') LIMIT 1")
if [ -z "$IDS" ]; then echo "Marque introuvable : $BRAND"; exit 1; fi
$C exec -T -e IDS="$IDS" -e DAYS="$DAYS" worker python - <<'PY'
import os, uuid
from datetime import UTC, datetime, timedelta
from app.analytics import filters as af
from app.db.session import session_scope, set_context
from app.modules.analytics import explore as ex, watch
tenant, brand = (uuid.UUID(x) for x in os.environ["IDS"].split())
days = int(os.environ["DAYS"])
end = datetime.now(UTC)
with session_scope() as db:
    set_context(db, tenant_id=tenant, user_id=None)
    for zones in (("dz",), ()):
        f = af.AnalyticsFilters(tenant_id=tenant, start=end - timedelta(days=days), end=end,
                                brand_id=brand, zones=zones)
        print(f"\n== {days} jours, zone {'Algérie' if zones else 'toutes'}")
        print("Sentiments :", af.breakdown(db, f, "sentiment"))
        stop = ex._excluded_words(db, f)
        now = watch._subjects(db, f, stop, ex._merged_topics(
            af.cross(db, f, ["topic", "sentiment"]), set(stop)))
        all_neg = af.breakdown(db, f, "sentiment").get("negative", 0)
        rows = []
        for (kind, label), c in now.items():
            neg = c.get("negative", 0)
            drawn = sum(c.get(k, 0) for k in ("positive", "neutral", "negative", "mixed"))
            rows.append((neg, kind, label, sum(c.values()),
                         round(100 * neg / drawn) if drawn else 0,
                         round(100 * neg / all_neg) if all_neg else 0))
        print("Sujets les plus critiqués (négatives, type, sujet, total, % négatif, % des critiques) :")
        for r in sorted(rows, reverse=True)[:15]:
            print("  ", r)
        themes, detected = watch.scan(db, f, stop, ex._merged_topics)
        print("Crises trouvées :", [(d.kind, d.subject, d.severity, d.negative) for d in detected])
        print("Thèmes :", [(t.status, t.label, t.count, t.negative) for t in themes][:10])
PY
