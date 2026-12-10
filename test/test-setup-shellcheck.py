#!/usr/bin/env python3
"""Prove which installer setup-shellcheck's script picks, with stand-in tools on a private PATH.

The script runs with the environment its step gives it and a PATH that holds only the stand-ins a
case creates (and, for the header case, a link to the machine's sed), so the machine's own
shellcheck, Homebrew, apt-get and sudo cannot answer for them. Each stand-in records its name and
arguments. Proved here: nothing is installed when shellcheck is present; Homebrew is used when it is
there, ahead of apt-get; apt-get runs directly as root, updating before installing; apt-get runs
through sudo otherwise; and the script fails, installing nothing, when apt-get is there without root
or sudo and when no installer is there at all; and --help prints the header and installs nothing.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import step_environment  # noqa: E402

SCRIPT = Path(__file__).resolve().parents[1] / "actions" / "setup-shellcheck" / "install.sh"


class SetupShellcheckTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="setup-shellcheck-")
        self.addCleanup(self.temporary.cleanup)
        base = Path(self.temporary.name)
        self.bin = base / "bin"
        self.bin.mkdir()
        self.log = base / "calls.log"

    def stand_in(self, name: str, body: str = "") -> None:
        tool = self.bin / name
        record = f'echo "{name} $*" >>"{self.log}"\n'
        tool.write_text("#!/bin/sh\n" + (body or record), encoding="utf-8")
        tool.chmod(0o755)

    def user_id(self, value: int) -> None:
        self.stand_in("id", f"echo {value}\n")

    def sudo(self) -> None:
        self.stand_in("sudo", f'echo "sudo $*" >>"{self.log}"\n')

    def run_install(self, *arguments: str) -> subprocess.CompletedProcess:
        # The step's own environment, which holds nothing today; an env block added to it would reach the script here.
        environment = step_environment("setup-shellcheck", "install.sh", {})
        return subprocess.run(["/bin/sh", str(SCRIPT), *arguments], capture_output=True, text=True, check=False, cwd=self.bin, env={**environment, "PATH": str(self.bin)})

    def calls(self) -> list:
        return self.log.read_text(encoding="utf-8").splitlines() if self.log.exists() else []

    def test_nothing_is_installed_when_shellcheck_is_present(self) -> None:
        for name in ("shellcheck", "brew", "apt-get"):
            self.stand_in(name)
        result = self.run_install()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.calls(), [])

    def test_homebrew_is_used_ahead_of_apt(self) -> None:
        self.stand_in("brew")
        self.stand_in("apt-get")
        self.user_id(0)
        self.assertEqual(self.run_install().returncode, 0)
        self.assertEqual(self.calls(), ["brew install shellcheck"])

    def test_apt_runs_directly_as_root(self) -> None:
        self.stand_in("apt-get")
        self.sudo()
        self.user_id(0)
        self.assertEqual(self.run_install().returncode, 0)
        self.assertEqual(self.calls(), ["apt-get update -q", "apt-get install -y -q shellcheck"])

    def test_apt_runs_through_sudo_otherwise(self) -> None:
        self.stand_in("apt-get")
        self.sudo()
        self.user_id(1001)
        self.assertEqual(self.run_install().returncode, 0)
        self.assertEqual(self.calls(), ["sudo apt-get update -q", "sudo apt-get install -y -q shellcheck"])

    def test_apt_without_root_or_sudo_fails(self) -> None:
        self.stand_in("apt-get")
        self.user_id(1001)
        result = self.run_install()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("::error::shellcheck is missing and this job is neither root nor able to use sudo", result.stderr)
        self.assertEqual(self.calls(), [])

    def test_no_installer_fails(self) -> None:
        result = self.run_install()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("::error::shellcheck is missing and neither Homebrew nor apt-get is available", result.stderr)
        self.assertEqual(self.calls(), [])

    def test_help_installs_nothing(self) -> None:
        self.stand_in("brew")
        sed = shutil.which("sed")
        self.assertIsNotNone(sed)
        (self.bin / "sed").symlink_to(sed)
        result = self.run_install("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Usage: install.sh", result.stdout)
        self.assertEqual(self.calls(), [])


if __name__ == "__main__":
    unittest.main()
