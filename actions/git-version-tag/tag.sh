#!/bin/sh
# Create a lightweight tag on the checked-out commit and push it to origin.
#
# The job needs contents: write, and a checkout that kept its credentials. A tag that exists, here
# or on origin, is never moved: the push is not forced, so origin refuses a tag that points
# elsewhere. POSIX sh, because it also runs in job containers that have no bash; CI runs it under
# dash.
#
# Usage: tag.sh
# Reads from the environment:
#   TAG  the tag to create, such as v1.2.3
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
git check-ref-format "refs/tags/$tag" || fail "'$tag' is not a valid tag name"
if git show-ref --verify --quiet "refs/tags/$tag"; then
    fail "Tag $tag already exists."
fi

echo "Tagging $(git rev-parse --short HEAD) as $tag and pushing it"
git tag "$tag"
git push origin "refs/tags/$tag"
