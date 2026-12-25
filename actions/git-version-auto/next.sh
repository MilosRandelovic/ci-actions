#!/bin/sh
# Work out the next version from the latest v1.2.3 tag and the labels of the merged pull requests.
#
# The version is not written in the repository: it is the latest tag of the form v1.2.3, bumped by
# the highest semver label among the pull requests merged since that tag. semver:major, semver:minor
# and semver:patch name the part to bump, and a pull request with none of them counts as minor.
# semver:none marks a pull request that releases nothing: when every commit since the tag came from
# such a pull request there is nothing to release, and skip is true. A pull request that carries
# semver:none beside another semver label takes the other one. A commit pushed without a pull
# request names no part to bump but stops a skip, so a range of only such commits is a minor release.
#
# Only the commits on the first-parent line since the tag are looked up, one request each, so a
# merged branch counts once, as its merge or squash commit, and a pull request merged into another
# pull request's branch counts through that other one's labels. When a commit lists several merged
# pull requests, the first listed is read. A tag with a suffix, such as v1.2.3-rc.1,
# is never the latest tag, because there is no part of it to bump. The checked-out commit must come
# after the latest tag: a commit that is already tagged, or that the tag does not lead to, is
# refused, so a re-run of an old release cannot publish old code as the next version. Needs a
# checkout with full history and tags (fetch-depth: 0), and gh and jq, which a hosted runner has and
# a job container may not. POSIX sh, because it also runs in job containers that have no bash; CI
# runs it under dash.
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
latest_tag=$(printf '%s\n' "$tags" | grep -E '^v[0-9]+\.[0-9]+\.[0-9]+$' | head -n 1)
[ -n "$latest_tag" ] || fail "no tag of the form v1.2.3 to derive the next version from; create the first one by hand"

git merge-base --is-ancestor "$latest_tag" HEAD || fail "$latest_tag does not lead to the checked-out commit, so this is not the next release"
commits=$(git rev-list --first-parent "$latest_tag..HEAD") || fail "cannot list the commits since $latest_tag"
[ -n "$commits" ] || fail "the checked-out commit is already released as $latest_tag"

# A pull request's level: 3 major, 2 minor, 1 patch, 0 none. The highest one seen is the release's,
# and -1 means no pull request was found yet.
level=-1
direct_push=false
for commit in $commits; do
    # Assigned before it is read, so that a failed lookup stops the step.
    pulls=$(gh api "repos/${GITHUB_REPOSITORY:-}/commits/$commit/pulls") || fail "cannot look up the pull request of commit $commit"
    # A line that says a merged pull request was found, then one line per label it carries.
    labels=$(printf '%s\n' "$pulls" | jq -r '[.[] | select(.merged_at != null)][0] | select(. != null) | "merged", .labels[].name') ||
        fail "cannot read the pull request of commit $commit"
    if [ -z "$labels" ]; then
        direct_push=true
        continue
    fi
    if printf '%s\n' "$labels" | grep -Fqx 'semver:major'; then
        pull_level=3
    elif printf '%s\n' "$labels" | grep -Fqx 'semver:minor'; then
        pull_level=2
    elif printf '%s\n' "$labels" | grep -Fqx 'semver:patch'; then
        pull_level=1
    elif printf '%s\n' "$labels" | grep -Fqx 'semver:none'; then
        pull_level=0
    else
        pull_level=2
    fi
    if [ "$pull_level" -gt "$level" ]; then
        level=$pull_level
    fi
done

if [ "$level" -eq 0 ] && [ "$direct_push" = "false" ]; then
    echo "Every commit since $latest_tag is from a pull request labelled semver:none, so there is nothing to release."
    echo "skip=true" >>"$GITHUB_OUTPUT"
    exit 0
fi

IFS=. read -r major minor patch <<VERSION
${latest_tag#v}
VERSION
case "$level" in
    3) version="$((major + 1)).0.0" ;;
    1) version="$major.$minor.$((patch + 1))" ;;
    # Minor, commits with no pull request alone, and semver:none pull requests beside a commit with
    # no pull request.
    *) version="$major.$((minor + 1)).0" ;;
esac

echo "The latest tag is $latest_tag and the next version is $version."
{
    echo "version=$version"
    echo "tag=v$version"
    echo "skip=false"
} >>"$GITHUB_OUTPUT"
