#!/usr/bin/env python3
"""The Theme and the Idle tab run their script only after the Bar has saved the keys of that Apply.

Runs tests/after_save.qml headless in a throwaway copy of the shell: the real Sleepysettings window, with stand-ins for
the Bar's answers and for theme.py and idle.py, which only note that they ran. Needs qs. Exits 0 when every step passes.

    python3 tests/after_save.py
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
echo theme >>"$TEST/ran"
"""
# also started as "python3 -I idle.py --find"
IDLE = """#!/usr/bin/env python3
import json, os, sys
conf = os.environ["XDG_CONFIG_HOME"] + "/hypr/hypridle.conf"
if "--find" in sys.argv:
    print(json.dumps({"active": conf, "how": "usual", "launches": [], "conflict": False, "auto": conf, "path": conf,
                      "exists": True, "owned": True}))
elif "--owned" in sys.argv:
    print(json.dumps({"path": conf, "target": "", "owned": True}))
else:
    open(os.environ["TEST"] + "/ran", "a").write("idle\\n")
"""


def main():
    with tempfile.TemporaryDirectory(prefix="aftersave-") as tmp:
        tmp = Path(tmp)
        shell = tmp / "shell"
        for name in ("services", "components", "themes", "scripts", "sleepysettings", "assets", "data", "templates"):
            shutil.copytree(ROOT / name, shell / name)
        shutil.copy(ROOT / "Theme.qml", shell / "Theme.qml")
        shutil.copy(ROOT / "tests" / "after_save.qml", shell / "shell.qml")
        (shell / "scripts" / "theme.py").write_text(THEME)
        (shell / "scripts" / "idle.py").write_text(IDLE)
        (tmp / "ran").touch()
        (tmp / "bin").mkdir()
        for name in ("awww", "swww", "magick", "matugen", "hypridle"):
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
        (tmp / "home" / "config" / "hypr").mkdir()
        (tmp / "home" / "config" / "hypr" / "hypridle.conf").touch()
        try:
            # the timeout only fails the test
            out = subprocess.run(["qs", "--no-color", "-p", str(shell / "shell.qml")], env=env, timeout=60,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout
        except subprocess.TimeoutExpired as e:
            out = (e.stdout or b"").decode(errors="replace") + "\nAFTERSAVE FAIL timed out\n"

    lines = [line[line.index("AFTERSAVE"):] for line in out.splitlines() if "AFTERSAVE" in line]
    errors = [line for line in out.splitlines() if "TypeError" in line or "ReferenceError" in line]
    passed = "AFTERSAVE PASS" in lines and not errors
    print("\n".join(lines + errors))
    if not passed:
        print("--- full output ---\n" + out)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
