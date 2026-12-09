#!/usr/bin/env bash
# Test actual gateway transport without reading or sending stored API keys.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
compare=0
if [[ "${1:-}" == "--compare-host" ]]; then compare=1; shift; fi
for provider in "$@"; do
  case "$provider" in
    groq|openrouter|nvidia|zai|gemini|vercel|cloudflare) ;;
    *) echo "Unknown provider: use groq, openrouter, nvidia, zai, gemini, vercel or cloudflare" >&2; exit 2 ;;
  esac
done
compose=(docker compose -f compose.gpu.yaml)
cid=$("${compose[@]}" ps -q omniroute)
if [[ -z "$cid" ]]; then
  echo "OmniRoute is not running. Start docker compose up -d --wait omniroute." >&2
  exit 2
fi
echo "Credential-free HTTPS probes from OmniRoute's running container:" >&2
status=0
"${compose[@]}" exec -T omniroute node - "$@" < docker/provider-egress.cjs || status=$?
if (( compare && status == 1 )); then
  image=$(docker inspect --format '{{.Image}}' "$cid")
  echo "Disposable host-network control (no credentials, no mounts, no published ports):" >&2
  control=0
  docker run --rm -i --pull never --network host --read-only --cap-drop ALL \
    --security-opt no-new-privileges:true --memory 256m --entrypoint node "$image" \
    - "$@" < docker/provider-egress.cjs || control=$?
  if (( control == 0 )); then
    echo "Bridge BLOCKED, host control reached HTTPS. Inspect Docker NAT/masquerading; changing keys will not repair bridge egress." >&2
  else
    echo "Host control also failed or could not start; inspect DNS, TLS, firewall or upstream reachability." >&2
  fi
fi
if (( status != 0 )); then
  echo "Provider transport is blocked. See docs/omniroute.md#troubleshoot-provider-check-failures." >&2
fi
exit "$status"
