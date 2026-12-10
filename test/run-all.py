#!/usr/bin/env python3
"""Run every validate-*.py and test-*.py beside this file and report which failed.

``CI_ACTIONS_TEST_DIR`` points the runner at another directory, which is how its own test gives it
scratch scripts. A directory with no such script is a failure, so the runner cannot pass on nothing.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

HERE = Path(os.environ.get("CI_ACTIONS_TEST_DIR", Path(__file__).resolve().parent))


def main() -> int:
    scripts = sorted(p for p in HERE.iterdir() if p.suffix == ".py" and p.name.startswith(("validate-", "test-")))
    if not scripts:
        print("✗ no validate-*.py or test-*.py found", file=sys.stderr)
        return 1
    failed = []
    for script in scripts:
        print(f"━━━ {script.name} ━━━", flush=True)
        if subprocess.run([sys.executable, str(script)], check=False).returncode != 0:
            failed.append(script.name)
    if failed:
        print("\n✗ failed: " + ", ".join(failed), file=sys.stderr)
        return 1
    print("\n✓ every check passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
