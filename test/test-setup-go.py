#!/usr/bin/env python3
"""Run setup-go's configure-private-module.sh and fetch the module with the git settings it leaves.

The script runs with the environment its step gives it, in a scratch home directory and with a
scratch file for git's global settings. The fetch is the machine's own git with a stand-in ssh that
records its arguments, and git is allowed no other protocol, so a case never reaches GitHub.
"""

from __future__ import annotations

import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Dict, Iterable, List

sys.path.insert(0, str(Path(__file__).resolve().parent))
from helpers import outputs, run_script, step_environment  # noqa: E402

SCRIPT = "actions/setup-go/configure-private-module.sh"
MODULE = "github.com/Example/private_module-2.x"
KEY = "-----BEGIN KEY-----\nfirst line\nsecond line\n-----END KEY-----"


class SetupGoTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="setup-go-")
        self.addCleanup(self.temporary.cleanup)
        base = Path(self.temporary.name)
        # A space, because the paths are written into a command that git gives to a shell.
        self.home = base / "home directory"
        self.home.mkdir()
        self.job_variables = base / "job-variables"
        self.job_variables.write_text("", encoding="utf-8")
        self.settings = base / "gitconfig"
        self.calls = base / "ssh.log"
        self.bin = base / "bin"
        self.bin.mkdir()
        ssh = self.bin / "ssh"
        ssh.write_text(f'#!/bin/sh\nprintf "%s\\n" "$@" >>"{self.calls}"\nexit 1\n', encoding="utf-8")
        ssh.chmod(0o755)

    def configure(self, inputs: Dict[str, str], arguments: Iterable[str] = ()) -> subprocess.CompletedProcess:
        environment = step_environment("setup-go", "configure-private-module.sh", inputs)
        job = {"HOME": str(self.home), "GITHUB_ENV": str(self.job_variables), "GIT_CONFIG_GLOBAL": str(self.settings)}
        return run_script(SCRIPT, self.home, {**environment, **job}, arguments=arguments)

    def fetch(self, address: str) -> List[str]:
        """The arguments ssh gets when git fetches the address, none when git does not use ssh."""
        self.calls.write_text("", encoding="utf-8")
        environment = {
            "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}", "HOME": str(self.home),
            "GIT_CONFIG_GLOBAL": str(self.settings), "GIT_CONFIG_SYSTEM": os.devnull,
            "GIT_ALLOW_PROTOCOL": "ssh", "GIT_SSH_VARIANT": "ssh",
        }
        subprocess.run(["git", "ls-remote", address], cwd=self.home, capture_output=True, check=False, env=environment)
        return self.calls.read_text(encoding="utf-8").splitlines()

    def assert_nothing_configured(self) -> None:
        self.assertEqual(list(self.home.iterdir()), [])
        self.assertFalse(self.settings.exists())
        self.assertEqual(self.job_variables.read_text(encoding="utf-8"), "")

    def test_the_module_is_fetched_over_ssh_with_the_key_and_a_repository_whose_name_starts_differently_is_not(self) -> None:
        result = self.configure({"private-module": MODULE, "private-module-key": KEY})
        self.assertEqual(result.returncode, 0, result.stderr)
        arguments = self.fetch(f"https://{MODULE}")
        self.assertIn("git@github.com", arguments)
        self.assertIn(f"git-upload-pack '{MODULE.split('/', 1)[1]}'", arguments)
        key = Path(arguments[arguments.index("-i") + 1])
        self.assertEqual(key.read_text(encoding="utf-8"), KEY + "\n")
        self.assertEqual(key.stat().st_mode & 0o777, 0o600)
        hosts = [value.split("=", 1)[1] for value in arguments if value.startswith("UserKnownHostsFile=")]
        self.assertEqual(len(hosts), 1)
        # ssh reads the value as a list of files, each of which may be in double quotes.
        files = shlex.split(hosts[0])
        self.assertEqual(len(files), 1)
        self.assertTrue(Path(files[0]).read_text(encoding="utf-8").startswith("github.com ssh-ed25519 "))
        self.assertEqual(outputs(self.job_variables), {"GOPRIVATE": MODULE})
        self.assertEqual(self.fetch(f"https://{MODULE.rsplit('/', 1)[0]}/another-module"), [])

    def test_the_key_is_never_printed(self) -> None:
        result = self.configure({"private-module": MODULE, "private-module-key": KEY})
        self.assertNotIn("first line", result.stdout + result.stderr)

    def test_an_empty_key_is_refused(self) -> None:
        result = self.configure({"private-module": MODULE, "private-module-key": ""})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("::error::private-module-key is empty", result.stderr)
        self.assert_nothing_configured()

    def test_a_module_of_another_form_is_refused(self) -> None:
        for module in ("", "example/private-module", f"https://{MODULE}", f"{MODULE}/v2", f"{MODULE}.git", "example.com/owner/module", "github.com//private-module", "github.com/example/", f"{MODULE}\nGOFLAGS=-mod=mod"):
            with self.subTest(module=module):
                result = self.configure({"private-module": module, "private-module-key": KEY})
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("it must be of the form github.com/<owner>/<repository>", result.stderr)
                self.assertNotIn("first line", result.stdout + result.stderr)
                self.assert_nothing_configured()

    def test_help_configures_nothing(self) -> None:
        result = self.configure({"private-module": MODULE, "private-module-key": KEY}, arguments=("--help",))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Usage: configure-private-module.sh", result.stdout)
        self.assert_nothing_configured()


if __name__ == "__main__":
    unittest.main()
