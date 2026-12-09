#!/usr/bin/env bash
# Source before starting a Compose job; size the actual inference service.
# Keep at least 8 GiB for the host and lightweight client, cap at 35 GiB.
export STUDIO_OLLAMA_MEM_BYTES
STUDIO_OLLAMA_MEM_BYTES="$(python3 - <<'PY'
from hardware import probe
available = probe()["ram_available_gib"]
budget = min(35, int(available - 8))
if budget < 6:
    raise SystemExit("Insufficient host RAM for isolated inference")
print(budget * 1024**3)
PY
)"
