#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
source docker/preflight.sh
project="studio-scene-bench-${UID}-$$"
compose=(docker compose --project-name "$project" -f compose.gpu.yaml)
trap '"${compose[@]}" down >&2' EXIT
directory="${STUDIO_BENCHMARK_DIRECTORY:-output/benchmarks/scenes/run-$(date +%Y%m%d-%H%M%S)}"
if [[ $# == 0 ]]; then set -- qwen3:8b qwen3.8:27b qwen3-coder:30b; fi
"${compose[@]}" run --rm -T benchmarker python benchmark_scenes.py generate --output "$directory" --models "$@"
"${compose[@]}" stop ollama >&2
"${compose[@]}" run --rm -T renderer python benchmark_scenes.py render --output "$directory"
printf 'Benchmark results: %s/summary.json and scorecard.csv\n' "$directory"
