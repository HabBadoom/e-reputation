#!/usr/bin/env bash
# Start (or update) AynPulse on a server prepared with scripts/init-env.sh.
# Installs the egress firewall as a systemd unit once, pulls the images of REPINTEL_VERSION and
# starts every service (Scanner included), then waits for the API to answer.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f .env.production ] || { echo "Run scripts/init-env.sh first." >&2; exit 1; }

missing=$(grep -E '^(REPINTEL_BREVO_API_KEY|REPINTEL_STORAGE_BUCKET|REPINTEL_STORAGE_ACCESS_KEY|REPINTEL_STORAGE_SECRET_KEY|ACME_EMAIL)=$' .env.production | cut -d= -f1 || true)
if [ -n "$missing" ]; then
  echo "Fill these first (scripts/merge-env.sh):"; echo "$missing"; exit 1
fi

if [ ! -f /etc/systemd/system/repintel-egress.service ]; then
  cat > /etc/systemd/system/repintel-egress.service <<EOF
[Unit]
After=docker.service
Requires=docker.service
[Service]
Type=oneshot
ExecStart=$(pwd)/scripts/egress-firewall.sh
[Install]
WantedBy=multi-user.target
EOF
  systemctl daemon-reload
fi

C="docker compose -f docker-compose.prod.yml --env-file .env.production --profile scanner"
$C pull
$C up -d
systemctl enable --now repintel-egress || echo "Warning: egress firewall not started (see journalctl -u repintel-egress)."

domain=$(grep -E '^REPINTEL_DOMAIN=' .env.production | cut -d= -f2)
echo "Waiting for https://$domain/readyz (certificate and migrations can take a few minutes)…"
for _ in $(seq 1 60); do
  if curl -fsS "https://$domain/readyz" >/dev/null 2>&1; then
    echo "AynPulse is up: https://$domain"; exit 0
  fi
  sleep 10
done
echo "Not answering yet. Look at: $C logs --tail 50 migrate api caddy"
exit 1
