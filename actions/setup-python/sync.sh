#!/bin/sh
# Create the locked project environment with uv, including any dependency groups asked for.
#
# The sync is always --locked, so a stale lockfile fails here and not later. POSIX sh, because it
# also runs in job containers that have no bash; CI runs it under dash.
#
# Usage: sync.sh
# Reads from the environment:
#   GROUPS_INPUT  dependency groups to include, separated by spaces (may be empty)
# Options: --help  print this header

set -eu

if [ "${1:-}" = "--help" ]; then
    sed -n '2,/^$/s/^# \{0,1\}//p' "$0"
    exit 0
fi

# Unquoted on purpose: the list is split on spaces, with wildcard expansion off.
set --
set -f
for group in ${GROUPS_INPUT:-}; do
    set -- "$@" --group "$group"
done
set +f
uv sync --locked "$@"
