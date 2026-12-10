#!/usr/bin/env bash
# API intelligence; only speech and rendering use local compute.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
source docker/api-preflight.sh
topic="${1:?Usage: bash docker/api-produce.sh 'topic' [seconds]}"
duration="${2:-20}"
workspace="${STUDIO_DIRECTOR_DIRECTORY:-output/creative/api-$(date +%Y%m%d-%H%M%S)-$$}"
compose=(docker compose -f compose.gpu.yaml)
writer_env=()
backend="${STUDIO_INFERENCE_BACKEND:-omniroute}"
case "$backend" in
  omniroute)
    writer=api-writer
    "${compose[@]}" up -d --wait omniroute
    bash docker/check-provider-egress.sh
    ;;
  openrouter-free)
    writer=openrouter-writer
    if [[ ! -s .provider-credentials/openrouter || ! -s .provider-credentials/openrouter-receipt.json ]]; then
      echo 'OpenRouter production requires a staged key and a fresh zero-cost test receipt.' >&2
      exit 1
    fi
    "${compose[@]}" run --rm -T --no-deps "$writer" python -m omniroute_client
    mkdir -p "$workspace"
    writer_env=(-e "STUDIO_OPENROUTER_AUDIT=$workspace/openrouter-usage.jsonl")
    ;;
  hub-pilot)
    writer=hub-pilot
    bash docker/hub-writer.sh prepare
    bash docker/hub-writer.sh python -m omniroute_client
    ;;
  *) echo 'Unknown API inference backend' >&2; exit 2 ;;
esac
run_writer() {
  if [[ "$backend" == hub-pilot ]]; then
    bash docker/hub-writer.sh "$@"
  else
    "${compose[@]}" run --rm -T --no-deps "${writer_env[@]}" "$writer" "$@"
  fi
}
# Read the selected writer environment without sourcing secrets on the host.
speech_engine=$(run_writer python -c 'import os; print(os.environ["STUDIO_LOCAL_VOICE"])')
case "$speech_engine" in
  kokoro) speech_service=kokoro ;;
  qwen3) speech_service=speech ;;
  *) echo "Unsupported local speech engine" >&2; exit 2 ;;
esac
feedback=()
attempts=(1 2)
if [[ "$backend" == hub-pilot ]]; then attempts=(1); fi
for attempt in "${attempts[@]}"; do
  directory="$workspace"
  if [[ "$attempt" != 1 ]]; then directory="$workspace/revision-$attempt"; fi
  board="$directory/selected.json"
  run_writer python -u director.py plan \
    --topic "$topic" --duration "$duration" --directory "$directory" --comedy "${feedback[@]}"
  "${compose[@]}" run --rm -T "$speech_service" python -u studio.py resume "$board" --duration "$duration" --stage speech
  episode=$("${compose[@]}" run --rm -T renderer-cpu python -u studio.py resume "$board" --duration "$duration" --workers 1)
  episode="${episode##*$'\n'}"
  if run_writer python -u director.py review \
      --topic "$topic" --duration "$duration" --directory "$episode"; then
    printf 'API reviewer approved: %s/short.mp4\n' "$episode"
    exit 0
  else
    status="$?"
    if [[ "$status" != 4 ]]; then exit "$status"; fi
    feedback=(--feedback "$episode/director-review.json")
  fi
done
echo "Review rejected; evidence retained" >&2
exit 4
