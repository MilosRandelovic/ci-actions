#!/bin/sh
# Read the version a repository declares, derive its tag and say whether that tag already exists.
#
# A repository declares its version in a file or only in its built program, so the version is read
# either by a pattern or from a command, and what an existing tag means is an explicit input; the
# git-version-check section of the README says which value suits which workflow. POSIX sh, because
# it also runs in job containers that have no bash; CI runs it under dash.
#
# Usage: check.sh
# Reads from the environment:
#   VERSION_FILE, VERSION_PATTERN  a file and an extended regular expression with one capture group
#   VERSION_COMMAND                or a shell command that prints the version
#   EXISTING_TAG                   fail or report
#   CHANGELOG                      optional file that must hold a "## [version]" heading
#   GITHUB_OUTPUT                  file the version, tag and exists outputs are appended to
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

version_file=${VERSION_FILE:-}
version_pattern=${VERSION_PATTERN:-}
version_command=${VERSION_COMMAND:-}
existing_tag=${EXISTING_TAG:-}
changelog=${CHANGELOG:-}

case "$existing_tag" in
    fail | report) ;;
    *) fail "existing-tag is '$existing_tag'; it must be 'fail' or 'report'" ;;
esac

if [ -n "$version_command" ]; then
    if [ -n "$version_file" ] || [ -n "$version_pattern" ]; then
        fail "give version-command, or version-file with version-pattern, not both"
    fi
    version=$(sh -c "$version_command") || fail "version-command failed: $version_command"
    lines=$(printf '%s\n' "$version" | wc -l)
    if [ "$lines" -ne 1 ]; then
        fail "version-command printed more than one line; it must print the version alone"
    fi
elif [ -n "$version_file" ]; then
    [ -n "$version_pattern" ] || fail "version-file needs version-pattern"
    [ -f "$version_file" ] || fail "version-file $version_file does not exist"
    # A control character as the delimiter, so the pattern may hold any printable character.
    delimiter=$(printf '\001')
    # Each match is printed behind a marker, so a line that matched with an empty capture can be told
    # from no match at all.
    matches=$(sed -n -E "s${delimiter}${version_pattern}${delimiter}=\\1${delimiter}p" "$version_file") ||
        fail "version-pattern is not a usable expression; it needs one capture group around the version"
    [ -n "$matches" ] || fail "version-pattern matched nothing in $version_file"
    version=$(printf '%s\n' "$matches" | head -n 1)
    version=${version#=}
    [ -n "$version" ] || fail "version-pattern matched a line in $version_file and captured no version from it"
else
    fail "give version-command, or version-file with version-pattern"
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

if [ -n "$changelog" ]; then
    [ -f "$changelog" ] || fail "changelog $changelog does not exist"
    # The heading alone, or followed by a space and more, as in "## [1.2.3] - 2026-01-31".
    heading="## [$version]"
    if ! awk -v heading="$heading" '
        substr($0, 1, length(heading)) == heading && (length($0) == length(heading) || substr($0, length(heading) + 1, 1) == " ") { found = 1 }
        END { exit !found }' "$changelog"; then
        fail "$changelog has no '## [$version]' section."
    fi
fi

{
    echo "version=$version"
    echo "tag=$tag"
    echo "exists=$exists"
} >>"$GITHUB_OUTPUT"
