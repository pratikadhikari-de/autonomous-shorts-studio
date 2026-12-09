#!/usr/bin/env bash
# API-first mode has no local LLM or GPU prerequisite.
set -euo pipefail
docker compose version >/dev/null
docker info >/dev/null
available=$(awk '/^MemAvailable:/ {print int($2/1048576)}' /proc/meminfo)
if (( available < 12 )); then echo "Need at least 12 GiB available for gateway plus rendering headroom" >&2; return 1; fi
worker=$(( available - 6 ))
if (( worker > 12 )); then worker=12; fi
if (( worker < 8 )); then worker=8; fi
export STUDIO_WORKER_MEM_BYTES=$(( worker * 1073741824 ))
mkdir -p output .cache/xdg voices
exec 9>.cache/docker-production.lock
flock -n 9 || { echo "Another production wrapper is running" >&2; return 1; }
if (( $(df -Pk .cache | awk 'END {print $4}') < 5 * 1048576 )); then
  echo "Need at least 5 GiB workspace headroom" >&2; return 1
fi
printf 'API-first profile: %s GiB host RAM available; worker cap %s GiB\n' "$available" "$worker" >&2
