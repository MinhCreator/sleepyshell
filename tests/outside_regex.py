#!/usr/bin/env python3
"""Text from outside is cut to a fair length before a pattern that takes the square of it.

Runs tests/outside_regex.qml headless in a throwaway copy of the shell. Needs qs. Exits 0 when it passes.

    python3 tests/outside_regex.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    tmp = Path(tempfile.mkdtemp(prefix="regextest-"))
    try:
        shell = tmp / "shell"
        shell.mkdir()
        for name in ("services", "components", "themes", "scripts", "sleepybar"):
            shutil.copytree(ROOT / name, shell / name)
        shutil.copy(ROOT / "Theme.qml", shell / "Theme.qml")
        shutil.copy(ROOT / "tests" / "outside_regex.qml", shell / "shell.qml")
        # nothing of the running session: no display, its own bus, home and runtime folder
        env = {"PATH": os.environ["PATH"], "LANG": "C.UTF-8", "QT_QPA_PLATFORM": "offscreen"}
        for var, name in (("HOME", "home"), ("XDG_RUNTIME_DIR", "run"), ("XDG_CONFIG_HOME", "home/config"),
                          ("XDG_CACHE_HOME", "home/cache"), ("XDG_STATE_HOME", "home/state"),
                          ("XDG_DATA_HOME", "home/data")):
            (tmp / name).mkdir(mode=0o700, parents=True, exist_ok=True)
            env[var] = str(tmp / name)
        # the timeout is what fails a pattern run on the whole text
        out = subprocess.run(["dbus-run-session", "--", "timeout", "60", "qs", "--no-color", "-p", str(shell / "shell.qml")],
                             env=env, timeout=90, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout
        passed = "REGEXTEST PASS" in out
        print("outside_regex: PASS" if passed else "outside_regex: FAIL\n" + out)
        return 0 if passed else 1
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    sys.exit(main())
