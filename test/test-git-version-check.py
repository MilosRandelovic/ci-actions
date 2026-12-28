#!/usr/bin/env python3
"""Run git-version-check's check.sh as its action runs it, in a scratch git repository.

Each case gives values for the action's inputs; the script's environment is built from the env block
of action.yml, so an input left out takes its declared default.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Dict, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import commit, git, new_repository, outputs, run_script, step_environment  # noqa: E402

ACTION = "git-version-check"
SCRIPT = f"actions/{ACTION}/check.sh"
COMMAND = {"version-command": "cat VERSION"}


class GitVersionCheckTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="version-check-")
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.repo = new_repository(self.base / "repo")
        (self.repo / "VERSION").write_text("1.4.2\n", encoding="utf-8")
        commit(self.repo, "first")
        self.output = self.base / "output"
        self.output.write_text("", encoding="utf-8")

    def check(self, inputs: Dict[str, str]) -> subprocess.CompletedProcess:
        environment = step_environment(ACTION, "check.sh", inputs)
        return run_script(SCRIPT, self.repo, {**environment, "GITHUB_OUTPUT": str(self.output)})

    def check_version(self, existing_tag: Optional[str] = None) -> subprocess.CompletedProcess:
        return self.check(COMMAND if existing_tag is None else {**COMMAND, "existing-tag": existing_tag})

    def assert_fails(self, result: subprocess.CompletedProcess, message: str) -> None:
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn("::error::", result.stderr)
        self.assertIn(message, result.stderr)
        self.assertEqual(self.output.read_text(encoding="utf-8"), "")

    def test_command_gives_the_tag_of_the_version_it_prints(self) -> None:
        result = self.check_version()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(outputs(self.output), {"tag": "v1.4.2", "exists": "false"})

    def test_version_may_carry_a_suffix(self) -> None:
        result = self.check({"version-command": "echo 3.1.0-beta.1"})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(outputs(self.output)["tag"], "v3.1.0-beta.1")

    def test_existing_tag_fails_by_default(self) -> None:
        git(self.repo, "tag", "v1.4.2")
        self.assert_fails(self.check_version(), "Tag v1.4.2 already exists. A change that is to be released needs a new version")

    def test_existing_tag_is_reported_when_asked(self) -> None:
        git(self.repo, "tag", "v1.4.2")
        result = self.check_version(existing_tag="report")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(outputs(self.output)["exists"], "true")

    def test_tag_only_on_origin_is_found(self) -> None:
        origin = self.base / "origin.git"
        git(self.base, "clone", "--quiet", "--bare", str(self.repo), str(origin))
        git(origin, "tag", "v1.4.2")
        git(self.repo, "remote", "add", "origin", str(origin))
        self.assert_fails(self.check_version(), "Tag v1.4.2 already exists")

    def test_unreachable_origin_fails(self) -> None:
        git(self.repo, "remote", "add", "origin", str(self.base / "nowhere.git"))
        self.assert_fails(self.check_version(), "cannot fetch tags from origin")

    def test_directory_outside_a_repository_is_refused(self) -> None:
        plain = self.base / "plain"
        plain.mkdir()
        environment = step_environment(ACTION, "check.sh", {"version-command": "echo 1.4.2"})
        # The ceiling keeps git from finding a repository above the scratch directory.
        result = run_script(SCRIPT, plain, {**environment, "GITHUB_OUTPUT": str(self.output), "GIT_CEILING_DIRECTORIES": str(self.base)})
        self.assert_fails(result, "cannot read a git repository in")

    def test_tag_that_points_elsewhere_than_origins_fails_the_fetch(self) -> None:
        origin = self.base / "origin.git"
        git(self.base, "clone", "--quiet", "--bare", str(self.repo), str(origin))
        git(origin, "tag", "v0.9.0")
        commit(self.repo, "second")
        git(self.repo, "tag", "v0.9.0")
        git(self.repo, "remote", "add", "origin", str(origin))
        self.assert_fails(self.check_version(), "cannot fetch tags from origin; it is unreachable, or a tag here points elsewhere than its tag there")

    def test_no_command_is_refused(self) -> None:
        self.assert_fails(self.check({}), "version-command is empty")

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
        # The second is what a program that fails ahead of a pipe leaves: no output and a passing command.
        for command in ("echo 1.2", "false | cat"):
            with self.subTest(command=command):
                self.assert_fails(self.check({"version-command": command}), "is not a version of the form 1.2.3")

    def test_unknown_existing_tag_value_is_refused(self) -> None:
        self.assert_fails(self.check_version(existing_tag="skip"), "it must be 'fail' or 'report'")

    def test_help_prints_the_header_and_reads_nothing(self) -> None:
        result = run_script(SCRIPT, self.repo, {"GITHUB_OUTPUT": str(self.output)}, arguments=["--help"])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Usage: check.sh", result.stdout)
        self.assertEqual(self.output.read_text(encoding="utf-8"), "")


if __name__ == "__main__":
    unittest.main()
