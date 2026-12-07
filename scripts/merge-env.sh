#!/usr/bin/env bash
# Put settings into .env.production without ever printing their values.
#
#   scripts/merge-env.sh FILE            KEY=VALUE lines from FILE (use - for stdin)
#   scripts/merge-env.sh --set KEY=VALUE non-secret value given on the command line
#   scripts/merge-env.sh --ask KEY       prompt for a secret (typing is hidden)
#
# Existing keys are replaced in place, new ones appended. Only key names are printed, so the
# output can be shown to anyone. Run from the repository root (where .env.production is).
# Every run also cleans the file: "  # note" after a value is removed (Compose would keep it
# as part of the value) and list settings get their JSON form. With no argument it only cleans.
set -euo pipefail
ENV_FILE="${ENV_FILE:-.env.production}"
[ -f "$ENV_FILE" ] || { echo "No $ENV_FILE here: run scripts/init-env.sh first." >&2; exit 1; }

pairs=$(mktemp)
chmod 600 "$pairs"
trap 'rm -f "$pairs"' EXIT

while [ $# -gt 0 ]; do
  case "$1" in
    --set) printf '%s\n' "$2" >> "$pairs"; shift 2 ;;
    --ask)
      read -r -s -p "$2 (hidden): " value; echo
      printf '%s=%s\n' "$2" "$value" >> "$pairs"; shift 2 ;;
    -) cat >> "$pairs"; shift ;;
    *) cat "$1" >> "$pairs"; shift ;;
  esac
done

python3 - "$ENV_FILE" "$pairs" <<'PY'
import json, os, re, sys

env_file, pairs_file = sys.argv[1:]
key_re = re.compile(r"^([A-Z][A-Z0-9_]*)=(.*)$")
comment_re = re.compile(r"\s+#.*$")   # Compose would keep "  # note" as part of the value
# Settings read as JSON lists: a bare "a@x.dz, b@x.dz" is turned into ["a@x.dz","b@x.dz"].
LISTS = {"REPINTEL_PLATFORM_NOTIFY_EMAILS", "REPINTEL_NLP_MODELS", "REPINTEL_CORS_ORIGINS",
         "REPINTEL_BROWSER_EXTRA_ARGS", "REPINTEL_SCANNER_BROWSER_ALLOWED_ORIGINS",
         "REPINTEL_SEARCH_ENDPOINTS"}


def as_list(value: str) -> str:
    if value.startswith("["):
        return value
    return json.dumps([v.strip() for v in value.split(",") if v.strip()])


new = {}
for raw in open(pairs_file, encoding="utf-8-sig"):
    line = raw.rstrip("\r\n")
    m = key_re.match(line)
    if not m:
        continue
    value = m.group(2).strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        value = value[1:-1]
    if value:
        new[m.group(1)] = as_list(value) if m.group(1) in LISTS else value

lines = open(env_file, encoding="utf-8").read().splitlines()
done = set()
cleaned = []
for i, line in enumerate(lines):
    m = key_re.match(line)
    if not m:
        continue
    key, value = m.group(1), m.group(2)
    if key in new:
        lines[i] = f"{key}={new[key]}"
        done.add(key)
        continue
    fixed = value
    if not value.lstrip().startswith(("'", '"')):
        fixed = comment_re.sub("", value).strip()
        if fixed.startswith("#"):
            fixed = ""
    if key in LISTS and fixed:
        fixed = as_list(fixed)
    if fixed != value:
        lines[i] = f"{key}={fixed}"
        cleaned.append(key)
for key, value in new.items():
    if key not in done:
        lines.append(f"{key}={value}")
tmp = env_file + ".tmp"
with open(tmp, "w", encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n")
os.chmod(tmp, 0o600)
os.replace(tmp, env_file)
print("Updated:", ", ".join(sorted(new)) or "nothing")
if cleaned:
    print("Cleaned (comment or list format):", ", ".join(cleaned))
empty = [m.group(1) for m in map(key_re.match, lines) if m and not m.group(2).strip()]
print("Still empty:", ", ".join(empty) or "none")
PY
