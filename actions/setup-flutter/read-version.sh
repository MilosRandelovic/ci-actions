#!/bin/sh
# Give the Flutter version to install: the one the project pins in .fvmrc.
#
# A Flutter project pins its SDK in .fvmrc, which is also what a developer's machine reads, so the
# workflow installs the same version without naming it a second time. Without the file, or without
# a version in it, the step fails and nothing is installed. Run where .fvmrc is, which for the
# action is the repository root. Needs jq, which the hosted runners have; a job container must have
# it installed, or the read fails as if .fvmrc held no version. POSIX sh, because it also runs in
# job containers that have no bash; CI runs it under dash.
#
# Usage: read-version.sh
# Reads from the environment:
#   GITHUB_OUTPUT  file the version output is appended to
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

[ -f .fvmrc ] || fail "no .fvmrc here"
version=$(jq -er '.flutter | strings | select(. != "")' .fvmrc) || fail ".fvmrc holds no flutter version"

echo "version=$version" >>"$GITHUB_OUTPUT"
