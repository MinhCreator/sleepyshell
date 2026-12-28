#!/usr/bin/env python3
"""The folder chooser lists a folder whose name has characters that mean something in a URL.

Runs tests/folder_browser.qml headless in a throwaway copy of the shell. Needs qs. Exits 0 when it passes.

    python3 tests/folder_browser.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    tmp = Path(tempfile.mkdtemp(prefix="folderbrowser-"))
    shell = tmp / "shell"
    try:
        shell.mkdir()
        for name in ("services", "components", "themes", "scripts", "sleepysettings", "assets", "data", "templates"):
            shutil.copytree(ROOT / name, shell / name)
        shutil.copy(ROOT / "Theme.qml", shell / "Theme.qml")
        shutil.copy(ROOT / "tests" / "folder_browser.qml", shell / "shell.qml")

        # nothing of the running session: no display, no bus, its own home and runtime folder
        env = {"PATH": os.environ["PATH"], "LANG": "C.UTF-8", "QT_QPA_PLATFORM": "offscreen",
               "DBUS_SYSTEM_BUS_ADDRESS": f"unix:path={tmp}/no-bus"}
        for var, name in (("HOME", "home"), ("XDG_RUNTIME_DIR", "run"), ("XDG_CONFIG_HOME", "home/config"),
                          ("XDG_CACHE_HOME", "home/cache"), ("XDG_STATE_HOME", "home/state"),
                          ("XDG_DATA_HOME", "home/data")):
            (tmp / name).mkdir(mode=0o700, parents=True, exist_ok=True)
            env[var] = str(tmp / name)
        (tmp / "home" / "a#b?c%41" / "inside").mkdir(parents=True)

        try:
            # the timeout only fails the test
            out = subprocess.run(["qs", "--no-color", "-p", str(shell / "shell.qml")], env=env, timeout=30,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout
        except subprocess.TimeoutExpired as e:
            out = (e.stdout or b"").decode(errors="replace") + "\nFOLDER FAIL timed out\n"

        lines = [line[line.index("FOLDER"):] for line in out.splitlines() if "FOLDER" in line]
        # a script error ends the checks early, so it fails the run too
        errors = [line for line in out.splitlines() if "TypeError" in line or "ReferenceError" in line]
        passed = "FOLDER PASS" in lines and not errors
        print("\n".join(lines + errors))
        if not passed:
            print("--- full output ---\n" + out)
        return 0 if passed else 1
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    sys.exit(main())
