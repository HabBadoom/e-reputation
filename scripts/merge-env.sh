#!/usr/bin/env bash
# Put settings into .env.production without ever printing their values.
#
#   scripts/merge-env.sh FILE            KEY=VALUE lines from FILE (use - for stdin)
#   scripts/merge-env.sh --set KEY=VALUE non-secret value given on the command line
#   scripts/merge-env.sh --ask KEY       prompt for a secret (typing is hidden)
#
# Existing keys are replaced in place, new ones appended. Only key names are printed, so the
# output can be shown to anyone. Run from the repository root (where .env.production is).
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
import os, re, sys

env_file, pairs_file = sys.argv[1:]
key_re = re.compile(r"^([A-Z][A-Z0-9_]*)=(.*)$")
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
        new[m.group(1)] = value

lines = open(env_file, encoding="utf-8").read().splitlines()
done = set()
for i, line in enumerate(lines):
    m = key_re.match(line)
    if m and m.group(1) in new:
        lines[i] = f"{m.group(1)}={new[m.group(1)]}"
        done.add(m.group(1))
for key, value in new.items():
    if key not in done:
        lines.append(f"{key}={value}")
tmp = env_file + ".tmp"
with open(tmp, "w", encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n")
os.chmod(tmp, 0o600)
os.replace(tmp, env_file)
print("Updated:", ", ".join(sorted(new)) or "nothing")
empty = [m.group(1) for m in map(key_re.match, lines) if m and not m.group(2).strip()]
print("Still empty:", ", ".join(empty) or "none")
PY
