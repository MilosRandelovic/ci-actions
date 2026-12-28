#!/bin/sh
# Work out the next version from the latest v1.2.3 tag and the labels of the merged pull requests.
#
# The version is not written in the repository: it is the latest tag of the form v1.2.3, bumped by
# the highest semver label among the pull requests merged since that tag. The git-version-auto
# section of the README holds the rule for each label, for a pull request with no semver label and
# for a commit pushed without a pull request. When nothing since the tag asks for a release, skip
# is true and no version is given.
#
# Only the commits on the first-parent line since the tag are looked up, one request each, so a
# branch merged by a merge or squash commit is looked up once. A pull request merged into another
# pull request's branch counts through that other one's labels, unless GitHub lists both on one
# commit: when a commit lists several merged pull requests, the highest label among them counts,
# because GitHub does not say in what order it lists them.
#
# A tag with a suffix, such as v1.2.3-rc.1, is never the latest tag, because there is no part of it
# to bump, and neither is one with a leading zero in a part, such as v1.010.0, because the shell
# reads a number with a leading zero as octal.
#
# The checked-out commit must come after the latest tag: a commit that already carries the latest
# tag, or that the tag does not lead to, is refused, so a re-run of an old release cannot publish
# old code as the next version.
#
# Needs a checkout with full history and tags (fetch-depth: 0), and gh and jq, which a hosted runner
# has and a job container may not.
#
# POSIX sh, because it also runs in job containers that have no bash; CI runs it under dash.
#
# Usage: next.sh
# Reads from the environment:
#   GH_TOKEN           token for gh, which may read pull requests
#   GITHUB_REPOSITORY  owner/name of the repository, which the runner sets
#   GITHUB_OUTPUT      file the version, tag and skip outputs are appended to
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

if [ "$(git rev-parse --is-shallow-repository)" = "true" ]; then
    fail "the checkout is shallow; check out with fetch-depth: 0 so the commits since the latest tag can be read"
fi

# Listed before the pipeline, whose status is head's alone, so that a failure of git stops the step.
tags=$(git tag -l --sort=-version:refname) || fail "cannot list the tags"
latest_tag=$(printf '%s\n' "$tags" | grep -E '^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$' | head -n 1)
[ -n "$latest_tag" ] || fail "no tag of the form v1.2.3 to derive the next version from; create the first one by hand"

# Exit status 1 is a tag that does not lead to the commit; any other failure says nothing about it.
status=0
git merge-base --is-ancestor "$latest_tag" HEAD || status=$?
[ "$status" -le 1 ] || fail "cannot tell whether $latest_tag leads to the checked-out commit; git merge-base exited with status $status"
[ "$status" -eq 0 ] || fail "$latest_tag does not lead to the checked-out commit, so this is not the next release"
commits=$(git rev-list --first-parent "$latest_tag..HEAD") || fail "cannot list the commits since $latest_tag"
[ -n "$commits" ] || fail "the checked-out commit is already released as $latest_tag"

# A commit's level: 3 major, 2 minor, 1 patch, 0 none. The highest one seen is the release's.
level=0
for commit in $commits; do
    # Assigned before it is read, so that a failed lookup stops the step.
    pulls=$(gh api "repos/${GITHUB_REPOSITORY:-}/commits/$commit/pulls") || fail "cannot look up the pull request of commit $commit"
    # Each merged pull request the commit lists is levelled by itself, one with no semver label as
    # minor, and the highest level is the commit's. Nothing is printed when it lists none.
    commit_level=$(printf '%s\n' "$pulls" | jq -r '
        [.[] | select(.merged_at != null) | [.labels[].name] |
            if any(. == "semver:major") then 3
            elif any(. == "semver:minor") then 2
            elif any(. == "semver:patch") then 1
            elif any(. == "semver:none") then 0
            else 2 end] | max // empty') ||
        fail "cannot read the pull request of commit $commit"
    # A commit with no merged pull request counts as one labelled semver:none. The line names it,
    # so that a skip can be traced to a commit GitHub listed no pull request for.
    if [ -z "$commit_level" ]; then
        echo "Commit $commit has no merged pull request, so it counts as semver:none."
        continue
    fi
    if [ "$commit_level" -gt "$level" ]; then
        level=$commit_level
    fi
done

if [ "$level" -eq 0 ]; then
    echo "Every commit since $latest_tag is from a pull request labelled semver:none or from no pull request, so there is nothing to release."
    echo "skip=true" >>"$GITHUB_OUTPUT"
    exit 0
fi

IFS=. read -r major minor patch <<VERSION
${latest_tag#v}
VERSION
case "$level" in
    3) version="$((major + 1)).0.0" ;;
    2) version="$major.$((minor + 1)).0" ;;
    1) version="$major.$minor.$((patch + 1))" ;;
esac

echo "The latest tag is $latest_tag and the next version is $version."
{
    echo "version=$version"
    echo "tag=v$version"
    echo "skip=false"
} >>"$GITHUB_OUTPUT"
