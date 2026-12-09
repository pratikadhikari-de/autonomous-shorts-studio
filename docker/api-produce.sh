#!/usr/bin/env bash
# API intelligence; only speech and rendering use local compute.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
source docker/api-preflight.sh
topic="${1:?Usage: bash docker/api-produce.sh 'topic' [seconds]}"
duration="${2:-20}"
workspace="${STUDIO_DIRECTOR_DIRECTORY:-output/creative/api-$(date +%Y%m%d-%H%M%S)-$$}"
compose=(docker compose -f compose.gpu.yaml)
"${compose[@]}" up -d --wait omniroute
bash docker/check-provider-egress.sh
# Read Compose environment inside the trusted writer without sourcing .env on the host.
speech_engine=$("${compose[@]}" run --rm -T --no-deps api-writer python -c 'import os; print(os.environ["STUDIO_LOCAL_VOICE"])')
case "$speech_engine" in
  kokoro) speech_service=kokoro ;;
  qwen3) speech_service=speech ;;
  *) echo "Unsupported local speech engine" >&2; exit 2 ;;
esac
feedback=()
for attempt in 1 2; do
  directory="$workspace"
  if [[ "$attempt" != 1 ]]; then directory="$workspace/revision-$attempt"; fi
  board="$directory/selected.json"
  "${compose[@]}" run --rm -T api-writer python -u director.py plan \
    --topic "$topic" --duration "$duration" --directory "$directory" --comedy "${feedback[@]}"
  "${compose[@]}" run --rm -T "$speech_service" python -u studio.py resume "$board" --duration "$duration" --stage speech
  episode=$("${compose[@]}" run --rm -T renderer-cpu python -u studio.py resume "$board" --duration "$duration" --workers 1)
  episode="${episode##*$'\n'}"
  if "${compose[@]}" run --rm -T api-writer python -u director.py review \
      --topic "$topic" --duration "$duration" --directory "$episode"; then
    printf 'API reviewer approved: %s/short.mp4\n' "$episode"
    exit 0
  else
    status="$?"
    if [[ "$status" != 4 ]]; then exit "$status"; fi
    feedback=(--feedback "$episode/director-review.json")
  fi
done
echo "Both attempts rejected; evidence retained" >&2
exit 4
