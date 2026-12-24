#!/bin/sh
# Refuse an empty tag, and a kind other than formula or cask, before a pull request is opened.
#
# The tag and the kind go into the pull request's title, commit message and branch, so an empty tag
# or a misspelt kind must stop the job before the tap gets a pull request named after it. POSIX sh,
# because it also runs in job containers that have no bash; CI runs it under dash.
#
# Usage: check-inputs.sh
# Reads from the environment:
#   TAG   the release tag the update is for
#   KIND  formula or cask
# Options: --help  print this header

set -eu

if [ "${1:-}" = "--help" ]; then
    sed -n '2,/^$/s/^# \{0,1\}//p' "$0"
    exit 0
fi

fail() {
    echo "::error::$1" >&2
    exit 1
}

[ -n "${TAG:-}" ] || fail "tag is empty"
case "${KIND:-}" in
    formula | cask) ;;
    *) fail "kind is '${KIND:-}'; it must be 'formula' or 'cask'" ;;
esac
