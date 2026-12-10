#!/usr/bin/env python3
"""Prove release-github's notes.sh and release.sh, run as the action runs them: the notes and the gh command.

Proved here for notes.sh, in scratch repositories: the notes list the commits since the previous
version tag, newest first, each line ended, with merges left out; the result is the same once the
new tag exists; the previous tag is the highest version, not the newest name, with a pre-release
below its release and a release following its own pre-release, and a tag that is not the released
tag's prefix followed by a version (a bare word, another prefix of any length, a prefix with no
version) is never taken; digits at the end of a prefix are read as the start of the version; with no
earlier tag the notes hold the newest fifty commits and no more, merges left out; a range holding
only a merge gets a placeholder line; and each refusal writes no output: a shallow checkout, an
empty tag, a tag that does not end in a version, and a missing notes path.

Proved here for release.sh, with a stand-in gh that records its arguments: the tag, the title (the
tag by default, another when given), the notes file and the checked-out commit as target, with the
caller's token reaching gh; assets passed in order, blank lines dropped by the split, a path with a
space kept whole and a path with a wildcard character taken literally; a missing asset, a missing
notes file and an empty tag each refused before gh is run.

The version form is written once in notes.sh and once in git-version-check's check.sh, and the two
lines are the same. Both scripts print their header on --help and do nothing else.

Not proved here: that the action's ``notes-file`` input reaches release.sh as NOTES_FILE and skips
notes.sh, which is written in action.yml as an expression only a workflow run evaluates.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import ROOT, commit, git, new_repository, outputs, run_script, step_environment  # noqa: E402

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
        self.notes = self.base / "notes.md"
        self.log = self.base / "gh.log"

    def run_notes(self, tag: str, repo: Path = None, notes: str = None):
        environment = step_environment(ACTION, "notes.sh", {"tag": tag}, {"NOTES_FILE": str(self.notes) if notes is None else notes})
        return run_script(NOTES, repo or self.repo, {**environment, "GITHUB_OUTPUT": str(self.output)})

    def subjects(self) -> list:
        return [line.rsplit(" ", 1)[0] for line in self.notes.read_text(encoding="utf-8").splitlines()]

    def assert_notes_refused(self, result, message: str) -> None:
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
        self.assertEqual(outputs(self.output), {"previous-tag": "v1.0.0", "notes-file": str(self.notes)})

    def test_notes_are_the_same_once_the_new_tag_exists(self) -> None:
        git(self.repo, "tag", "v1.0.0")
        commit(self.repo, "second")
        git(self.repo, "tag", "v1.1.0")
        self.assertEqual(self.run_notes("v1.1.0").returncode, 0)
        self.assertEqual(self.subjects(), ["- second"])
        self.assertEqual(outputs(self.output)["previous-tag"], "v1.0.0")

    def test_previous_tag_is_the_highest_version_not_the_newest_name(self) -> None:
        git(self.repo, "tag", "v1.9.0")
        commit(self.repo, "second")
        git(self.repo, "tag", "v1.10.0")
        commit(self.repo, "third")
        self.assertEqual(self.run_notes("v1.11.0").returncode, 0)
        self.assertEqual(outputs(self.output)["previous-tag"], "v1.10.0")
        self.assertEqual(self.subjects(), ["- third"])

    def test_a_pre_release_ranks_below_its_release(self) -> None:
        git(self.repo, "tag", "v1.2.3-rc.1")
        commit(self.repo, "second")
        git(self.repo, "tag", "v1.2.3")
        commit(self.repo, "third")
        self.assertEqual(self.run_notes("v1.2.4").returncode, 0)
        self.assertEqual(outputs(self.output)["previous-tag"], "v1.2.3")
        self.assertEqual(self.subjects(), ["- third"])

    def test_a_release_follows_its_own_pre_release(self) -> None:
        git(self.repo, "tag", "v1.2.2")
        commit(self.repo, "second")
        git(self.repo, "tag", "v1.2.3-rc.1")
        commit(self.repo, "third")
        self.assertEqual(self.run_notes("v1.2.3").returncode, 0)
        self.assertEqual(outputs(self.output)["previous-tag"], "v1.2.3-rc.1")
        self.assertEqual(self.subjects(), ["- third"])

    def test_tags_that_are_not_version_tags_are_never_the_previous_tag(self) -> None:
        git(self.repo, "tag", "v1.0.0")
        commit(self.repo, "second")
        for other in ("nightly", "vendor-snapshot", "release-9.0.0", "w9.0.0", "v2", "vnext", "9.9.9"):
            git(self.repo, "tag", other)
        commit(self.repo, "third")
        self.assertEqual(self.run_notes("v1.1.0").returncode, 0)
        self.assertEqual(outputs(self.output)["previous-tag"], "v1.0.0")
        self.assertEqual(self.subjects(), ["- third", "- second"])

    def test_a_tag_without_a_prefix_ignores_prefixed_and_bare_word_tags(self) -> None:
        git(self.repo, "tag", "1.0.0")
        commit(self.repo, "second")
        for other in ("nightly", "v5.0.0"):
            git(self.repo, "tag", other)
        self.assertEqual(self.run_notes("1.1.0").returncode, 0)
        self.assertEqual(outputs(self.output)["previous-tag"], "1.0.0")

    def test_without_an_earlier_tag_the_notes_list_the_history_newest_first(self) -> None:
        commit(self.repo, "second")
        self.assertEqual(self.run_notes("v1.0.0").returncode, 0)
        self.assertEqual(self.subjects(), ["- second", "- first"])
        self.assertEqual(outputs(self.output)["previous-tag"], "")
        self.assertTrue(self.notes.read_text(encoding="utf-8").endswith("\n"))

    def test_without_an_earlier_tag_the_notes_leave_merges_out(self) -> None:
        git(self.repo, "switch", "--quiet", "--create", "side")
        commit(self.repo, "on a branch", name="side.txt")
        git(self.repo, "switch", "--quiet", "main")
        commit(self.repo, "second")
        git(self.repo, "merge", "--quiet", "--no-ff", "--message", "Merge side", "side")
        self.assertEqual(self.run_notes("v1.0.0").returncode, 0)
        self.assertEqual(sorted(self.subjects()), ["- first", "- on a branch", "- second"])

    def test_digits_at_the_end_of_a_prefix_are_read_as_the_start_of_the_version(self) -> None:
        git(self.repo, "tag", "x21.0.0")
        commit(self.repo, "second")
        git(self.repo, "tag", "x30.0.0")
        commit(self.repo, "third")
        self.assertEqual(self.run_notes("x21.1.0").returncode, 0)
        self.assertEqual(outputs(self.output)["previous-tag"], "x30.0.0")
        self.assertEqual(self.subjects(), ["- third"])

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

    def test_version_form_is_the_one_git_version_check_accepts(self) -> None:
        forms = []
        for script in ("actions/release-github/notes.sh", "actions/git-version-check/check.sh"):
            text = (ROOT / script).read_text(encoding="utf-8")
            lines = [line for line in text.splitlines() if line.startswith("version_form=")]
            self.assertEqual(len(lines), 1, script)
            # Written once in this spelling; a copy spelt another way would escape this count.
            self.assertEqual(text.count("[0-9]+\\.[0-9]+\\.[0-9]+"), 1, script)
            forms.append(lines[0])
        self.assertEqual(forms[0], forms[1])

    def test_shallow_checkout_is_refused(self) -> None:
        commit(self.repo, "second")
        shallow = self.base / "shallow"
        git(self.base, "clone", "--quiet", "--depth", "1", self.repo.as_uri(), str(shallow))
        self.assert_notes_refused(self.run_notes("v1.0.0", repo=shallow), "the checkout is shallow")

    def test_empty_tag_is_refused(self) -> None:
        self.assert_notes_refused(self.run_notes(""), "tag is empty")

    def test_tag_that_does_not_end_in_a_version_is_refused(self) -> None:
        self.assert_notes_refused(self.run_notes("nightly"), "'nightly' does not end in a version of the form 1.2.3")

    def test_missing_notes_path_is_refused(self) -> None:
        self.assert_notes_refused(self.run_notes("v1.0.0", notes=""), "NOTES_FILE is empty")

    def run_release(self, inputs: dict = None, notes: str = None, arguments: tuple = ()):
        stub_dir = self.base / "bin"
        stub_dir.mkdir(exist_ok=True)
        stub = stub_dir / "gh"
        stub.write_text('#!/bin/sh\nprintf \'%s\\n\' "$GH_TOKEN" >"$GH_LOG.token"\nfor argument in "$@"; do printf \'%s\\n\' "$argument" >>"$GH_LOG"; done\n', encoding="utf-8")
        stub.chmod(0o755)
        self.notes.write_text("- a change\n", encoding="utf-8")
        given = {"tag": "v1.0.0", "github-token": "token-for-this-case", **(inputs or {})}
        environment = step_environment(ACTION, "release.sh", given, {"NOTES_FILE": str(self.notes) if notes is None else notes})
        return run_script(RELEASE, self.repo, {**environment, "GH_LOG": str(self.log)}, path=f"{stub_dir}{os.pathsep}{os.environ['PATH']}", arguments=arguments)

    def gh_arguments(self) -> list:
        return self.log.read_text(encoding="utf-8").splitlines() if self.log.exists() else []

    def assert_release_refused(self, result, message: str) -> None:
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn(f"::error::{message}", result.stderr)
        self.assertEqual(self.gh_arguments(), [])

    def test_release_is_created_for_the_tag_on_the_checked_out_commit(self) -> None:
        result = self.run_release()
        self.assertEqual(result.returncode, 0, result.stderr)
        head = git(self.repo, "rev-parse", "HEAD")
        self.assertEqual(self.gh_arguments(), ["release", "create", "v1.0.0", "--title", "v1.0.0", "--notes-file", str(self.notes), "--target", head])
        self.assertEqual(Path(f"{self.log}.token").read_text(encoding="utf-8"), "token-for-this-case\n")

    def test_title_is_used_when_given(self) -> None:
        self.assertEqual(self.run_release({"title": "First release"}).returncode, 0)
        self.assertEqual(self.gh_arguments()[3:5], ["--title", "First release"])

    def test_assets_are_passed_in_order_whole_and_literally(self) -> None:
        for name in ("one.zip", "two file.zip", "star*.zip", "other.zip"):
            (self.repo / name).write_text("x", encoding="utf-8")
        self.assertEqual(self.run_release({"assets": "one.zip\n\ntwo file.zip\nstar*.zip\n"}).returncode, 0)
        self.assertEqual(self.gh_arguments()[:6], ["release", "create", "v1.0.0", "one.zip", "two file.zip", "star*.zip"])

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
