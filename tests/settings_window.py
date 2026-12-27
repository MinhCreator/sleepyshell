#!/usr/bin/env python3
"""The settings window fits its screen: a page that does not fit scrolls (#42).

Runs tests/settings_window.qml headless in a throwaway copy of the shell, once per screen size, with
Qt's offscreen platform giving the screen. Needs qs. Exits 0 when every step passes.

    python3 tests/settings_window.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# logical pixels: tall enough for every page, 1080p, a small laptop, 1080p at scale 1.5
SCREENS = [(2560, 1440), (1920, 1080), (1366, 768), (1280, 720)]


def run(tmp, shell, width, height):
    screens = tmp / f"screen-{height}.json"
    screens.write_text(json.dumps({"screens": [{"name": "TEST", "x": 0, "y": 0, "width": width,
                                                "height": height, "logicalDpi": 96, "dpr": 1}]}))
    # nothing of the running session: no display, no bus, its own home and runtime folder
    env = {"PATH": os.environ["PATH"], "LANG": "C.UTF-8", "QT_QPA_PLATFORM": f"offscreen:configfile={screens}",
           "DBUS_SYSTEM_BUS_ADDRESS": f"unix:path={tmp}/no-bus"}
    for var, name in (("HOME", "home"), ("XDG_RUNTIME_DIR", "run"), ("XDG_CONFIG_HOME", "home/config"),
                      ("XDG_CACHE_HOME", "home/cache"), ("XDG_STATE_HOME", "home/state"),
                      ("XDG_DATA_HOME", "home/data")):
        folder = tmp / str(height) / name
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        env[var] = str(folder)

    try:
        # the timeout only fails the test: every step waits for a frame
        out = subprocess.run(["qs", "--no-color", "-p", str(shell / "shell.qml")], env=env, timeout=30,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b"").decode(errors="replace") + "\nWINTEST FAIL timed out: a step got no frame\n"

    lines = [line[line.index("WINTEST"):] for line in out.splitlines() if "WINTEST" in line]
    # a script error ends its step early, so it fails the run too
    errors = [line for line in out.splitlines() if "TypeError" in line or "ReferenceError" in line
              or "Binding loop" in line]
    print("\n".join(lines + errors))
    passed = "WINTEST PASS" in lines and not errors
    if not passed:
        print("--- full output ---\n" + out)
    return passed


def main():
    tmp = Path(tempfile.mkdtemp(prefix="wintest-"))
    shell = tmp / "shell"
    try:
        shell.mkdir()
        for name in ("services", "components", "themes", "scripts", "sleepysettings", "assets", "data", "templates"):
            shutil.copytree(ROOT / name, shell / name)
        shutil.copy(ROOT / "Theme.qml", shell / "Theme.qml")
        shutil.copy(ROOT / "tests" / "settings_window.qml", shell / "shell.qml")
        results = [run(tmp, shell, width, height) for width, height in SCREENS]
        return 0 if all(results) else 1
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    sys.exit(main())
