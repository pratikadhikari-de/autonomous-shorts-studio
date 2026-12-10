#!/usr/bin/env bash
# Pass a topic and duration to a local director; the pipeline handles execution only.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
case "${STUDIO_INFERENCE_BACKEND:-omniroute}" in
  omniroute|openrouter-free) exec bash docker/api-produce.sh "$@" ;;
  ollama) ;;
  *) echo 'Unknown inference backend' >&2; exit 2 ;;
esac
source docker/preflight.sh
topic="${1:?Usage: docker/autonomous.sh 'topic' [seconds]}"
duration="${2:-45}"
project="${STUDIO_DIRECTOR_PROJECT:-studio-director-${UID}-$$}"
workspace="${STUDIO_DIRECTOR_DIRECTORY:-output/creative/$project}"
review_args=()
plan_args=()
if [[ "${STUDIO_DIRECTOR_COMEDY:-0}" == 1 ]]; then plan_args=(--comedy); fi
if [[ -n "${STUDIO_REVIEW_MODEL:-}" ]]; then review_args=(--model "$STUDIO_REVIEW_MODEL"); fi
export STUDIO_QWEN_SIZE="${STUDIO_QWEN_SIZE:-auto}"
compose=(docker compose --project-name "$project" -f compose.gpu.yaml)
trap '"${compose[@]}" down >&2' EXIT
mkdir -p "$workspace" .cache
feedback=()
for attempt in 1 2; do
  directory="$workspace"
  if [[ "$attempt" != 1 ]]; then directory="$workspace/revision-$attempt"; fi
  board="$directory/selected.json"
  "${compose[@]}" run --rm -T writer python -u director.py plan \
    --topic "$topic" --duration "$duration" --directory "$directory" "${plan_args[@]}" "${feedback[@]}"
  "${compose[@]}" stop ollama >&2
  "${compose[@]}" run --rm -T speech python -u studio.py resume "$board" \
    --duration "$duration" --stage speech
  if episode=$("${compose[@]}" run --rm -T renderer python -u studio.py resume "$board" \
      --duration "$duration" --workers 2); then
    episode="${episode##*$'\n'}"
    if "${compose[@]}" run --rm -T writer python -u director.py review \
        --topic "$topic" --duration "$duration" --directory "$episode" "${review_args[@]}"; then
      printf 'Local reviewer approved: %s/short.mp4\n' "$episode"
      exit 0
    else
      status="$?"
      if [[ "$status" != 4 ]]; then exit "$status"; fi
      feedback=(--feedback "$episode/director-review.json")
    fi
  else
    printf 'Rendering failed for %s. Intermediate assets were preserved.\n' "$board" >&2
    exit 1
  fi
done
printf 'The local reviewer rejected both attempts. Review reports were preserved.\n' >&2
exit 4
