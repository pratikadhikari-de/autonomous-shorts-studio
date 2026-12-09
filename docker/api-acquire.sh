#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
source docker/api-preflight.sh
compose=(docker compose -f compose.gpu.yaml)
case "${1:-kokoro}" in
  kokoro) "${compose[@]}" run --rm -T acquire-kokoro ;;
  qwen3)
    git submodule update --init -- third_party/qwen3-tts
    "${compose[@]}" build speech
    "${compose[@]}" run --rm -T acquire-speech ;;
  *) echo "Use kokoro or qwen3" >&2; exit 2 ;;
esac
"${compose[@]}" run --rm -T acquire-asr
