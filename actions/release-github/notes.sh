#!/bin/sh
# Write release notes: one line per commit since the previous version tag, merges left out.
#
# A version tag is v followed by a version of the form 1.2.3; other tags (nightly, a vendor
# snapshot, another prefix) are ignored, and the released tag must be a version tag. The previous
# tag is the highest version tag other than the one being released, with a pre-release such as
# 1.2.3-rc.1 ranked below 1.2.3, so the notes are the same whether this runs before or after the new
# tag is created. With no previous tag the notes hold the newest fifty commits, since a first
# release would otherwise list the whole history. Needs a checkout with full history and tags
# (fetch-depth: 0). POSIX sh, because it also runs in job containers that have no bash; CI runs it
# under dash.
#
# Usage: notes.sh
# Reads from the environment:
#   TAG            the tag being released, v followed by a version
#   RUNNER_TEMP    the runner's temporary directory, where release-notes.md is written
#   GITHUB_OUTPUT  file the notes-file output is appended to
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
# RUNNER_TEMP is read here, in the shell, so that in a job container it is the directory as the
# container sees it.
[ -n "${RUNNER_TEMP:-}" ] || fail "RUNNER_TEMP is empty; the runner sets it to its temporary directory"
notes_file="$RUNNER_TEMP/release-notes.md"

if [ "$(git rev-parse --is-shallow-repository)" = "true" ]; then
    fail "the checkout is shallow; check out with fetch-depth: 0 so the notes can reach the previous tag"
fi

# The form is written once, in the file beside the action directories, which git-version-check's
# check.sh reads too, so a tag that action made is always one this script accepts.
version_form=$(cat "$(dirname "$0")/../version-form") || fail "cannot read the version form beside the action directories"
if ! printf '%s\n' "$tag" | grep -Eq "^v$version_form"; then
    fail "'$tag' is not v followed by a version of the form 1.2.3"
fi

# Listed before the pipeline, whose status is awk's alone, so that a failure of git stops the step.
tags=$(git -c versionsort.suffix=- tag -l --sort=-version:refname) || fail "cannot list the tags"
# The form reaches awk through the environment, where its backslashes are not read as escapes.
previous_tag=$(printf '%s\n' "$tags" | VERSION_FORM="^v$version_form" awk -v released="$tag" '
    $0 != released && $0 ~ ENVIRON["VERSION_FORM"] { print; exit }')

if [ -n "$previous_tag" ]; then
    git log --no-merges --pretty=tformat:"- %s %h" "${previous_tag}..HEAD" >"$notes_file"
    if [ ! -s "$notes_file" ]; then
        echo "- No changes besides merges since ${previous_tag}." >"$notes_file"
    fi
else
    git log --no-merges --pretty=tformat:"- %s %h" -50 >"$notes_file"
fi

echo "notes-file=$notes_file" >>"$GITHUB_OUTPUT"
