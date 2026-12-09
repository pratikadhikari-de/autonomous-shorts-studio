#!/usr/bin/env bash
# Host shell only: no Python, Node, Ollama or model runtime on the host.
set -euo pipefail
command -v docker >/dev/null || { echo "Install Docker and Compose first" >&2; return 1; }
docker compose version >/dev/null
docker info >/dev/null
available_kib=$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)
[[ "$available_kib" =~ ^[0-9]+$ ]] || { echo "Cannot determine host RAM" >&2; return 1; }
available_gib=$(( available_kib / 1048576 ))
budget=$(( available_gib - 8 ))
if (( budget > 35 )); then budget=35; fi
if (( budget < 6 )); then echo "Insufficient RAM for isolated inference" >&2; return 1; fi
export STUDIO_OLLAMA_MEM_BYTES=$(( budget * 1073741824 ))
worker=$(( available_gib - 4 ))
if (( worker > 12 )); then worker=12; fi
export STUDIO_WORKER_MEM_BYTES=$(( worker * 1073741824 ))
mkdir -p output .cache/ollama/models .cache/xdg voices
# Prevent separate wrapper invocations from overlapping GPU stages.
exec 9>.cache/docker-production.lock
flock -n 9 || { echo "Another studio setup or production job is running" >&2; return 1; }
export STUDIO_OLLAMA_MODELS="${STUDIO_OLLAMA_MODELS:-./.cache/ollama/models}"
disk_kib=$(df -Pk .cache | awk 'END {print $4}')
if (( disk_kib < 15 * 1048576 )); then echo "Insufficient workspace storage" >&2; return 1; fi
printf 'RAM available: %s GiB; Ollama cap: %s GiB; worker cap: %s GiB\n' "$available_gib" "$budget" "$worker" >&2
