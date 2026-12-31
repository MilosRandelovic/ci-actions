#!/bin/sh
# Read the version a repository declares, derive its tag and say whether that tag already exists.
#
# The version is what a command prints, because a repository may declare it in a file or only in its
# built program. What an existing tag means is an explicit input; the git-version-check section of the
# README says which value suits which workflow. POSIX sh, because it also runs in job containers that
# have no bash; CI runs it under dash.
#
# Usage: check.sh
# Reads from the environment:
#   VERSION_COMMAND  a shell command that prints the version
#   EXISTING_TAG     fail or report
#   GITHUB_OUTPUT    file the tag and exists outputs are appended to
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

version_command=${VERSION_COMMAND:-}
existing_tag=${EXISTING_TAG:-}

case "$existing_tag" in
    fail | report) ;;
    *) fail "existing-tag is '$existing_tag'; it must be 'fail' or 'report'" ;;
esac

[ -n "$version_command" ] || fail "version-command is empty"
version=$(sh -c "$version_command") || fail "version-command failed: $version_command"
lines=$(printf '%s\n' "$version" | wc -l)
if [ "$lines" -ne 1 ]; then
    fail "version-command printed more than one line; it must print the version alone"
fi

# The form is written once, in the file beside the action directories, which release-github's
# notes.sh reads too, so the tag made here is always one that script accepts.
version_form=$(cat "$(dirname "$0")/../version-form") || fail "cannot read the version form beside the action directories"
if ! printf '%s\n' "$version" | grep -Eq "^$version_form"; then
    fail "'$version' is not a version of the form 1.2.3"
fi

tag="v$version"

git rev-parse --git-dir >/dev/null || fail "cannot read a git repository in $(pwd), so whether tag $tag exists is unknown"
if git remote get-url origin >/dev/null 2>&1; then
    git fetch --tags --quiet origin || fail "cannot fetch tags from origin; it is unreachable, or a tag here points elsewhere than its tag there"
else
    echo "There is no remote named origin here, so no tags are fetched."
fi

# Exit status 1 is a tag that does not exist, or a name git cannot hold; any other failure says
# nothing about the tag.
status=0
git show-ref --verify --quiet "refs/tags/$tag" || status=$?
[ "$status" -le 1 ] || fail "cannot look up tag $tag; git show-ref exited with status $status"

exists=false
if [ "$status" -eq 0 ]; then
    exists=true
    if [ "$existing_tag" = "fail" ]; then
        fail "Tag $tag already exists. A change that is to be released needs a new version; a re-run after the release has nothing left to tag."
    fi
    echo "Tag $tag already exists."
else
    echo "Tag $tag is available."
fi

{
    echo "tag=$tag"
    echo "exists=$exists"
} >>"$GITHUB_OUTPUT"
