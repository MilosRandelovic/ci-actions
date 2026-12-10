#!/usr/bin/env python3
"""Every action is a composite action, described, wired to its scripts, listed and shown in an example.

Checked for each ``actions/<name>/action.yml``: a name and a description; ``runs.using`` is
``composite``; at least one step; every input and output has a description; a step that runs a
command names its shell; every script a command runs from the action's own directory exists and is
executable.

Checked for every step, in an action, in an example under ``actions-examples`` and in this
repository's own workflows: a command holds no ``${{ }}`` expression, because an expression in a
command is pasted into the script text before the shell reads it, which lets a caller's value run as
code (values go through ``env`` or ``with``); a used action carries a version after ``@``, unless it
is a local path.

Checked across the repository: the README's table lists exactly the action directories; every action
an example uses exists, and every action is used by at least one example.

The action, example and workflow checks read the parsed YAML, so a YAML comment cannot satisfy one;
the README check reads the Markdown as written, a comment in it included. ``CI_ACTIONS_ROOT`` points
the validator at another checkout, which is how the test beside this file plants defects in a copy.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(os.environ.get("CI_ACTIONS_ROOT", Path(__file__).resolve().parents[1]))
REFERENCE = re.compile(r"MilosRandelovic/ci-actions/actions/([a-z0-9-]+)@")
SCRIPT = re.compile(r"\$\{?GITHUB_ACTION_PATH\}?/([A-Za-z0-9._-]+)")
TABLE_ROW = re.compile(r"^\| \[([a-z0-9-]+)\]\(#[a-z0-9-]+\) \|", re.M)
VERSIONED = re.compile(r"^[^@\s]+@\S+$")


def check_step(where: str, label: str, step: dict, errors: list[str]) -> None:
    """The rules every step obeys, wherever it is written."""
    command = step.get("run")
    uses = step.get("uses")
    if command is not None and "${{" in str(command):
        errors.append(f"{where}: '{label}' has an expression in its command; pass the value through env")
    if uses is not None and not str(uses).startswith("./") and not VERSIONED.match(str(uses)):
        errors.append(f"{where}: '{label}' uses {uses} with no version")


def check_action(directory: Path, errors: list[str]) -> None:
    name = directory.name
    file = directory / "action.yml"
    if not file.is_file():
        errors.append(f"{name}: has no action.yml")
        return
    action = yaml.safe_load(file.read_text(encoding="utf-8"))
    for key in ("name", "description"):
        if not str(action.get(key) or "").strip():
            errors.append(f"{name}: has no {key}")
    runs = action.get("runs") or {}
    if runs.get("using") != "composite":
        errors.append(f"{name}: runs.using is {runs.get('using')!r}, not 'composite'")
    for kind in ("input", "output"):
        for key, value in (action.get(f"{kind}s") or {}).items():
            if not str((value or {}).get("description") or "").strip():
                errors.append(f"{name}: {kind} {key} has no description")
    steps = runs.get("steps") or []
    if not steps:
        errors.append(f"{name}: has no steps")
    for index, step in enumerate(steps, start=1):
        label = step.get("name") or f"step {index}"
        check_step(name, label, step, errors)
        command = step.get("run")
        if command is None:
            continue
        if not step.get("shell"):
            errors.append(f"{name}: '{label}' runs a command without naming its shell")
        for script in SCRIPT.findall(str(command)):
            path = directory / script
            if not path.is_file():
                errors.append(f"{name}: '{label}' runs {script}, which does not exist")
            elif not os.access(path, os.X_OK):
                errors.append(f"{name}: {script} is not executable")


def check_workflow(file: Path, label: str, errors: list[str]) -> set[str]:
    """Check a workflow's steps; return the actions of this repository it uses."""
    workflow = yaml.safe_load(file.read_text(encoding="utf-8"))
    used: set[str] = set()
    for job in (workflow.get("jobs") or {}).values():
        for index, step in enumerate(job.get("steps") or [], start=1):
            check_step(label, step.get("name") or f"step {index}", step, errors)
            used.update(REFERENCE.findall(str(step.get("uses") or "")))
    return used


def main() -> int:
    errors: list[str] = []
    actions_dir = ROOT / "actions"
    names = sorted(p.name for p in actions_dir.iterdir() if p.is_dir()) if actions_dir.is_dir() else []
    if not names:
        errors.append("actions/: holds no action directory")
    for name in names:
        check_action(actions_dir / name, errors)

    listed = TABLE_ROW.findall((ROOT / "README.md").read_text(encoding="utf-8"))
    for name in names:
        if name not in listed:
            errors.append(f"README.md: the table has no row for {name}")
    for name in listed:
        if name not in names:
            errors.append(f"README.md: the table lists {name}, which is not an action directory")

    used: set[str] = set()
    for example in sorted((ROOT / "actions-examples").glob("*.yml")):
        for name in sorted(check_workflow(example, example.name, errors)):
            used.add(name)
            if name not in names:
                errors.append(f"{example.name}: uses {name}, which is not an action directory")
    for name in names:
        if name not in used:
            errors.append(f"actions-examples/: no example uses {name}")

    for workflow in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
        check_workflow(workflow, f".github/workflows/{workflow.name}", errors)

    for error in errors:
        print(f"✗ {error}", file=sys.stderr)
    if errors:
        return 1
    print("✓ every action is well formed, wired to its scripts, listed in the README and used in an example")
    return 0


if __name__ == "__main__":
    sys.exit(main())
