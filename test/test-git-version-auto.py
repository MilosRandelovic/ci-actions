#!/usr/bin/env python3
"""Run git-version-auto's next.sh as the action runs it: the next version from tags and labels.

The script runs in scratch git repositories. gh is a stand-in that records its arguments and answers
a lookup of a commit's pull requests with the JSON the case stored for that commit, or an empty list;
jq is the machine's own, so the expression that reads the answer is run.

Not proved here: that GitHub answers the lookup in the shape the cases store, which only a workflow
run shows.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Iterable, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import commit, failing_git, git, new_repository, outputs, run_script, step_environment  # noqa: E402

ACTION = "git-version-auto"
SCRIPT = f"actions/{ACTION}/next.sh"
STAND_IN = """#!/bin/sh
printf '%s\\n' "$GH_TOKEN" >"$GH_LOG.token"
printf '%s\\n' "$*" >>"$GH_LOG"
[ ! -e "$GH_ANSWERS/fail" ] || exit 1
answer="$GH_ANSWERS/$(basename "$(dirname "$2")").json"
if [ -f "$answer" ]; then cat "$answer"; else echo '[]'; fi
"""


class GitVersionAutoTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="git-version-auto-")
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.repo = new_repository(self.base / "repo")
        commit(self.repo, "first")
        git(self.repo, "tag", "v1.2.3")
        self.output = self.base / "output"
        self.output.write_text("", encoding="utf-8")
        self.log = self.base / "gh.log"
        self.answers = self.base / "answers"
        self.answers.mkdir()
        stub_dir = self.base / "bin"
        stub_dir.mkdir()
        (stub_dir / "gh").write_text(STAND_IN, encoding="utf-8")
        (stub_dir / "gh").chmod(0o755)
        self.path = f"{stub_dir}{os.pathsep}{os.environ['PATH']}"

    def merged(self, message: str, *labels: str) -> str:
        """Commit and store the merged pull request the stand-in gives for that commit; return the commit."""
        commit(self.repo, message)
        head = git(self.repo, "rev-parse", "HEAD")
        pull = {"number": 7, "merged_at": "2026-12-26T00:00:00Z", "labels": [{"name": label} for label in labels]}
        (self.answers / f"{head}.json").write_text(json.dumps([pull]), encoding="utf-8")
        return head

    def run_next(self, repo: Optional[Path] = None, arguments: Iterable[str] = (), failing_subcommand: Optional[str] = None) -> subprocess.CompletedProcess:
        environment = step_environment(ACTION, "next.sh", {"github-token": "token-for-this-case"})
        runner = {"GITHUB_REPOSITORY": "owner/name", "GITHUB_OUTPUT": str(self.output), "GH_LOG": str(self.log), "GH_ANSWERS": str(self.answers)}
        path = self.path if failing_subcommand is None else f"{self.base / 'bin'}{os.pathsep}{failing_git(self.base / 'failing', failing_subcommand)}"
        return run_script(SCRIPT, repo or self.repo, {**environment, **runner}, path=path, arguments=arguments)

    def lookups(self) -> List[str]:
        return self.log.read_text(encoding="utf-8").splitlines() if self.log.exists() else []

    def assert_next(self, version: str) -> None:
        result = self.run_next()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(outputs(self.output), {"version": version, "tag": f"v{version}", "skip": "false"})

    def assert_skipped(self) -> subprocess.CompletedProcess:
        result = self.run_next()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(outputs(self.output), {"skip": "true"})
        return result

    def assert_refused(self, result: subprocess.CompletedProcess, message: str) -> None:
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn(f"::error::{message}", result.stderr)
        self.assertEqual(self.output.read_text(encoding="utf-8"), "")

    def test_patch_label_bumps_the_patch(self) -> None:
        self.merged("fix", "semver:patch")
        self.assert_next("1.2.4")

    def test_minor_label_bumps_the_minor_and_clears_the_patch(self) -> None:
        # A latest tag with a zero major part, as a repository that starts at v0.1.0 has.
        git(self.repo, "tag", "--delete", "v1.2.3")
        git(self.repo, "tag", "v0.1.2")
        self.merged("feature", "semver:minor")
        self.assert_next("0.2.0")

    def test_major_label_bumps_the_major_and_clears_the_rest(self) -> None:
        self.merged("break", "semver:major")
        self.assert_next("2.0.0")

    def test_pull_request_without_a_semver_label_is_minor(self) -> None:
        self.merged("feature", "documentation")
        self.assert_next("1.3.0")

    def test_highest_label_among_the_pull_requests_wins_wherever_it_is(self) -> None:
        self.merged("fix", "semver:patch")
        self.merged("break", "semver:major")
        self.merged("feature", "semver:minor")
        self.assert_next("2.0.0")

    def test_patch_beside_none_is_a_patch(self) -> None:
        self.merged("docs", "semver:none")
        self.merged("fix", "semver:patch")
        self.merged("more docs", "semver:none")
        self.assert_next("1.2.4")

    def test_every_pull_request_labelled_none_is_skipped(self) -> None:
        self.merged("docs", "semver:none")
        self.merged("more docs", "bug", "semver:none")
        self.assert_skipped()

    def test_none_beside_another_semver_label_takes_the_other(self) -> None:
        self.merged("fix", "semver:none", "semver:patch")
        self.assert_next("1.2.4")

    def test_label_that_only_starts_like_a_semver_label_is_not_one(self) -> None:
        self.merged("feature", "semver:nonexistent", "not-semver:major")
        self.assert_next("1.3.0")

    def test_label_that_only_starts_like_minor_does_not_raise_a_patch(self) -> None:
        self.merged("fix", "semver:minority", "semver:patch")
        self.assert_next("1.2.4")

    def test_label_that_only_starts_like_patch_is_not_one(self) -> None:
        self.merged("feature", "semver:patchwork")
        self.assert_next("1.3.0")

    def test_highest_label_on_one_pull_request_wins(self) -> None:
        self.merged("break", "semver:patch", "semver:minor", "semver:major")
        self.assert_next("2.0.0")

    def test_minor_beside_patch_on_one_pull_request_is_minor(self) -> None:
        self.merged("feature", "semver:patch", "semver:minor")
        self.assert_next("1.3.0")

    def test_commit_without_a_pull_request_beside_none_is_skipped(self) -> None:
        self.merged("docs", "semver:none")
        commit(self.repo, "pushed directly")
        self.assert_skipped()

    def test_commit_without_a_pull_request_does_not_lower_a_major(self) -> None:
        self.merged("break", "semver:major")
        commit(self.repo, "pushed directly")
        self.assert_next("2.0.0")

    def test_commit_without_a_pull_request_does_not_raise_a_patch(self) -> None:
        self.merged("fix", "semver:patch")
        commit(self.repo, "pushed directly")
        self.assert_next("1.2.4")

    def test_commits_without_a_pull_request_alone_are_skipped(self) -> None:
        commit(self.repo, "pushed directly")
        head = git(self.repo, "rev-parse", "HEAD")
        self.assertIn(f"Commit {head} has no merged pull request", self.assert_skipped().stdout)

    def test_pull_request_that_was_not_merged_does_not_count(self) -> None:
        self.merged("docs", "semver:none")
        commit(self.repo, "picked from an open pull request")
        head = git(self.repo, "rev-parse", "HEAD")
        still_open = {"merged_at": None, "labels": [{"name": "semver:major"}]}
        (self.answers / f"{head}.json").write_text(json.dumps([still_open]), encoding="utf-8")
        self.assert_skipped()

    def test_highest_label_among_the_merged_pull_requests_of_one_commit_counts(self) -> None:
        commit(self.repo, "fix")
        head = git(self.repo, "rev-parse", "HEAD")
        still_open = {"merged_at": None, "labels": [{"name": "semver:major"}]}
        merged = {"merged_at": "2026-12-26T00:00:00Z", "labels": [{"name": "semver:patch"}]}
        # A pull request with no semver label counts as minor by itself, whatever the others carry.
        merged_later = {"merged_at": "2026-12-26T01:00:00Z", "labels": []}
        merged_last = {"merged_at": "2026-12-26T02:00:00Z", "labels": [{"name": "semver:patch"}]}
        (self.answers / f"{head}.json").write_text(json.dumps([still_open, merged, merged_later, merged_last]), encoding="utf-8")
        self.assert_next("1.3.0")

    def test_latest_tag_is_the_highest_plain_version_tag(self) -> None:
        git(self.repo, "tag", "v10.0.0")
        for other in ("v9.0.0", "v10.1.0-rc.1", "v11", "11.0.0", "web-v11.0.0", "nightly", "v20261224", "v11.01.0"):
            git(self.repo, "tag", other)
        self.merged("fix", "semver:patch")
        self.assert_next("10.0.1")

    def test_only_the_first_parent_line_since_the_tag_is_looked_up(self) -> None:
        git(self.repo, "switch", "--quiet", "--create", "side")
        commit(self.repo, "on a branch", name="side.txt")
        git(self.repo, "switch", "--quiet", "main")
        git(self.repo, "merge", "--quiet", "--no-ff", "--message", "Merge side", "side")
        merge = git(self.repo, "rev-parse", "HEAD")
        (self.answers / f"{merge}.json").write_text(json.dumps([{"merged_at": "2026-12-26T00:00:00Z", "labels": [{"name": "semver:patch"}]}]), encoding="utf-8")
        self.assert_next("1.2.4")
        self.assertEqual(self.lookups(), [f"api repos/owner/name/commits/{merge}/pulls"])
        self.assertEqual(Path(f"{self.log}.token").read_text(encoding="utf-8"), "token-for-this-case\n")

    def test_commit_that_is_already_tagged_is_refused(self) -> None:
        self.assert_refused(self.run_next(), "the checked-out commit is already released as v1.2.3")
        self.assertEqual(self.lookups(), [])

    def test_commit_the_latest_tag_does_not_lead_to_is_refused(self) -> None:
        self.merged("fix", "semver:patch")
        git(self.repo, "tag", "v1.2.4")
        git(self.repo, "switch", "--quiet", "--detach", "v1.2.3")
        commit(self.repo, "an older line")
        self.assert_refused(self.run_next(), "v1.2.4 does not lead to the checked-out commit")

    def test_repository_without_a_plain_version_tag_is_refused(self) -> None:
        git(self.repo, "tag", "--delete", "v1.2.3")
        git(self.repo, "tag", "v1.2.3-rc.1")
        self.merged("fix", "semver:patch")
        self.assert_refused(self.run_next(), "no tag of the form v1.2.3")

    def test_shallow_checkout_is_refused(self) -> None:
        self.merged("fix", "semver:patch")
        shallow = self.base / "shallow"
        git(self.base, "clone", "--quiet", "--depth", "1", f"file://{self.repo}", str(shallow))
        self.assert_refused(self.run_next(repo=shallow), "the checkout is shallow")

    def test_tags_that_cannot_be_listed_give_no_version(self) -> None:
        self.merged("fix", "semver:patch")
        self.assert_refused(self.run_next(failing_subcommand="tag"), "cannot list the tags")

    def test_failed_lookup_is_refused_and_gives_no_version(self) -> None:
        head = self.merged("fix", "semver:patch")
        (self.answers / "fail").write_text("", encoding="utf-8")
        self.assert_refused(self.run_next(), f"cannot look up the pull request of commit {head}")

    def test_answer_that_is_not_json_is_refused_and_gives_no_version(self) -> None:
        head = self.merged("fix", "semver:patch")
        (self.answers / f"{head}.json").write_text("<html>", encoding="utf-8")
        self.assert_refused(self.run_next(), f"cannot read the pull request of commit {head}")

    def test_help_prints_the_header_and_does_nothing(self) -> None:
        result = self.run_next(arguments=("--help",))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Usage: next.sh", result.stdout)
        self.assertEqual(self.output.read_text(encoding="utf-8"), "")
        self.assertEqual(self.lookups(), [])


if __name__ == "__main__":
    unittest.main()
