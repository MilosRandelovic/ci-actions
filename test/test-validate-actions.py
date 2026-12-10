#!/usr/bin/env python3
"""Prove each check of the action validator on a scratch copy of the repository.

Every case copies the actions, the examples, the workflows and the README into a temporary
directory, plants one defect, points the validator at the copy with CI_ACTIONS_ROOT and expects its
message, a non-zero exit and no traceback. The clean copy passes.

For an action: no action directory and no actions directory, a missing action.yml, a missing name, a
missing description, a runs.using other than composite, no steps, an input and an output with no
description, a command with no shell, an expression in a command, a script that does not exist
(named with and without braces), a script that is not executable, and a used action with no version
or an empty one.

For an example: an expression in a command, a used action with no version, a reference to an action
that does not exist, an action no example uses and an action used only in a comment.

For the repository's own workflow: an expression in a command and a used action with no version.

For the README: a table missing a row and a row for no directory.

Not proved here: that a plain file under ``actions/`` is skipped, the ``step <n>`` label an unnamed
step of an action gets, and the validator's fallbacks for a missing key (a job with no steps, an
input or output with no body, an action with no runs or steps, a workflow with no jobs).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VALIDATOR = ROOT / "test" / "validate-actions.py"


class ValidateActionsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="ci-actions-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        shutil.copytree(ROOT / "actions", self.root / "actions")
        shutil.copytree(ROOT / "actions-examples", self.root / "actions-examples")
        shutil.copytree(ROOT / ".github", self.root / ".github")
        shutil.copy(ROOT / "README.md", self.root / "README.md")

    def run_validator(self) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(VALIDATOR)], capture_output=True, text=True, check=False,
            env={**os.environ, "CI_ACTIONS_ROOT": str(self.root)},
        )

    def replace(self, relative: str, old: str, new: str) -> None:
        path = self.root / relative
        text = path.read_text(encoding="utf-8")
        self.assertEqual(text.count(old), 1, f"{old!r} in {relative}")
        path.write_text(text.replace(old, new), encoding="utf-8")

    def write(self, relative: str, text: str) -> None:
        (self.root / relative).write_text(text, encoding="utf-8")

    def assert_rejected(self, message: str) -> None:
        result = self.run_validator()
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn(message, result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def assert_passes(self) -> None:
        result = self.run_validator()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_clean_copy_passes(self) -> None:
        self.assert_passes()

    # Actions

    def test_no_action_directory(self) -> None:
        shutil.rmtree(self.root / "actions")
        (self.root / "actions").mkdir()
        self.assert_rejected("actions/: holds no action directory")

    def test_no_actions_directory(self) -> None:
        shutil.rmtree(self.root / "actions")
        self.assert_rejected("actions/: holds no action directory")

    def test_missing_action_file(self) -> None:
        (self.root / "actions/setup-go/action.yml").unlink()
        self.assert_rejected("setup-go: has no action.yml")

    def test_missing_name(self) -> None:
        self.replace("actions/setup-go/action.yml", "name: Set up Go\n", "")
        self.assert_rejected("setup-go: has no name")

    def test_missing_description(self) -> None:
        self.replace("actions/setup-shellcheck/action.yml", "description: Make shellcheck available on the runner or in the job's container, installing it only when it is missing\n", "")
        self.assert_rejected("setup-shellcheck: has no description")

    def test_not_composite(self) -> None:
        self.replace("actions/setup-node/action.yml", "using: composite", "using: node24")
        self.assert_rejected("setup-node: runs.using is 'node24', not 'composite'")

    def test_no_steps(self) -> None:
        self.write("actions/setup-shellcheck/action.yml", "name: Set up shellcheck\ndescription: Make it available\nruns:\n  using: composite\n  steps: []\n")
        self.assert_rejected("setup-shellcheck: has no steps")

    def test_input_without_description(self) -> None:
        self.replace("actions/git-version-tag/action.yml", "    description: Tag to create, such as v1.2.3\n", "")
        self.assert_rejected("git-version-tag: input tag has no description")

    def test_output_without_description(self) -> None:
        self.replace("actions/git-version-check/action.yml", "    description: The version, such as 1.2.3\n", "")
        self.assert_rejected("git-version-check: output version has no description")

    def test_command_without_shell(self) -> None:
        self.replace("actions/setup-shellcheck/action.yml", "      shell: sh\n", "")
        self.assert_rejected("setup-shellcheck: 'Install shellcheck when it is missing' runs a command without naming its shell")

    def test_expression_in_command(self) -> None:
        self.replace("actions/git-version-tag/action.yml", 'run: sh "$GITHUB_ACTION_PATH/tag.sh"', 'run: TAG="${{ inputs.tag }}" sh "$GITHUB_ACTION_PATH/tag.sh"')
        self.assert_rejected("git-version-tag: 'Create and push the tag' has an expression in its command")

    def test_missing_script(self) -> None:
        (self.root / "actions/git-version-tag/tag.sh").unlink()
        self.assert_rejected("git-version-tag: 'Create and push the tag' runs tag.sh, which does not exist")

    def test_missing_script_named_with_braces(self) -> None:
        self.replace("actions/git-version-tag/action.yml", '"$GITHUB_ACTION_PATH/tag.sh"', '"${GITHUB_ACTION_PATH}/absent.sh"')
        self.assert_rejected("git-version-tag: 'Create and push the tag' runs absent.sh, which does not exist")

    def test_script_not_executable(self) -> None:
        (self.root / "actions/git-version-tag/tag.sh").chmod(0o644)
        self.assert_rejected("git-version-tag: tag.sh is not executable")

    def test_used_action_without_version(self) -> None:
        for reference in ("actions/setup-node", "actions/setup-node@"):
            with self.subTest(reference=reference):
                path = self.root / "actions/setup-node/action.yml"
                original = path.read_text(encoding="utf-8")
                try:
                    self.replace("actions/setup-node/action.yml", "uses: actions/setup-node@v7", f"uses: {reference}")
                    self.assert_rejected(f"setup-node: 'Install Node.js' uses {reference} with no version")
                finally:
                    path.write_text(original, encoding="utf-8")

    # Examples

    def test_expression_in_an_example_command(self) -> None:
        self.replace("actions-examples/release-go-homebrew.yml", 'run: ./scripts/update-formula.sh "$TAG"', 'run: ./scripts/update-formula.sh "${{ steps.version.outputs.tag }}"')
        self.assert_rejected("release-go-homebrew.yml: 'Point the formula at the release' has an expression in its command")

    def test_example_using_an_action_without_version(self) -> None:
        self.replace("actions-examples/ci-node.yml", "uses: actions/checkout@v7", "uses: actions/checkout")
        self.assert_rejected("ci-node.yml: 'step 1' uses actions/checkout with no version")

    def test_example_names_a_missing_action(self) -> None:
        self.replace("actions-examples/ci-node.yml", "actions/setup-node@main", "actions/setup-deno@main")
        self.assert_rejected("ci-node.yml: uses setup-deno, which is not an action directory")

    def test_action_without_an_example(self) -> None:
        (self.root / "actions-examples/ci-flutter.yml").unlink()
        self.assert_rejected("actions-examples/: no example uses setup-flutter")

    def test_action_used_only_in_a_comment_is_not_used(self) -> None:
        self.replace("actions-examples/ci-flutter.yml", "      - uses: MilosRandelovic/ci-actions/actions/setup-flutter@main\n", "      # - uses: MilosRandelovic/ci-actions/actions/setup-flutter@main\n")
        self.assert_rejected("actions-examples/: no example uses setup-flutter")

    # Workflows

    def test_expression_in_a_workflow_command(self) -> None:
        self.replace(".github/workflows/ci.yml", "run: shellcheck actions/*/*.sh", "run: shellcheck ${{ github.workspace }}/actions/*/*.sh")
        self.assert_rejected(".github/workflows/ci.yml: 'Lint shell scripts' has an expression in its command")

    def test_workflow_using_an_action_without_version(self) -> None:
        self.replace(".github/workflows/ci.yml", "uses: actions/checkout@v7", "uses: actions/checkout")
        self.assert_rejected(".github/workflows/ci.yml: 'Check out the repository' uses actions/checkout with no version")

    # README

    def test_readme_missing_a_row(self) -> None:
        text = (self.root / "README.md").read_text(encoding="utf-8")
        kept = [line for line in text.splitlines() if not line.startswith("| [setup-go](")]
        self.assertEqual(len(kept), len(text.splitlines()) - 1)
        self.write("README.md", "\n".join(kept) + "\n")
        self.assert_rejected("README.md: the table has no row for setup-go")

    def test_readme_row_for_no_directory(self) -> None:
        shutil.rmtree(self.root / "actions/setup-flutter")
        self.assert_rejected("README.md: the table lists setup-flutter, which is not an action directory")


if __name__ == "__main__":
    unittest.main()
