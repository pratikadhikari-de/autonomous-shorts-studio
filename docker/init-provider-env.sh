#!/usr/bin/env bash
# Host shell only: create or extend the ignored configuration without exposing values.
set -euo pipefail
set +x
cd "$(dirname "${BASH_SOURCE[0]}")/.."
umask 077
if [[ -L .env || ( -e .env && ! -f .env ) ]]; then
  echo 'Refusing a non-regular or symbolic-link .env file.' >&2
  exit 1
fi
if [[ ! -e .env ]]; then
  (set -o noclobber; cat .env.example > .env)
fi
if [[ $(stat -c '%u' .env) != "$(id -u)" ]]; then
  echo '.env must belong to the current user.' >&2
  exit 1
fi
chmod 600 .env
# Never source the file or print its contents. Add only missing assignments.
while IFS= read -r line; do
  [[ "$line" =~ ^[A-Z_][A-Z0-9_]*= ]] || continue
  name="${line%%=*}"
  if ! grep -Eq "^[[:space:]]*(export[[:space:]]+)?${name}[[:space:]]*=" .env; then
    printf '\n%s\n' "$line" >> .env
  fi
done < .env.example
printf 'Local .env ready (mode 0600). Existing settings preserved. Fill provider key fields; leave unused fields blank.\n'
