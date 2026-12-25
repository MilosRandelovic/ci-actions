"""Scratch git repositories and script runs shared by the action script tests.

A script is run the way its action runs it: ``step_environment`` reads the ``env:`` block of the step
in ``action.yml`` that runs the script, and fills each ``${{ inputs.<name> }}`` with the case's value
or the input's declared default. A variable the action misspells, or an input it does not pass, then
shows in the script's test when the value is one input; the case supplies the value of any other
expression, which is not read. Nothing of the developer's own environment reaches a script but PATH
and HOME.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Dict, Iterable, Optional

import yaml

ROOT = Path(__file__).resolve().parents[1]
INPUT = re.compile(r"^\$\{\{ inputs\.([a-z0-9-]+) \}\}$")

GIT_ENV = {
    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
    # Without this, git may make an identity up from the account and the host name.
    "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "user.useConfigOnly", "GIT_CONFIG_VALUE_0": "true",
}
# Only the git that builds a case's repository has an identity; a script under test has none, as on a runner.
IDENTITY = {
    "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.invalid",
    "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.invalid",
}


def base_environment() -> Dict[str, str]:
    return {"PATH": os.environ["PATH"], "HOME": os.environ.get("HOME", "/"), **GIT_ENV}


def git(directory: Path, *arguments: str) -> str:
    result = subprocess.run(["git", *arguments], cwd=directory, capture_output=True, text=True, check=False, env={**base_environment(), **IDENTITY})
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(arguments)} failed: {result.stderr}")
    return result.stdout.strip()


def new_repository(directory: Path) -> Path:
    directory.mkdir(parents=True)
    git(directory, "init", "--quiet", "--initial-branch", "main")
    return directory


def commit(directory: Path, message: str, name: str = "file.txt") -> None:
    path = directory / name
    path.write_text((path.read_text(encoding="utf-8") if path.exists() else "") + message + "\n", encoding="utf-8")
    git(directory, "add", name)
    git(directory, "commit", "--quiet", "--message", message)


def step_environment(action: str, script: str, inputs: Dict[str, str], other: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """The environment the action's step gives the script, with the case's values for its inputs."""
    definition = yaml.safe_load((ROOT / "actions" / action / "action.yml").read_text(encoding="utf-8"))
    declared = definition.get("inputs") or {}
    unknown = sorted(set(inputs) - set(declared))
    if unknown:
        raise KeyError(f"{action} declares no input {', '.join(unknown)}")
    steps = [step for step in definition["runs"]["steps"] if f"/{script}" in str(step.get("run", ""))]
    if len(steps) != 1:
        raise LookupError(f"{action} has {len(steps)} steps that run {script}")
    other = other or {}
    environment: Dict[str, str] = {}
    for variable, value in (steps[0].get("env") or {}).items():
        match = INPUT.match(str(value))
        if match:
            name = match.group(1)
            if name not in declared:
                raise KeyError(f"{action} passes input {name}, which it does not declare")
            default = (declared[name] or {}).get("default", "")
            if not isinstance(default, str):
                raise TypeError(f"{action} gives input {name} the default {default!r}; quote it, since an input is always text")
            environment[variable] = inputs[name] if name in inputs else default
        elif variable in other:
            environment[variable] = other[variable]
        else:
            raise KeyError(f"{action} sets {variable} from {value!r}; the test must supply it")
    return environment


def run_script(script: str, directory: Path, environment: Dict[str, str], path: Optional[str] = None, arguments: Iterable[str] = ()) -> subprocess.CompletedProcess:
    env = {**base_environment(), **environment}
    if path is not None:
        env["PATH"] = path
    return subprocess.run(["/bin/sh", str(ROOT / script), *arguments], cwd=directory, capture_output=True, text=True, check=False, env=env)


def failing_git(directory: Path, subcommand: str) -> str:
    """A PATH whose git fails the one subcommand and is the machine's own for every other.

    The word is matched anywhere in the arguments, because notes.sh calls ``git -c versionsort.suffix=- tag``,
    where the subcommand is not the first, so a caller picks a word no other git call of the script carries.
    """
    directory.mkdir(parents=True, exist_ok=True)
    stand_in = directory / "git"
    stand_in.write_text(f'#!/bin/sh\ncase " $* " in *" {subcommand} "*) exit 128 ;; esac\nexec "{shutil.which("git")}" "$@"\n', encoding="utf-8")
    stand_in.chmod(0o755)
    return f"{directory}{os.pathsep}{os.environ['PATH']}"


def outputs(file: Path) -> Dict[str, str]:
    return dict(line.split("=", 1) for line in file.read_text(encoding="utf-8").splitlines() if line)
