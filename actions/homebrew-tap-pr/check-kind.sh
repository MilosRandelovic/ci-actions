#!/bin/sh
# Refuse a kind other than formula or cask before a pull request is opened under its name.
#
# The kind goes into the pull request's title, commit message and branch, and a tap's release
# workflow matches that title to skip its own update, so a misspelt kind must stop the job. POSIX
# sh, because it also runs in job containers that have no bash; CI runs it under dash.
#
# Usage: check-kind.sh
# Reads from the environment:
#   KIND  formula or cask
# Options: --help  print this header

set -eu

if [ "${1:-}" = "--help" ]; then
    sed -n '2,/^$/s/^# \{0,1\}//p' "$0"
    exit 0
fi

case "${KIND:-}" in
    formula | cask) ;;
    *)
        echo "::error::kind is '${KIND:-}'; it must be 'formula' or 'cask'" >&2
        exit 1
        ;;
esac
