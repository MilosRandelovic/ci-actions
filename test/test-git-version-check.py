#!/usr/bin/env python3
"""Prove what git-version-check reads, decides and refuses, run as its action runs it.

Each case gives values for the action's inputs; the script's environment is built from the env block
of action.yml, so an input left out takes its declared default. Proved here: the version read from a
file by a pattern, a pattern holding a slash among them, the first of two matching lines, and from a
command; the tag formed with the default prefix, another one and none; a free tag reported as not
existing; an existing tag failing by default and reported under 'report'; a tag that exists only on
origin found by the fetch, and an origin that cannot be reached, or whose tag of a name points
elsewhere than the one here, failing; the changelog check passing on the bare heading and on a
heading followed by a date, and failing without the section, on a heading that only contains the
version, and without the file; and each refusal, which writes no output: a command with a file, a
command with a pattern alone, no source, a file with no pattern, a missing file, a pattern that
matches nothing, a pattern whose capture is empty, a pattern with no capture group, a command that
fails, a command that prints two lines, a value with text after the version, a value with text
before it, a value that is not a version, and an existing-tag value that is neither word; and --help
printing the header and reading nothing.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import commit, git, new_repository, outputs, run_script, step_environment  # noqa: E402

ACTION = "git-version-check"
SCRIPT = f"actions/{ACTION}/check.sh"
FROM_FILE = {"version-file": "common.sh", "version-pattern": '^SHORT_VERSION="(.*)"$'}


class GitVersionCheckTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="version-check-")
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.repo = new_repository(self.base / "repo")
        (self.repo / "common.sh").write_text('NAME="thing"\nSHORT_VERSION="1.4.2"\n', encoding="utf-8")
        commit(self.repo, "first")
        self.output = self.base / "output"
        self.output.write_text("", encoding="utf-8")

    def check(self, inputs: dict):
        environment = step_environment(ACTION, "check.sh", inputs)
        return run_script(SCRIPT, self.repo, {**environment, "GITHUB_OUTPUT": str(self.output)})

    def from_file(self, **more: str):
        return self.check({**FROM_FILE, **{key.replace("_", "-"): value for key, value in more.items()}})

    def assert_fails(self, result, message: str) -> None:
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn("::error::", result.stderr)
        self.assertIn(message, result.stderr)
        self.assertEqual(self.output.read_text(encoding="utf-8"), "")

    def test_version_from_a_file_with_the_default_prefix(self) -> None:
        result = self.from_file()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(outputs(self.output), {"version": "1.4.2", "tag": "v1.4.2", "exists": "false"})

    def test_pattern_may_hold_a_slash(self) -> None:
        (self.repo / "meta.txt").write_text("release/version: 2.0.1\n", encoding="utf-8")
        result = self.check({"version-file": "meta.txt", "version-pattern": "^release/version: (.*)$"})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(outputs(self.output)["version"], "2.0.1")

    def test_first_of_two_matching_lines_is_the_version(self) -> None:
        (self.repo / "two.txt").write_text("version: 3.0.0\nversion: 2.0.0\n", encoding="utf-8")
        result = self.check({"version-file": "two.txt", "version-pattern": "^version: (.*)$"})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(outputs(self.output)["version"], "3.0.0")

    def test_version_from_a_command(self) -> None:
        result = self.check({"version-command": "echo 3.1.0-beta.1"})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(outputs(self.output)["tag"], "v3.1.0-beta.1")

    def test_other_prefix_and_no_prefix(self) -> None:
        self.assertEqual(self.from_file(tag_prefix="release-").returncode, 0)
        self.assertEqual(outputs(self.output)["tag"], "release-1.4.2")
        self.output.write_text("", encoding="utf-8")
        self.assertEqual(self.from_file(tag_prefix="").returncode, 0)
        self.assertEqual(outputs(self.output)["tag"], "1.4.2")

    def test_existing_tag_fails_by_default(self) -> None:
        git(self.repo, "tag", "v1.4.2")
        self.assert_fails(self.from_file(), "Tag v1.4.2 already exists. Bump the version before merging.")

    def test_existing_tag_is_reported_when_asked(self) -> None:
        git(self.repo, "tag", "v1.4.2")
        result = self.from_file(existing_tag="report")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(outputs(self.output)["exists"], "true")

    def test_tag_only_on_origin_is_found(self) -> None:
        origin = self.base / "origin.git"
        git(self.base, "clone", "--quiet", "--bare", str(self.repo), str(origin))
        git(origin, "tag", "v1.4.2")
        git(self.repo, "remote", "add", "origin", str(origin))
        self.assert_fails(self.from_file(), "Tag v1.4.2 already exists.")

    def test_unreachable_origin_fails(self) -> None:
        git(self.repo, "remote", "add", "origin", str(self.base / "nowhere.git"))
        self.assert_fails(self.from_file(), "cannot fetch tags from origin")

    def test_tag_that_points_elsewhere_than_origins_fails_the_fetch(self) -> None:
        origin = self.base / "origin.git"
        git(self.base, "clone", "--quiet", "--bare", str(self.repo), str(origin))
        git(origin, "tag", "v0.9.0")
        commit(self.repo, "second")
        git(self.repo, "tag", "v0.9.0")
        git(self.repo, "remote", "add", "origin", str(origin))
        self.assert_fails(self.from_file(), "cannot fetch tags from origin; it is unreachable, or a tag here points elsewhere than its tag there")

    def test_changelog_with_the_bare_heading_passes(self) -> None:
        (self.repo / "CHANGELOG.md").write_text("# Changelog\n\n## [1.4.2]\n\n- A change\n", encoding="utf-8")
        self.assertEqual(self.from_file(changelog="CHANGELOG.md").returncode, 0)

    def test_changelog_heading_followed_by_a_date_passes(self) -> None:
        (self.repo / "CHANGELOG.md").write_text("# Changelog\n\n## [1.4.2] - 2026-01-31\n", encoding="utf-8")
        self.assertEqual(self.from_file(changelog="CHANGELOG.md").returncode, 0)

    def test_changelog_without_the_section_fails(self) -> None:
        (self.repo / "CHANGELOG.md").write_text("# Changelog\n\n## [1.4.1]\n", encoding="utf-8")
        self.assert_fails(self.from_file(changelog="CHANGELOG.md"), "CHANGELOG.md has no '## [1.4.2]' section.")

    def test_changelog_heading_that_only_contains_the_version_fails(self) -> None:
        (self.repo / "CHANGELOG.md").write_text("## [1.4.2]rc\n### ## [1.4.2]\nSee ## [1.4.2] below\n", encoding="utf-8")
        self.assert_fails(self.from_file(changelog="CHANGELOG.md"), "CHANGELOG.md has no '## [1.4.2]' section.")

    def test_missing_changelog_fails(self) -> None:
        self.assert_fails(self.from_file(changelog="CHANGELOG.md"), "changelog CHANGELOG.md does not exist")

    def test_command_with_a_file_is_refused(self) -> None:
        self.assert_fails(self.check({"version-command": "echo 1.0.0", "version-file": "common.sh"}), "not both")

    def test_command_with_a_pattern_alone_is_refused(self) -> None:
        self.assert_fails(self.check({"version-command": "echo 1.0.0", "version-pattern": "(.*)"}), "not both")

    def test_no_source_is_refused(self) -> None:
        self.assert_fails(self.check({}), "give version-command, or version-file with version-pattern")

    def test_file_without_a_pattern_is_refused(self) -> None:
        self.assert_fails(self.check({"version-file": "common.sh"}), "version-file needs version-pattern")

    def test_missing_file_is_refused(self) -> None:
        self.assert_fails(self.check({"version-file": "absent.sh", "version-pattern": "(.*)"}), "version-file absent.sh does not exist")

    def test_pattern_matching_nothing_is_refused(self) -> None:
        self.assert_fails(self.check({"version-file": "common.sh", "version-pattern": '^LONG_VERSION="(.*)"$'}), "version-pattern matched nothing in common.sh")

    def test_pattern_capturing_nothing_is_refused(self) -> None:
        (self.repo / "empty.sh").write_text('SHORT_VERSION=""\n', encoding="utf-8")
        result = self.check({"version-file": "empty.sh", "version-pattern": '^SHORT_VERSION="(.*)"$'})
        self.assert_fails(result, "matched a line in empty.sh and captured no version from it")

    def test_pattern_without_a_capture_group_is_refused(self) -> None:
        self.assert_fails(self.check({"version-file": "common.sh", "version-pattern": "^SHORT_VERSION=.*$"}), "it needs one capture group around the version")

    def test_failing_command_is_refused(self) -> None:
        self.assert_fails(self.check({"version-command": "exit 3"}), "version-command failed")

    def test_command_printing_two_lines_is_refused(self) -> None:
        for command in ("echo 1.2.3; echo tag=v9.9.9", "echo banner; echo 1.2.3"):
            with self.subTest(command=command):
                self.assert_fails(self.check({"version-command": command}), "version-command printed more than one line")

    def test_text_after_the_version_is_refused(self) -> None:
        self.assert_fails(self.check({"version-command": "echo 1.2.3 extra"}), "is not a version of the form 1.2.3")

    def test_text_before_the_version_is_refused(self) -> None:
        self.assert_fails(self.check({"version-command": "echo v1.2.3"}), "'v1.2.3' is not a version of the form 1.2.3")

    def test_value_that_is_not_a_version_is_refused(self) -> None:
        self.assert_fails(self.check({"version-command": "echo program 1.2"}), "is not a version of the form 1.2.3")

    def test_unknown_existing_tag_value_is_refused(self) -> None:
        self.assert_fails(self.from_file(existing_tag="skip"), "it must be 'fail' or 'report'")

    def test_help_prints_the_header_and_reads_nothing(self) -> None:
        result = run_script(SCRIPT, self.repo, {"GITHUB_OUTPUT": str(self.output)}, arguments=["--help"])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Usage: check.sh", result.stdout)
        self.assertEqual(self.output.read_text(encoding="utf-8"), "")


if __name__ == "__main__":
    unittest.main()
