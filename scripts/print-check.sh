#!/usr/bin/env bash
# Read-only: can the worker open the web app's printable page (PDF reports)?
set -uo pipefail
cd "$(dirname "$0")/.."
C="docker compose -f docker-compose.prod.yml --env-file .env.production --profile scanner"
grep '^REPINTEL_VERSION=' .env.production || true
echo "== Conteneurs web"
$C ps web scanner-web --format '{{.Service}} {{.State}} {{.Status}}'
$C exec -T worker python - <<'PY'
import os, socket, urllib.request
from app.core.config import get_settings
url = get_settings().report_web_url
print("report_web_url =", url)
print("proxy env =", {k: v for k, v in os.environ.items() if "proxy" in k.lower()} or "aucun")
host = url.split("//")[1].split(":")[0].split("/")[0]
try:
    print("DNS", host, "->", sorted({a[4][0] for a in socket.getaddrinfo(host, None)}))
except Exception as e:
    print("DNS error:", e)
try:
    r = urllib.request.urlopen(url + "/login", timeout=10)
    print("HTTP /login ->", r.status, r.headers.get("content-type"))
except Exception as e:
    print("HTTP error:", repr(e))
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    for args in ([], ["--disable-features=HttpsUpgrades,HttpsFirstBalancedModeAutoEnable"]):
        b = pw.chromium.launch(args=args)
        try:
            p = b.new_page()
            r = p.goto(url + "/login", wait_until="load", timeout=20000)
            print("Chromium", args or "(défaut)", "->", r.status if r else None, p.url)
        except Exception as e:
            print("Chromium", args or "(défaut)", "-> ERREUR", str(e).splitlines()[0])
        finally:
            b.close()
PY
