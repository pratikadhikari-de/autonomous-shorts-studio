#!/usr/bin/env bash
# Produce one episode through isolated writer, CUDA speech, and rendering jobs.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
source docker/preflight.sh
: "${STUDIO_OLLAMA_MODELS:?Point STUDIO_OLLAMA_MODELS to your local Ollama model cache}"
studio_style="${1:-butterfly}"
studio_seconds="${2:-45}"
studio_model="${3:-qwen3:8b}"
studio_compose=(docker compose --project-name "studio-gpu-${UID}-$$" -f compose.gpu.yaml)

cleanup() {
  "${studio_compose[@]}" down >&2
}
trap cleanup EXIT
mkdir -p output .cache

board=$("${studio_compose[@]}" run --rm -T writer python -u studio.py generate \
  --style "$studio_style" --duration "$studio_seconds" --model "$studio_model" --stage story)
printf 'Storyboard: %s\n' "$board"
"${studio_compose[@]}" stop ollama
"${studio_compose[@]}" run --rm -T speech python -u studio.py resume "$board" \
  --duration "$studio_seconds" --speech qwen3 --stage speech
"${studio_compose[@]}" run --rm -T renderer python -u studio.py resume "$board" \
  --duration "$studio_seconds" --speech qwen3
