#!/usr/bin/env python3
"""Run release-github's notes.sh and release.sh as the action runs them: the notes and the gh command.

notes.sh runs in scratch git repositories, with the test's own directory as the runner's temporary
one; release.sh gets a stand-in gh that records its arguments.

Not proved here: that the action's ``notes-file`` input reaches release.sh as NOTES_FILE and skips
notes.sh, or that the path notes.sh outputs reaches release.sh, each of which is written in
action.yml as an expression only a workflow run evaluates.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Dict, Iterable, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import commit, failing_git, git, new_repository, outputs, run_script, step_environment  # noqa: E402

ACTION = "release-github"
NOTES = f"actions/{ACTION}/notes.sh"
RELEASE = f"actions/{ACTION}/release.sh"


class ReleaseGithubTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="release-github-")
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.repo = new_repository(self.base / "repo")
        commit(self.repo, "first")
        self.output = self.base / "output"
        self.output.write_text("", encoding="utf-8")
        self.notes = self.base / "release-notes.md"
        self.log = self.base / "gh.log"

    def run_notes(self, tag: str, repo: Optional[Path] = None, runner_temp: Optional[str] = None, path: Optional[str] = None, changelog: Optional[str] = None) -> subprocess.CompletedProcess:
        inputs = {"tag": tag} if changelog is None else {"tag": tag, "changelog": changelog}
        environment = step_environment(ACTION, "notes.sh", inputs)
        runner = {"RUNNER_TEMP": str(self.base) if runner_temp is None else runner_temp, "GITHUB_OUTPUT": str(self.output)}
        return run_script(NOTES, repo or self.repo, {**environment, **runner}, path=path)

    def subjects(self) -> List[str]:
        return [line.rsplit(" ", 1)[0] for line in self.notes.read_text(encoding="utf-8").splitlines()]

    def assert_notes_refused(self, result: subprocess.CompletedProcess, message: str) -> None:
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn(f"::error::{message}", result.stderr)
        self.assertEqual(self.output.read_text(encoding="utf-8"), "")

    def test_notes_list_commits_since_the_previous_tag_without_merges(self) -> None:
        git(self.repo, "tag", "v1.0.0")
        commit(self.repo, "second")
        git(self.repo, "switch", "--quiet", "--create", "side")
        commit(self.repo, "on a branch", name="side.txt")
        git(self.repo, "switch", "--quiet", "main")
        commit(self.repo, "third")
        git(self.repo, "merge", "--quiet", "--no-ff", "--message", "Merge side", "side")
        result = self.run_notes("v1.1.0")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(sorted(self.subjects()), ["- on a branch", "- second", "- third"])
        self.assertTrue(self.notes.read_text(encoding="utf-8").endswith("\n"))
        self.assertEqual(outputs(self.output), {"notes-file": str(self.notes)})

    def test_notes_are_the_same_once_the_new_tag_exists(self) -> None:
        git(self.repo, "tag", "v1.0.0")
        commit(self.repo, "second")
        git(self.repo, "tag", "v1.1.0")
        self.assertEqual(self.run_notes("v1.1.0").returncode, 0)
        self.assertEqual(self.subjects(), ["- second"])

    def test_previous_tag_is_the_highest_version_not_the_nearest_tag_or_the_newest_name(self) -> None:
        git(self.repo, "tag", "v1.10.0")
        commit(self.repo, "second")
        git(self.repo, "tag", "v1.9.0")
        commit(self.repo, "third")
        self.assertEqual(self.run_notes("v1.11.0").returncode, 0)
        self.assertEqual(self.subjects(), ["- third", "- second"])

    def test_a_pre_release_ranks_below_its_release(self) -> None:
        git(self.repo, "tag", "v1.2.3-rc.1")
        commit(self.repo, "second")
        git(self.repo, "tag", "v1.2.3")
        commit(self.repo, "third")
        self.assertEqual(self.run_notes("v1.2.4").returncode, 0)
        self.assertEqual(self.subjects(), ["- third"])

    def test_a_release_follows_its_own_pre_release(self) -> None:
        git(self.repo, "tag", "v1.2.2")
        commit(self.repo, "second")
        git(self.repo, "tag", "v1.2.3-rc.1")
        commit(self.repo, "third")
        self.assertEqual(self.run_notes("v1.2.3").returncode, 0)
        self.assertEqual(self.subjects(), ["- third"])

    def test_tags_that_are_not_version_tags_are_never_the_previous_tag(self) -> None:
        git(self.repo, "tag", "v1.0.0")
        commit(self.repo, "second")
        for other in ("nightly", "vendor-snapshot", "release-9.0.0", "w9.0.0", "v2", "vnext", "9.9.9", "web-v9.0.0", "v20261224"):
            git(self.repo, "tag", other)
        commit(self.repo, "third")
        self.assertEqual(self.run_notes("v1.1.0").returncode, 0)
        self.assertEqual(self.subjects(), ["- third", "- second"])

    def test_without_an_earlier_tag_the_notes_list_the_history_newest_first(self) -> None:
        commit(self.repo, "second")
        self.assertEqual(self.run_notes("v1.0.0").returncode, 0)
        self.assertEqual(self.subjects(), ["- second", "- first"])
        self.assertTrue(self.notes.read_text(encoding="utf-8").endswith("\n"))

    def test_without_an_earlier_tag_the_notes_leave_merges_out(self) -> None:
        git(self.repo, "switch", "--quiet", "--create", "side")
        commit(self.repo, "on a branch", name="side.txt")
        git(self.repo, "switch", "--quiet", "main")
        commit(self.repo, "second")
        git(self.repo, "merge", "--quiet", "--no-ff", "--message", "Merge side", "side")
        self.assertEqual(self.run_notes("v1.0.0").returncode, 0)
        self.assertEqual(sorted(self.subjects()), ["- first", "- on a branch", "- second"])

    def test_without_an_earlier_tag_the_notes_stop_at_fifty_commits(self) -> None:
        for number in range(2, 54):
            commit(self.repo, f"commit {number}")
        self.assertEqual(self.run_notes("v1.0.0").returncode, 0)
        subjects = self.subjects()
        self.assertEqual(len(subjects), 50)
        self.assertEqual(subjects[0], "- commit 53")
        self.assertEqual(subjects[-1], "- commit 4")

    def test_a_range_with_only_a_merge_gets_a_placeholder(self) -> None:
        git(self.repo, "switch", "--quiet", "--create", "side")
        commit(self.repo, "on a branch", name="side.txt")
        git(self.repo, "tag", "v1.0.1")
        git(self.repo, "switch", "--quiet", "main")
        git(self.repo, "merge", "--quiet", "--no-ff", "--message", "Merge side", "side")
        self.assertEqual(self.run_notes("v1.0.2").returncode, 0)
        self.assertEqual(self.notes.read_text(encoding="utf-8"), "- No changes besides merges since v1.0.1.\n")

    def test_shallow_checkout_is_refused(self) -> None:
        commit(self.repo, "second")
        shallow = self.base / "shallow"
        git(self.base, "clone", "--quiet", "--depth", "1", self.repo.as_uri(), str(shallow))
        self.assert_notes_refused(self.run_notes("v1.0.0", repo=shallow), "the checkout is shallow")

    def test_empty_tag_is_refused(self) -> None:
        self.assert_notes_refused(self.run_notes(""), "tag is empty")

    def test_tag_that_is_not_v_and_a_version_is_refused(self) -> None:
        for tag in ("nightly", "1.2.3", "app-v1.2.3"):
            with self.subTest(tag=tag):
                self.assert_notes_refused(self.run_notes(tag), f"'{tag}' is not v followed by a version of the form 1.2.3")

    def test_tags_that_cannot_be_listed_stop_the_notes(self) -> None:
        git(self.repo, "tag", "v1.0.0")
        commit(self.repo, "second")
        result = self.run_notes("v1.1.0", path=failing_git(self.base / "failing", "tag"))
        self.assert_notes_refused(result, "cannot list the tags")
        self.assertFalse(self.notes.exists())

    def test_commits_that_cannot_be_listed_stop_the_notes(self) -> None:
        git(self.repo, "tag", "v1.0.0")
        commit(self.repo, "second")
        result = self.run_notes("v1.1.0", path=failing_git(self.base / "failing", "log"))
        # Stopped by set -e, so there is no ::error:: line to look for; the empty notes file shows git log was reached.
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertEqual(self.output.read_text(encoding="utf-8"), "")
        self.assertEqual(self.notes.read_text(encoding="utf-8"), "")

    def write_changelog(self, text: str) -> None:
        (self.repo / "CHANGELOG.md").write_text(text, encoding="utf-8")
        git(self.repo, "add", "CHANGELOG.md")
        git(self.repo, "commit", "--quiet", "--message", "Change the changelog")

    def changelog_notes(self, tag: str) -> str:
        result = self.run_notes(tag, changelog="CHANGELOG.md")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(outputs(self.output), {"notes-file": str(self.notes)})
        return self.notes.read_text(encoding="utf-8")

    def test_changelog_notes_are_the_entries_added_since_the_previous_tag(self) -> None:
        self.write_changelog("# Changelog\n\nThe intro.\n\n## 2026-01-01\n\n- Released.\n- Moved.\n")
        git(self.repo, "tag", "v1.0.0")
        self.write_changelog("# Changelog\n\nA new intro.\n\n## 2026-01-03\n\n- Newest \\n & `code`.\n  - Its detail.\n\n## 2026-01-02\n\n- Moved.\n- Older.\n\n## 2026-01-01\n\n- Released.\n")
        self.assertEqual(self.changelog_notes("v1.1.0"), "- Newest \\n & `code`.\n  - Its detail.\n- Older.\n")

    def test_changelog_the_previous_tag_does_not_have_is_all_new(self) -> None:
        git(self.repo, "tag", "v1.0.0")
        self.write_changelog("# Changelog\n\n## 2026-01-01\n\n- First entry.\n")
        self.assertEqual(self.changelog_notes("v1.1.0"), "- First entry.\n")

    def test_changelog_with_no_new_entry_leaves_the_notes_to_the_commits(self) -> None:
        self.write_changelog("# Changelog\n\n## 2026-01-01\n\n- Released.\n")
        git(self.repo, "tag", "v1.0.0")
        commit(self.repo, "second")
        self.changelog_notes("v1.0.1")
        self.assertEqual(self.subjects(), ["- second"])

    def test_missing_changelog_is_refused(self) -> None:
        self.assert_notes_refused(self.run_notes("v1.0.0", changelog="absent.md"), "the changelog absent.md does not exist")

    def test_empty_runner_temp_is_refused(self) -> None:
        self.assert_notes_refused(self.run_notes("v1.0.0", runner_temp=""), "RUNNER_TEMP is empty")

    def run_release(self, inputs: Optional[Dict[str, str]] = None, notes: Optional[str] = None, arguments: Iterable[str] = ()) -> subprocess.CompletedProcess:
        stub_dir = self.base / "bin"
        stub_dir.mkdir(exist_ok=True)
        stub = stub_dir / "gh"
        stub.write_text('#!/bin/sh\nprintf \'%s\\n\' "$GH_TOKEN" >"$GH_LOG.token"\nfor argument in "$@"; do printf \'%s\\n\' "$argument" >>"$GH_LOG"; done\n', encoding="utf-8")
        stub.chmod(0o755)
        self.notes.write_text("- a change\n", encoding="utf-8")
        given = {"tag": "v1.0.0", "github-token": "token-for-this-case", **(inputs or {})}
        environment = step_environment(ACTION, "release.sh", given, {"NOTES_FILE": str(self.notes) if notes is None else notes})
        return run_script(RELEASE, self.repo, {**environment, "GH_LOG": str(self.log)}, path=f"{stub_dir}{os.pathsep}{os.environ['PATH']}", arguments=arguments)

    def gh_arguments(self) -> List[str]:
        return self.log.read_text(encoding="utf-8").splitlines() if self.log.exists() else []

    def assert_release_refused(self, result: subprocess.CompletedProcess, message: str) -> None:
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn(f"::error::{message}", result.stderr)
        self.assertEqual(self.gh_arguments(), [])

    def test_release_is_created_for_the_tag_on_the_checked_out_commit(self) -> None:
        result = self.run_release()
        self.assertEqual(result.returncode, 0, result.stderr)
        head = git(self.repo, "rev-parse", "HEAD")
        self.assertEqual(self.gh_arguments(), ["release", "create", "v1.0.0", "--title", "v1.0.0", "--notes-file", str(self.notes), "--target", head])
        self.assertEqual(Path(f"{self.log}.token").read_text(encoding="utf-8"), "token-for-this-case\n")

    def test_assets_are_passed_in_order_whole_and_literally(self) -> None:
        for name in ("one.zip", "two file.zip", "star*.zip", "starfish.zip"):
            (self.repo / name).write_text("x", encoding="utf-8")
        self.assertEqual(self.run_release({"assets": "one.zip\n\ntwo file.zip\nstar*.zip\n"}).returncode, 0)
        self.assertEqual(self.gh_arguments()[:7], ["release", "create", "v1.0.0", "one.zip", "two file.zip", "star*.zip", "--title"])

    def test_wildcard_that_names_no_file_is_refused_not_expanded(self) -> None:
        (self.repo / "one.zip").write_text("x", encoding="utf-8")
        self.assert_release_refused(self.run_release({"assets": "*.zip"}), "asset *.zip does not exist")

    def test_missing_asset_is_refused_before_gh_runs(self) -> None:
        self.assert_release_refused(self.run_release({"assets": "absent.zip"}), "asset absent.zip does not exist")

    def test_missing_notes_file_is_refused_before_gh_runs(self) -> None:
        self.assert_release_refused(self.run_release(notes=str(self.base / "absent.md")), "the notes file")

    def test_empty_tag_is_refused_before_gh_runs(self) -> None:
        self.assert_release_refused(self.run_release({"tag": ""}), "tag is empty")

    def test_help_prints_each_header_and_does_nothing(self) -> None:
        notes = run_script(NOTES, self.repo, {"GITHUB_OUTPUT": str(self.output)}, arguments=["--help"])
        self.assertEqual(notes.returncode, 0, notes.stderr)
        self.assertIn("Usage: notes.sh", notes.stdout)
        self.assertEqual(self.output.read_text(encoding="utf-8"), "")
        release = self.run_release(arguments=("--help",))
        self.assertEqual(release.returncode, 0, release.stderr)
        self.assertIn("Usage: release.sh", release.stdout)
        self.assertEqual(self.gh_arguments(), [])


if __name__ == "__main__":
    unittest.main()
