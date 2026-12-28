#!/usr/bin/env python3
"""A notification cannot fill the screen: its lines, lengths and buttons are bounded. Nor can the name of a device or a recording program.

Runs tests/notif_limits.qml headless in a throwaway copy of the shell. Needs qs. Exits 0 when it passes.

    python3 tests/notif_limits.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    tmp = Path(tempfile.mkdtemp(prefix="limittest-"))
    try:
        shell = tmp / "shell"
        shell.mkdir()
        for name in ("services", "components", "themes", "scripts", "sleepybar"):
            shutil.copytree(ROOT / name, shell / name)
        shutil.copy(ROOT / "Theme.qml", shell / "Theme.qml")
        shutil.copy(ROOT / "tests" / "notif_limits.qml", shell / "shell.qml")
        # nothing of the running session: no display, its own bus, home and runtime folder
        env = {"PATH": os.environ["PATH"], "LANG": "C.UTF-8", "QT_QPA_PLATFORM": "offscreen"}
        for var, name in (("HOME", "home"), ("XDG_RUNTIME_DIR", "run"), ("XDG_CONFIG_HOME", "home/config"),
                          ("XDG_CACHE_HOME", "home/cache"), ("XDG_STATE_HOME", "home/state"),
                          ("XDG_DATA_HOME", "home/data")):
            (tmp / name).mkdir(mode=0o700, parents=True, exist_ok=True)
            env[var] = str(tmp / name)
        # the timeout only fails the test
        out = subprocess.run(["dbus-run-session", "--", "timeout", "60", "qs", "--no-color", "-p", str(shell / "shell.qml")],
                             env=env, timeout=90, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout
        passed = "LIMITTEST PASS" in out
        said = [line[line.index("LIMITTEST"):] for line in out.splitlines() if "LIMITTEST" in line]
        print("notif_limits: " + (said[0] if said else "no answer") if passed else "notif_limits: FAIL\n" + out)
        return 0 if passed else 1
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    sys.exit(main())
