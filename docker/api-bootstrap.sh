#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
source docker/api-preflight.sh
# Runtime image uses a published release. The pinned source remains available for review.
git submodule update --init -- third_party/hyperframes third_party/lemo-opuscar third_party/kokoro
compose=(docker compose -f compose.gpu.yaml)
"${compose[@]}" config -q
docker_root=$(docker info --format '{{.DockerRootDir}}')
if [[ ! -d "$docker_root" || ! -r "$docker_root" ]]; then
  echo "Cannot inspect Docker storage; verify it before building" >&2; exit 1
fi
if (( $(df -Pk "$docker_root" | awk 'END {print $4}') < 15 * 1048576 )); then
  echo "Need at least 15 GiB free Docker storage to start the CPU image builds" >&2; exit 1
fi
"${compose[@]}" pull omniroute redis
"${compose[@]}" run --rm -T --no-deps --entrypoint /bin/sh omniroute -ec '
  if ! test "${#JWT_SECRET}" -ge 32 || ! test "${#API_KEY_SECRET}" -eq 64 || ! test "${#STORAGE_ENCRYPTION_KEY}" -eq 64; then
    echo "Set the gateway JWT, API key and storage encryption secrets in .env before startup (see docs)" >&2
    exit 1
  fi
'
"${compose[@]}" build tools renderer kokoro
"${compose[@]}" run --rm -T tools
"${compose[@]}" run --rm -T tools python -m mkdocs build --strict -d /studio/output/site
"${compose[@]}" up -d --wait omniroute
bash docker/check-provider-egress.sh
printf 'Gateway dashboard: http://127.0.0.1:20128\nConfigure accounts and strict free access, then run bash docker/api-acquire.sh.\n'
