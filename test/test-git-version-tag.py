#!/usr/bin/env python3
"""Prove git-version-tag tags the checked-out commit, pushes it and never moves a tag.

Run as the action runs it, against a scratch repository with a bare origin. Proved here: the tag is
created on HEAD, lightweight, and arrives on origin at the same commit; the repository's own
identity settings are left alone; a tag that exists only on origin, on an older commit, fails the
step and stays where it was; each refusal is the script's own and leaves origin without the tag: an
empty tag, a name git does not accept, and a tag that exists locally; --help prints the header and
creates nothing.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import commit, git, new_repository, run_script, step_environment  # noqa: E402

ACTION = "git-version-tag"
SCRIPT = f"actions/{ACTION}/tag.sh"


class GitVersionTagTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="version-tag-")
        self.addCleanup(self.temporary.cleanup)
        base = Path(self.temporary.name)
        self.repo = new_repository(base / "repo")
        commit(self.repo, "first")
        self.origin = base / "origin.git"
        git(base, "clone", "--quiet", "--bare", str(self.repo), str(self.origin))
        git(self.repo, "remote", "add", "origin", str(self.origin))

    def tag(self, tag: str, *arguments: str):
        return run_script(SCRIPT, self.repo, step_environment(ACTION, "tag.sh", {"tag": tag}), arguments=arguments)

    def origin_tags(self) -> str:
        return git(self.origin, "tag", "-l")

    def assert_refused(self, tag: str, message: str) -> None:
        result = self.tag(tag)
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn(f"::error::{message}", result.stderr)
        self.assertEqual(self.origin_tags(), "")

    def test_tag_is_created_on_head_lightweight_and_pushed(self) -> None:
        result = self.tag("v1.0.0")
        self.assertEqual(result.returncode, 0, result.stderr)
        head = git(self.repo, "rev-parse", "HEAD")
        self.assertEqual(git(self.repo, "rev-parse", "v1.0.0"), head)
        self.assertEqual(git(self.origin, "rev-parse", "v1.0.0"), head)
        self.assertEqual(git(self.origin, "cat-file", "-t", "v1.0.0"), "commit")

    def test_identity_settings_are_left_alone(self) -> None:
        self.tag("v1.0.0")
        settings = git(self.repo, "config", "--local", "--list").splitlines()
        self.assertEqual([line for line in settings if line.startswith("user.")], [])

    def test_tag_on_origin_is_not_moved(self) -> None:
        old = git(self.repo, "rev-parse", "HEAD")
        git(self.origin, "tag", "v1.0.0", old)
        commit(self.repo, "second")
        result = self.tag("v1.0.0")
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertEqual(git(self.origin, "rev-parse", "v1.0.0"), old)

    def test_empty_tag_is_refused(self) -> None:
        self.assert_refused("", "tag is empty")

    def test_invalid_name_is_refused(self) -> None:
        self.assert_refused("v1..0", "'v1..0' is not a valid tag name")

    def test_existing_local_tag_is_refused(self) -> None:
        git(self.repo, "tag", "v1.0.0")
        self.assert_refused("v1.0.0", "Tag v1.0.0 already exists.")

    def test_help_creates_nothing(self) -> None:
        result = self.tag("v1.0.0", "--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Usage: tag.sh", result.stdout)
        self.assertEqual(git(self.repo, "tag", "-l"), "")


if __name__ == "__main__":
    unittest.main()
