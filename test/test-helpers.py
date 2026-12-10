#!/usr/bin/env python3
"""Prove the helpers the script tests rest on, since a wrong helper makes every case above it lie.

Proved here: ``step_environment`` gives a case's value for an input and the declared default for one
the case leaves out; it refuses an input the action does not declare, a script no step runs, a step
variable the action sets from an undeclared input, a variable set from something other than an input
that the test did not supply, and a default that is not written as text; ``run_script`` passes PATH
and HOME and nothing else of the caller's environment, and git run through it reads no user
configuration, even one in the HOME it is given, and a PATH passed to it is the only one the script
searches; ``outputs`` reads key and value pairs and keeps an equals sign inside a value; an input
declared with no body has an empty default.

Not proved here: ``git`` raising on a failed command, ``base_environment`` falling back to ``/``
when HOME is unset, and ``step_environment`` refusing a script that two steps run.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import helpers  # noqa: E402

ACTION = """name: Example
description: Example
inputs:
  first:
    description: First
    default: one
  second:
    description: Second
runs:
  using: composite
  steps:
    - shell: sh
      env:
        FIRST: ${{ inputs.first }}
        SECOND: ${{ inputs.second }}
        ELSEWHERE: ${{ runner.temp }}/file
      run: sh "$GITHUB_ACTION_PATH/work.sh"
"""


class HelpersTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="helpers-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        (self.root / "actions" / "example").mkdir(parents=True)
        self.write(ACTION)

    def write(self, text: str) -> None:
        (self.root / "actions" / "example" / "action.yml").write_text(text, encoding="utf-8")

    def environment(self, inputs: dict, other: dict = None, script: str = "work.sh") -> dict:
        return helpers.step_environment("example", script, inputs, other, root=self.root)

    def test_case_value_and_declared_default(self) -> None:
        self.assertEqual(self.environment({"second": "two"}, {"ELSEWHERE": "/tmp/x"}), {"FIRST": "one", "SECOND": "two", "ELSEWHERE": "/tmp/x"})

    def test_input_without_default_is_empty(self) -> None:
        self.assertEqual(self.environment({}, {"ELSEWHERE": "x"})["SECOND"], "")

    def test_undeclared_input_is_refused(self) -> None:
        with self.assertRaisesRegex(KeyError, "declares no input third"):
            self.environment({"third": "3"}, {"ELSEWHERE": "x"})

    def test_script_no_step_runs_is_refused(self) -> None:
        with self.assertRaisesRegex(LookupError, "0 steps that run other.sh"):
            self.environment({}, {"ELSEWHERE": "x"}, script="other.sh")

    def test_step_passing_an_undeclared_input_is_refused(self) -> None:
        self.write(ACTION.replace("${{ inputs.second }}", "${{ inputs.secnd }}"))
        with self.assertRaisesRegex(KeyError, "passes input secnd, which it does not declare"):
            self.environment({}, {"ELSEWHERE": "x"})

    def test_unsupplied_other_variable_is_refused(self) -> None:
        with self.assertRaisesRegex(KeyError, "sets ELSEWHERE"):
            self.environment({})

    def test_input_declared_with_no_body_has_an_empty_default(self) -> None:
        self.write(ACTION.replace("  second:\n    description: Second\n", "  second:\n"))
        self.assertEqual(self.environment({}, {"ELSEWHERE": "x"})["SECOND"], "")

    def test_default_that_is_not_text_is_refused(self) -> None:
        self.write(ACTION.replace("    default: one\n", "    default: true\n"))
        with self.assertRaisesRegex(TypeError, "gives input first the default True"):
            self.environment({}, {"ELSEWHERE": "x"})

    def test_run_script_passes_only_path_and_home(self) -> None:
        script = self.root / "print-environment.sh"
        marker = "CI_ACTIONS_LEAK_PROBE"
        os.environ[marker] = "leaked"
        self.addCleanup(os.environ.pop, marker, None)
        script.write_text("#!/bin/sh\nenv\n", encoding="utf-8")
        result = helpers.run_script(str(script), self.root, {"GIVEN": "yes"})
        names = {line.split("=", 1)[0] for line in result.stdout.splitlines()}
        self.assertNotIn(marker, names)
        self.assertTrue({"PATH", "HOME", "GIVEN"} <= names, names)

    def test_run_script_searches_only_the_path_it_is_given(self) -> None:
        tools = self.root / "tools"
        tools.mkdir()
        tool = tools / "marker-tool"
        tool.write_text("#!/bin/sh\necho from-the-given-path\n", encoding="utf-8")
        tool.chmod(0o755)
        script = self.root / "call-tool.sh"
        script.write_text("#!/bin/sh\nmarker-tool\ncommand -v git || echo no-git\n", encoding="utf-8")
        result = helpers.run_script(str(script), self.root, {}, path=str(tools))
        self.assertEqual(result.stdout.split(), ["from-the-given-path", "no-git"])

    def test_git_reads_no_user_configuration(self) -> None:
        home = self.root / "home"
        home.mkdir()
        (home / ".gitconfig").write_text("[versionsort]\n\tsuffix = -planted\n", encoding="utf-8")
        script = self.root / "read-setting.sh"
        script.write_text("#!/bin/sh\ngit config --get versionsort.suffix || echo unset\n", encoding="utf-8")
        result = helpers.run_script(str(script), self.root, {"HOME": str(home)})
        self.assertEqual(result.stdout.strip(), "unset")

    def test_outputs_keeps_an_equals_sign_in_a_value(self) -> None:
        file = self.root / "output"
        file.write_text("tag=v1.2.3\nnote=a=b\n\n", encoding="utf-8")
        self.assertEqual(helpers.outputs(file), {"tag": "v1.2.3", "note": "a=b"})


if __name__ == "__main__":
    unittest.main()
