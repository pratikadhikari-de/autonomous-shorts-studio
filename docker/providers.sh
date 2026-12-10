#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
umask 077
mkdir -p .provider-credentials output/providers
if [[ -L .provider-credentials || $(stat -c '%a:%u' .provider-credentials) != "700:$(id -u)" ]]; then
  echo 'The .provider-credentials directory must be owned by you and have mode 0700.' >&2
  exit 1
fi
tty_option=()
if [[ ! -t 0 || ! -t 1 ]]; then tty_option=(-T); fi
exec docker compose -f compose.gpu.yaml run --rm --no-deps "${tty_option[@]}" api-providers "$@"
