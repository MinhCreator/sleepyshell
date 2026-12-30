#!/usr/bin/env python3
"""A theme run that fails after Apply says why on the Theme tab, and the next good run clears it.

Runs tests/theme_run.qml headless in a throwaway copy of the shell: the real Sleepysettings window, with a stand-in
theme.py that ends with the next code of a list. Needs qs. Exits 0 when every step passes.

    python3 tests/theme_run.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
THEME = """#!/bin/sh
case "$*" in *--list-presets*) echo '[]'; exit 0 ;; esac
read -r code rest <"$TEST/codes"
echo "$rest" >"$TEST/codes"
[ "$code" != killed ] || kill -9 $$
exit "$code"
"""


def main():
    with tempfile.TemporaryDirectory(prefix="themerun-") as tmp:
        tmp = Path(tmp)
        shell = tmp / "shell"
        for name in ("services", "components", "themes", "scripts", "sleepysettings", "assets", "data", "templates"):
            shutil.copytree(ROOT / name, shell / name)
        shutil.copy(ROOT / "Theme.qml", shell / "Theme.qml")
        shutil.copy(ROOT / "tests" / "theme_run.qml", shell / "shell.qml")
        (shell / "scripts" / "theme.py").write_text(THEME)
        (tmp / "codes").write_text("3 124 7 killed 0\n")
        (tmp / "bin").mkdir()
        for name in ("awww", "swww", "magick", "matugen"):
            (tmp / "bin" / name).write_text("#!/bin/sh\nexit 0\n")
            (tmp / "bin" / name).chmod(0o755)

        # nothing of the running session: no display, no bus, its own home and runtime folder
        env = {"PATH": f"{tmp / 'bin'}:{os.environ['PATH']}", "LANG": "C.UTF-8", "QT_QPA_PLATFORM": "offscreen",
               "DBUS_SYSTEM_BUS_ADDRESS": f"unix:path={tmp}/no-bus", "TEST": str(tmp)}
        for var, name in (("HOME", "home"), ("XDG_RUNTIME_DIR", "run"), ("XDG_CONFIG_HOME", "home/config"),
                          ("XDG_CACHE_HOME", "home/cache"), ("XDG_STATE_HOME", "home/state"),
                          ("XDG_DATA_HOME", "home/data")):
            (tmp / name).mkdir(mode=0o700, parents=True, exist_ok=True)
            env[var] = str(tmp / name)
        try:
            # the timeout only fails the test
            out = subprocess.run(["qs", "--no-color", "-p", str(shell / "shell.qml")], env=env, timeout=60,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout
        except subprocess.TimeoutExpired as e:
            out = (e.stdout or b"").decode(errors="replace") + "\nTHEMERUN FAIL timed out\n"

    lines = [line[line.index("THEMERUN"):] for line in out.splitlines() if "THEMERUN" in line]
    errors = [line for line in out.splitlines() if "TypeError" in line or "ReferenceError" in line]
    passed = "THEMERUN PASS" in lines and not errors
    print("\n".join(lines + errors))
    if not passed:
        print("--- full output ---\n" + out)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
