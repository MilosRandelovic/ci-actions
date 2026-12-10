#!/bin/sh
# Give the Flutter version to install: the one passed in, or the one pinned in .fvmrc.
#
# A Flutter project pins its SDK in .fvmrc, which is also what a developer's machine reads, so the
# workflow installs the same version without naming it a second time. A version passed in wins.
# With neither, the step fails and nothing is installed. Run in the project's directory. Needs jq,
# which the hosted runners have; a job container must have it installed, or the read fails as if
# .fvmrc held no version. POSIX sh, because it also runs in job containers that have no bash; CI
# runs it under dash.
#
# Usage: read-version.sh
# Reads from the environment:
#   FLUTTER_VERSION  version to install; empty to read .fvmrc
#   GITHUB_OUTPUT    file the version output is appended to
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

version=${FLUTTER_VERSION:-}
if [ -z "$version" ]; then
    [ -f .fvmrc ] || fail "no .fvmrc here and no flutter-version given"
    version=$(jq -er '.flutter | strings | select(. != "")' .fvmrc) || fail ".fvmrc holds no flutter version"
fi

echo "version=$version" >>"$GITHUB_OUTPUT"
