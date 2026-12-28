#!/usr/bin/env python3
"""Apply on the Display tab writes the edited values of the edited monitors and nothing else; comments are never read as values, a
block that cannot be read safely is not editable, and an output's name stays a name, whatever is in it. Revert keeps an edit that
was made by hand during the countdown, and the file is still Lua (checked when luac is there).

Runs tests/monitor_block.qml headless in a throwaway copy of the services. Needs qs.

    python3 tests/monitor_block.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    tmp = Path(tempfile.mkdtemp(prefix="monitortest-"))
    shell = tmp / "shell"
    try:
        shell.mkdir()
        for name in ("services", "components", "themes", "scripts"):
            shutil.copytree(ROOT / name, shell / name)
        shutil.copy(ROOT / "Theme.qml", shell / "Theme.qml")
        shutil.copy(ROOT / "tests" / "monitor_block.qml", shell / "shell.qml")

        # nothing of the running session: no display, no bus, its own home and runtime folder
        env = {"PATH": os.environ["PATH"], "LANG": "C.UTF-8", "QT_QPA_PLATFORM": "offscreen"}
        for var, name in (("HOME", "home"), ("XDG_RUNTIME_DIR", "run"), ("XDG_CONFIG_HOME", "home/config"),
                          ("XDG_CACHE_HOME", "home/cache"), ("XDG_STATE_HOME", "home/state"),
                          ("XDG_DATA_HOME", "home/data")):
            (tmp / name).mkdir(mode=0o700, parents=True, exist_ok=True)
            env[var] = str(tmp / name)
        # Apply writes the file here
        (tmp / "home" / ".config" / "hypr" / "modules").mkdir(parents=True)

        try:
            # the timeout only fails the test
            out = subprocess.run(["qs", "--no-color", "-p", str(shell / "shell.qml")], env=env, timeout=30,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout
        except subprocess.TimeoutExpired as e:
            out = (e.stdout or b"").decode(errors="replace") + "\nMONITORTEST FAIL timed out\n"

        lines = [line[line.index("MONITORTEST"):] for line in out.splitlines() if "MONITORTEST" in line]
        passed = "MONITORTEST PASS" in lines
        for line in out.splitlines() if shutil.which("luac") else []:
            if "MONITORLUA " in line:
                text = json.loads(line.split("MONITORLUA ", 1)[1])
                if subprocess.run(["luac", "-p", "-"], input=text, timeout=30, capture_output=True, text=True).returncode != 0:
                    passed = False
                    lines.append("MONITORTEST FAIL no Lua any more: " + text)
        print("\n".join(lines))
        if not passed:
            print("--- full output ---\n" + out)
        return 0 if passed else 1
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    sys.exit(main())
