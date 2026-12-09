#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
source docker/preflight.sh
# Verify gitlinks before build; don't change a pinned upstream.
git submodule update --init --recursive
if git submodule status --recursive | grep -Eq '^[-+U]'; then echo "Submodule pin mismatch" >&2; exit 1; fi
git submodule foreach --recursive 'test -z "$(git status --porcelain --untracked-files=no)"' >/dev/null
compose=(docker compose -f compose.gpu.yaml)
"${compose[@]}" config -q
docker_root=$(docker info --format '{{.DockerRootDir}}')
if [[ -d "$docker_root" && -r "$docker_root" ]]; then
  available=$(df -Pk "$docker_root" | awk 'END {print $4}')
  if (( available < 30 * 1048576 )); then
    echo "Docker storage needs at least 30 GiB free for initial images; relocate Docker storage or free space first." >&2
    exit 1
  fi
else
  echo "Cannot inspect Docker storage from host; check free space before building." >&2
fi
# Explicit online build/acquisition; actual production jobs have no network.
docker pull ollama/ollama:0.40.13@sha256:b2f0122c476bc9fe7ce679d8bb4bd555351e25e2554eefb156f61cb0a89cf429
"${compose[@]}" run --rm --no-deps -T --entrypoint nvidia-smi ollama --query-gpu=name,memory.total,memory.free --format=csv
"${compose[@]}" build tools
"${compose[@]}" run --rm -T hardware
"${compose[@]}" run --rm -T tools python -m unittest discover -s tests -v
"${compose[@]}" run --rm -T tools python -m mkdocs build --strict -d /studio/output/site
"${compose[@]}" build speech renderer
"${compose[@]}" run --rm -T speech python -c 'import torch; assert torch.cuda.is_available(); print(torch.cuda.get_device_name(0), (torch.ones(2, device="cuda") + 1).tolist())'
"${compose[@]}" run --rm -T renderer node third_party/hyperframes/packages/cli/bin/hyperframes.mjs --version
"${compose[@]}" run --rm -T renderer ffmpeg -v error -f lavfi -i color=size=320x240:rate=30 -t 1 -c:v h264_nvenc -f null -
printf 'Container images built; use docker/acquire.sh to prepare weights.\n'
