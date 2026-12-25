#!/bin/sh
# Create the GitHub release for a tag, with notes from a file and any assets attached.
#
# Runs gh, which reads the token from GH_TOKEN. The release is created for the tag: one that does
# not exist yet is created on the commit that is checked out, and one that exists is used where it
# is, never moved; a release that already exists for the tag is gh's to refuse. Asset paths are
# passed to gh as written, one per line, with no wildcard expansion, and each must be an existing
# file; gh's path#label form for a display label is not supported. POSIX sh, because it also runs in
# job containers that have no bash; CI runs it under dash. It needs gh, which a hosted runner has
# and a job container may not.
#
# Usage: release.sh
# Reads from the environment:
#   TAG         the tag the release is for, which is also the release's title
#   ASSETS      files to attach, one path per line
#   NOTES_FILE  the release notes
#   GH_TOKEN    token for gh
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

tag=${TAG:-}
[ -n "$tag" ] || fail "tag is empty"
[ -f "${NOTES_FILE:-}" ] || fail "the notes file ${NOTES_FILE:-} does not exist"

target=$(git rev-parse HEAD)

set -- release create "$tag"
old_ifs=$IFS
IFS='
'
# Unquoted on purpose: the list is split on newlines only, with wildcard expansion off, and blank
# lines fall away in the split.
set -f
for asset in ${ASSETS:-}; do
    [ -f "$asset" ] || fail "asset $asset does not exist"
    set -- "$@" "$asset"
done
set +f
IFS=$old_ifs
set -- "$@" --title "$tag" --notes-file "$NOTES_FILE" --target "$target"

echo "Creating the release for $tag"
gh "$@"
