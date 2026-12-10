#!/usr/bin/env python3
"""Prove sync.sh, check-kind.sh and read-version.sh, the short scripts of three actions, run as their actions run them.

Proved here for setup-python's sync.sh, with a stand-in uv that records its arguments: no group
gives a locked sync alone; one group and two groups are passed in order, each behind --group, still
locked; a group spelt as a wildcard is passed as written, not expanded; --help prints the header and
runs nothing. Proved here for homebrew-tap-pr's check-kind.sh: formula, which is also the action's
default, and cask are accepted; any other word and an empty value are refused with the script's own
error; --help prints the header. Proved here for setup-flutter's read-version.sh, with the machine's
own jq: with no version given, which is the action's default, the one pinned in .fvmrc is the
output; a version given wins, with or without the file; a missing .fvmrc, one with no flutter key
and one whose flutter value is empty are refused with no output written, and so is a read with no
jq on the PATH; --help prints the header and writes no output.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import outputs, run_script, step_environment  # noqa: E402

SYNC = "actions/setup-python/sync.sh"
KIND = "actions/homebrew-tap-pr/check-kind.sh"
VERSION = "actions/setup-flutter/read-version.sh"


class SmallScriptTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="small-scripts-")
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.log = self.base / "uv.log"
        stub_dir = self.base / "bin"
        stub_dir.mkdir()
        stub = stub_dir / "uv"
        stub.write_text('#!/bin/sh\necho "$*" >>"$UV_LOG"\n', encoding="utf-8")
        stub.chmod(0o755)
        self.path = f"{stub_dir}{os.pathsep}{os.environ['PATH']}"

    def sync(self, inputs: dict, arguments: tuple = ()):
        environment = step_environment("setup-python", "sync.sh", inputs)
        return run_script(SYNC, self.base, {**environment, "UV_LOG": str(self.log)}, path=self.path, arguments=arguments)

    def uv_calls(self) -> list:
        return self.log.read_text(encoding="utf-8").splitlines() if self.log.exists() else []

    def test_no_group_is_a_locked_sync_alone(self) -> None:
        self.assertEqual(self.sync({}).returncode, 0)
        self.assertEqual(self.uv_calls(), ["sync --locked"])

    def test_groups_are_passed_in_order(self) -> None:
        self.assertEqual(self.sync({"groups": "dev"}).returncode, 0)
        self.assertEqual(self.sync({"groups": "dev docs"}).returncode, 0)
        self.assertEqual(self.uv_calls(), ["sync --locked --group dev", "sync --locked --group dev --group docs"])

    def test_wildcard_group_is_not_expanded(self) -> None:
        (self.base / "a-file").write_text("x", encoding="utf-8")
        self.assertEqual(self.sync({"groups": "*"}).returncode, 0)
        self.assertEqual(self.uv_calls(), ["sync --locked --group *"])

    def test_sync_help_runs_nothing(self) -> None:
        result = self.sync({"groups": "dev"}, arguments=("--help",))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Usage: sync.sh", result.stdout)
        self.assertEqual(self.uv_calls(), [])

    def kind(self, inputs: dict, arguments: tuple = ()):
        given = {"token": "unused", "tag": "v1.0.0", **inputs}
        return run_script(KIND, self.base, step_environment("homebrew-tap-pr", "check-kind.sh", given), arguments=arguments)

    def test_formula_by_default_and_cask_are_accepted(self) -> None:
        for inputs in ({}, {"kind": "formula"}, {"kind": "cask"}):
            with self.subTest(inputs=inputs):
                self.assertEqual(self.kind(inputs).returncode, 0)

    def test_other_kinds_are_refused(self) -> None:
        for value in ("casks", "Formula", ""):
            with self.subTest(kind=value):
                result = self.kind({"kind": value})
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(f"::error::kind is '{value}'; it must be 'formula' or 'cask'", result.stderr)

    def test_kind_help_prints_the_header(self) -> None:
        result = self.kind({"kind": "nonsense"}, arguments=("--help",))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Usage: check-kind.sh", result.stdout)

    def version(self, inputs: dict, fvmrc: str = None, arguments: tuple = ()):
        project = self.base / "project"
        project.mkdir(exist_ok=True)
        if fvmrc is not None:
            (project / ".fvmrc").write_text(fvmrc, encoding="utf-8")
        self.output = self.base / "output"
        self.output.write_text("", encoding="utf-8")
        environment = step_environment("setup-flutter", "read-version.sh", inputs)
        return run_script(VERSION, project, {**environment, "GITHUB_OUTPUT": str(self.output)}, arguments=arguments)

    def test_version_pinned_in_fvmrc_is_read_by_default(self) -> None:
        result = self.version({}, fvmrc='{\n  "flutter": "3.41.2"\n}\n')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(outputs(self.output), {"version": "3.41.2"})

    def test_version_given_wins_with_or_without_fvmrc(self) -> None:
        for fvmrc in (None, '{"flutter": "3.41.2"}'):
            with self.subTest(fvmrc=fvmrc):
                self.assertEqual(self.version({"flutter-version": "3.50.0"}, fvmrc=fvmrc).returncode, 0)
                self.assertEqual(outputs(self.output), {"version": "3.50.0"})

    def test_missing_fvmrc_is_refused(self) -> None:
        result = self.version({})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("::error::no .fvmrc here and no flutter-version given", result.stderr)
        self.assertEqual(self.output.read_text(encoding="utf-8"), "")

    def test_fvmrc_without_a_flutter_version_is_refused(self) -> None:
        for fvmrc in ('{"flavors": {}}', '{"flutter": ""}', '{"flutter": 3}'):
            with self.subTest(fvmrc=fvmrc):
                result = self.version({}, fvmrc=fvmrc)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("::error::.fvmrc holds no flutter version", result.stderr)
                self.assertEqual(self.output.read_text(encoding="utf-8"), "")

    def test_version_help_prints_the_header(self) -> None:
        result = self.version({}, arguments=("--help",))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Usage: read-version.sh", result.stdout)
        self.assertEqual(self.output.read_text(encoding="utf-8"), "")

    def test_reading_fvmrc_without_jq_is_refused(self) -> None:
        self.assertEqual(self.version({}, fvmrc='{"flutter": "3.41.2"}').returncode, 0)
        self.output.write_text("", encoding="utf-8")
        empty = self.base / "empty"
        empty.mkdir()
        environment = step_environment("setup-flutter", "read-version.sh", {})
        result = run_script(VERSION, self.base / "project", {**environment, "GITHUB_OUTPUT": str(self.output)}, path=str(empty))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("::error::.fvmrc holds no flutter version", result.stderr)
        self.assertEqual(self.output.read_text(encoding="utf-8"), "")


if __name__ == "__main__":
    unittest.main()
