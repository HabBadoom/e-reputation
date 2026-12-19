#!/usr/bin/env bash
# Read-only control of the `demand` dimension (one-page Sales, P2): time of the breakdown
# over 90 days for each brand, then 100 detected comments drawn at random, numbered, with
# their keys and their text (links, @accounts, numbers masked). Note the numbers of the wrong
# detections: at least 80 % must be right.
# Usage: scripts/demand-check.sh [brand name]     (default: every brand)
set -euo pipefail
cd "$(dirname "$0")/.."
C="docker compose -f docker-compose.prod.yml --env-file .env.production --profile scanner"
grep '^REPINTEL_VERSION=' .env.production || true
BRAND="${1:-}"
IDS=$($C exec -T postgres psql -U postgres -d repintel -At -c \
  "SELECT tenant_id || ' ' || id || ' ' || replace(name, ' ', '_') FROM brands
   WHERE '$BRAND' = '' OR lower(name) = lower('$BRAND')")
$C exec -T -e IDS="$IDS" worker python - <<'PY'
import os, random, time, uuid
from datetime import UTC, datetime, timedelta
from sqlalchemy import text
from app.analytics import filters as af
from app.db.session import session_scope, set_context
from app.reports.one_page import fit, mask
end = datetime.now(UTC)
found = []
for line in os.environ["IDS"].splitlines():
    tenant, brand, name = line.split(" ", 2)
    with session_scope() as db:
        set_context(db, tenant_id=uuid.UUID(tenant), user_id=None)
        f = af.AnalyticsFilters(tenant_id=uuid.UUID(tenant), start=end - timedelta(days=90),
                                end=end, brand_id=uuid.UUID(brand),
                                entity_types=("brand", "product", "competitor"))
        t0 = time.perf_counter()
        counts = af.breakdown(db, f, "demand")
        ms = (time.perf_counter() - t0) * 1000
        n = af.count(db, f)
        print(f"{name}: {n} mentions sur 90 jours, demande {counts} — calcul {ms:.0f} ms")
        sql, params = af.where(f)
        for r in db.execute(text(f"SELECT m.original_text AS t, m.author_external_id AS a, "
                                 f"{af.DEMAND} AS k {sql} AND cardinality({af.DEMAND}) > 0 "
                                 f"AND {af.CONTENT} = 'comment'"), params):
            found.append((name, list(r.k), fit(mask(r.t or "", (r.a or "",)), 220)))
random.seed(7)
pick = random.sample(found, min(100, len(found)))
print(f"\n== {len(pick)} commentaires détectés (sur {len(found)}), tirés au hasard")
for i, (name, keys, t) in enumerate(pick, 1):
    print(f"{i:3}. [{name}] {', '.join(keys)} | {t}")
PY
