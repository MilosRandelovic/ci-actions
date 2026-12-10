#!/bin/sh
# Write release notes: one line per commit since the previous version tag, merges left out.
#
# A version tag is the released tag's own prefix followed by a version of the form 1.2.3; other tags
# (nightly, a vendor snapshot, another prefix) are ignored. The prefix is the text before the
# longest such version the tag ends in, so digits at the end of a prefix are read as the start of
# the version: app21.2.3 has the prefix app and the version 21.2.3. The previous tag is the highest
# such tag other than the one being released, with a pre-release such as 1.2.3-rc.1 ranked below
# 1.2.3, so the notes are the same whether this runs before or after the new tag is created. With no
# previous tag the notes hold the newest fifty commits, since a first release would otherwise list
# the whole history. Needs a checkout with full history and tags (fetch-depth: 0). POSIX sh, because
# it also runs in job containers that have no bash; CI runs it under dash.
#
# Usage: notes.sh
# Reads from the environment:
#   TAG            the tag being released, a prefix followed by a version
#   NOTES_FILE     where the notes are written
#   GITHUB_OUTPUT  file the previous-tag and notes-file outputs are appended to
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
notes_file=${NOTES_FILE:-}
[ -n "$tag" ] || fail "tag is empty"
[ -n "$notes_file" ] || fail "NOTES_FILE is empty"

if [ "$(git rev-parse --is-shallow-repository)" = "true" ]; then
    fail "the checkout is shallow; check out with fetch-depth: 0 so the notes can reach the previous tag"
fi

# The same form git-version-check accepts; test_version_form_is_the_one_git_version_check_accepts
# holds the two scripts to one expression.
version_form='[0-9]+\.[0-9]+\.[0-9]+([-+][0-9A-Za-z.+-]+)?$'
prefix=$(printf '%s\n' "$tag" | sed -E "s/$version_form//")
if [ "$prefix" = "$tag" ]; then
    fail "'$tag' does not end in a version of the form 1.2.3"
fi

# The form reaches awk through the environment, where its backslashes are not read as escapes.
previous_tag=$(git -c versionsort.suffix=- tag -l --sort=-version:refname | VERSION_FORM="^$version_form" awk -v prefix="$prefix" -v released="$tag" '
    $0 != released && substr($0, 1, length(prefix)) == prefix && substr($0, length(prefix) + 1) ~ ENVIRON["VERSION_FORM"] { print; exit }')

if [ -n "$previous_tag" ]; then
    git log --no-merges --pretty=tformat:"- %s %h" "${previous_tag}..HEAD" >"$notes_file"
    if [ ! -s "$notes_file" ]; then
        echo "- No changes besides merges since ${previous_tag}." >"$notes_file"
    fi
else
    git log --no-merges --pretty=tformat:"- %s %h" -50 >"$notes_file"
fi

{
    echo "previous-tag=$previous_tag"
    echo "notes-file=$notes_file"
} >>"$GITHUB_OUTPUT"
