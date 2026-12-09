#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
case "${1:-}" in
  "") check_only=0 ;;
  --check) check_only=1 ;;
  *) echo "Usage: bash docker/bootstrap.sh [--check]" >&2; exit 2 ;;
esac
source docker/preflight.sh

if (( ! check_only )); then git submodule update --init --recursive; fi
if git submodule status --recursive | grep -Eq '^[-+U]'; then echo "Submodule pin mismatch" >&2; exit 1; fi
git submodule foreach --recursive 'test -z "$(git status --porcelain --untracked-files=no)"' >/dev/null
compose=(docker compose -f compose.gpu.yaml)
"${compose[@]}" config -q
if (( ! check_only )); then
  docker_root=$(docker info --format '{{.DockerRootDir}}')
  if [[ ! -d "$docker_root" || ! -r "$docker_root" ]]; then
    echo "Cannot inspect Docker storage from host; check free space before building." >&2
    exit 1
  fi
  available=$(df -Pk "$docker_root" | awk 'END {print $4}')
  if (( available < 30 * 1048576 )); then
    echo "Docker storage needs at least 30 GiB free for initial images." >&2
    exit 1
  fi
  docker pull ollama/ollama:0.40.13@sha256:b2f0122c476bc9fe7ce679d8bb4bd555351e25e2554eefb156f61cb0a89cf429
fi

"${compose[@]}" run --rm --no-deps -T --entrypoint nvidia-smi ollama --query-gpu=name,memory.total,memory.free --format=csv
if (( ! check_only )); then "${compose[@]}" build tools; fi
"${compose[@]}" run --rm -T hardware
"${compose[@]}" run --rm -T tools python -m unittest discover -s tests -v
"${compose[@]}" run --rm -T tools python -m mkdocs build --strict -d /studio/output/site
if (( ! check_only )); then "${compose[@]}" build speech renderer; fi
"${compose[@]}" run --rm -T speech python -c 'import torch; assert torch.cuda.is_available(); print(torch.cuda.get_device_name(0), (torch.ones(2, device="cuda") + 1).tolist())'
"${compose[@]}" run --rm -T renderer node third_party/hyperframes/packages/cli/bin/hyperframes.mjs --version
"${compose[@]}" run --rm -T renderer ffmpeg -v error -f lavfi -i color=size=320x240:rate=30 -t 1 -c:v h264_nvenc -f null -
printf 'Container verification passed. Use docker/acquire.sh for any missing weights.\n'
