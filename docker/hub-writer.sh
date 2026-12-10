#!/usr/bin/env bash
# Reuse the already-built lightweight writer on the dedicated Hub SSD daemon.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
project=$(pwd -P)
hub_repo=$(realpath "${STUDIO_HUB_REPO:?Set STUDIO_HUB_REPO to the existing Inference Hub checkout}")
socket="/run/user/$(id -u)/inference-hub-r03/docker.sock"
hub=(env -u DOCKER_CONTEXT "DOCKER_HOST=unix://$socket" docker)
[[ -S "$socket" && $("${hub[@]}" info --format '{{.DockerRootDir}}') == "$hub_repo/.runtime/r03-docker/data" ]] ||
  { echo "The existing independent Inference Hub daemon is required." >&2; exit 1; }
image=autonomous-shorts-studio-tools:local
network=inference-hub-pilot_baseline
if [[ ${1:-} == prepare ]]; then
  original=$(docker image inspect --format '{{.Id}}' "$image")
  installed=$("${hub[@]}" image inspect --format '{{.Id}}' "$image" 2>/dev/null || true)
  if [[ -z "$installed" ]]; then
    docker image save "$image" | "${hub[@]}" image load
    installed=$("${hub[@]}" image inspect --format '{{.Id}}' "$image")
  fi
  [[ "$original" == "$installed" ]] || { echo "Different writer image on SSD; inspect before replacing." >&2; exit 1; }
  printf 'Existing writer image reused: %s\n' "$installed"
  exit 0
fi
[[ $# -gt 0 ]]
[[ $("${hub[@]}" network inspect --format '{{.Internal}}' "$network") == true ]]
mapfile -t gateways < <("${hub[@]}" ps --filter label=com.docker.compose.project=inference-hub-pilot \
  --filter label=com.docker.compose.service=gateway --format '{{.ID}}')
[[ ${#gateways[@]} == 1 ]]
"${hub[@]}" inspect --format '{{with index .NetworkSettings.Networks "inference-hub-pilot_baseline"}}{{range .Aliases}}{{println .}}{{end}}{{end}}' "${gateways[0]}" | grep -Fx gateway >/dev/null
key=${STUDIO_HUB_KEY_FILE:?Set STUDIO_HUB_KEY_FILE to the private scoped project key file}
[[ -f "$key" && ! -L "$key" && $(stat -c '%a:%u' "$key") == "600:$(id -u)" ]]
key=$(realpath "$key")
: "${STUDIO_WRITER_MODEL:?Set exact reviewed writer model}" "${STUDIO_SCENE_MODEL:?Set exact reviewed scene model}" \
  "${STUDIO_REVIEW_MODEL:?Set exact reviewed vision model}" "${STUDIO_HUB_MAX_OUTPUT:?Set reviewed output bound}"
mkdir -p output
mounts=(--mount "type=bind,src=$key,dst=/run/secrets/studio-hub-key,readonly"
  --mount "type=bind,src=$project/output,dst=/studio/output")
# Mount tracked Python source, not the repository, .env or provider secrets.
while IFS= read -r -d '' file; do
  [[ "$file" != */* ]] || continue
  [[ -f "$file" && ! -L "$file" ]] || exit 1
  mounts+=(--mount "type=bind,src=$project/$file,dst=/studio/$file,readonly")
done < <(git ls-files -z -- '*.py')
"${hub[@]}" run --rm --pull never --network "$network" --read-only --init \
  --tmpfs /tmp:size=64m,mode=1777 --memory 1g --cap-drop ALL --security-opt no-new-privileges \
  --env STUDIO_INFERENCE_BACKEND=hub-pilot --env STUDIO_HUB_BASE=http://gateway:20128 \
  --env STUDIO_HUB_KEY_FILE=/run/secrets/studio-hub-key \
  --env "STUDIO_WRITER_MODEL=$STUDIO_WRITER_MODEL" --env "STUDIO_SCENE_MODEL=$STUDIO_SCENE_MODEL" \
  --env "STUDIO_REVIEW_MODEL=$STUDIO_REVIEW_MODEL" --env "STUDIO_HUB_MAX_OUTPUT=$STUDIO_HUB_MAX_OUTPUT" \
  --env STUDIO_HUB_MAX_REQUESTS \
  --env STUDIO_LOCAL_VOICE=kokoro --env STUDIO_SCENE_CONTRACT=typed \
  --env "STUDIO_OMNIROUTE_JSON_MODE=${STUDIO_OMNIROUTE_JSON_MODE:-prompt}" \
  "${mounts[@]}" "$image" "$@"
