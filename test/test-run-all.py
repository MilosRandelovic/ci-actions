#!/usr/bin/env python3
"""Prove the runner fails on nothing and on a failing script, and names the script that failed.

The runner is pointed at a scratch directory with CI_ACTIONS_TEST_DIR. Proved here: a directory with
no validate-*.py or test-*.py fails; a directory whose scripts all pass succeeds; a failing script
fails the run and is named, while the passing one beside it still runs; a file that is neither a
test nor a validator is not run, whether it lacks the name or the .py ending.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RUNNER = Path(__file__).resolve().parent / "run-all.py"


class RunAllTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="run-all-")
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)

    def script(self, name: str, body: str) -> None:
        (self.directory / name).write_text(body, encoding="utf-8")

    def run_all(self) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(RUNNER)], capture_output=True, text=True, check=False,
            env={**os.environ, "CI_ACTIONS_TEST_DIR": str(self.directory)},
        )

    def test_no_scripts_is_a_failure(self) -> None:
        self.script("helpers.py", "raise SystemExit(0)\n")
        result = self.run_all()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("no validate-*.py or test-*.py found", result.stderr)

    def test_passing_scripts_succeed(self) -> None:
        self.script("test-one.py", "print('ran one')\n")
        self.script("validate-two.py", "print('ran two')\n")
        result = self.run_all()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("ran one", result.stdout)
        self.assertIn("ran two", result.stdout)

    def test_failing_script_fails_the_run_and_is_named(self) -> None:
        self.script("test-bad.py", "raise SystemExit(1)\n")
        self.script("test-good.py", "print('ran good')\n")
        result = self.run_all()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("failed: test-bad.py", result.stderr)
        self.assertIn("ran good", result.stdout)

    def test_other_files_are_not_run(self) -> None:
        self.script("test-one.py", "print('ran one')\n")
        self.script("helpers.py", "raise SystemExit(1)\n")
        self.script("test-notes.txt", "raise SystemExit(1)\n")
        self.assertEqual(self.run_all().returncode, 0)


if __name__ == "__main__":
    unittest.main()
