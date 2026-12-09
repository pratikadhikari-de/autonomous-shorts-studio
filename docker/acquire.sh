#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
source docker/preflight.sh
compose=(docker compose -f compose.gpu.yaml)
if [[ "${1:-}" != "--speech-only" ]]; then
  export STUDIO_PULL_MODELS="${*:-qwen3:8b}"
  "${compose[@]}" run --rm -T -e STUDIO_PULL_MODELS acquire-llm
fi
"${compose[@]}" run --rm -T acquire-speech
"${compose[@]}" run --rm -T acquire-asr
