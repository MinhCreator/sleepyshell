#!/usr/bin/env python3
"""Create (Config) and Apply (Idle tab) write hypridle.conf only after the right question, and say why when they do not.

Runs tests/hypridle_conf.qml headless in a throwaway copy of the shell: the real Sleepysettings window, with a stand-in
for idle.py that notes its arguments and ends as the step's plan says. Needs qs. Exits 0 when every step passes.

    python3 tests/hypridle_conf.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IDLE = """#!/usr/bin/env python3
import json, os, sys
conf = os.environ["XDG_CONFIG_HOME"] + "/hypr/hypridle.conf"
test = os.environ["TEST"]
if "--find" in sys.argv:
    there = os.path.exists(conf)
    print(json.dumps({"active": conf, "how": "default", "launches": [], "conflict": False, "auto": True, "path": conf,
                      "target": conf + ".real", "exists": there, "owned": there}))
    sys.exit(0)
with open(test + "/plan") as f:
    plan = json.load(f)
with open(test + "/calls", "a") as f:
    f.write(" ".join(sys.argv[1:]).replace(conf, "CONF") + "\\n")
if "--owned" in sys.argv:
    print(json.dumps({"path": conf, "target": conf + ".real", "owned": plan["owned"]}))
elif "--print" in sys.argv:
    if plan["print"] == "":
        sys.exit(plan["exit"])
    print(plan["print"])
else:
    sys.exit(plan["exit"])
"""


def main():
    with tempfile.TemporaryDirectory(prefix="hypridleconf-") as tmp:
        tmp = Path(tmp)
        shell = tmp / "shell"
        for name in ("services", "components", "themes", "scripts", "sleepysettings", "assets", "data", "templates"):
            shutil.copytree(ROOT / name, shell / name)
        shutil.copy(ROOT / "Theme.qml", shell / "Theme.qml")
        shutil.copy(ROOT / "tests" / "hypridle_conf.qml", shell / "shell.qml")
        (shell / "scripts" / "idle.py").write_text(IDLE)
        (tmp / "calls").touch()
        (tmp / "bin").mkdir()
        for name in ("awww", "swww", "magick", "matugen", "hypridle"):
            (tmp / "bin" / name).write_text("#!/bin/sh\nexit 0\n")
            (tmp / "bin" / name).chmod(0o755)

        # nothing of the running session: no display, no bus, its own home and runtime folder
        env = {"PATH": f"{tmp / 'bin'}:{os.environ['PATH']}", "LANG": "C.UTF-8", "QT_QPA_PLATFORM": "offscreen",
               "TEST": str(tmp), "DBUS_SYSTEM_BUS_ADDRESS": f"unix:path={tmp}/no-bus"}
        for var, name in (("HOME", "home"), ("XDG_RUNTIME_DIR", "run"), ("XDG_CONFIG_HOME", "home/config"),
                          ("XDG_CACHE_HOME", "home/cache"), ("XDG_STATE_HOME", "home/state"),
                          ("XDG_DATA_HOME", "home/data")):
            (tmp / name).mkdir(mode=0o700, parents=True, exist_ok=True)
            env[var] = str(tmp / name)
        (tmp / "home/config/hypr").mkdir()

        try:
            # the timeout only fails the test
            out = subprocess.run(["qs", "--no-color", "-p", str(shell / "shell.qml")], env=env, timeout=60,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout
        except subprocess.TimeoutExpired as e:
            out = (e.stdout or b"").decode(errors="replace") + "\nHYPRIDLE FAIL timed out\n"

        lines = [line[line.index("HYPRIDLE"):] for line in out.splitlines() if "HYPRIDLE" in line]
        # a script error ends the checks early, so it fails the run too
        errors = [line for line in out.splitlines() if "TypeError" in line or "ReferenceError" in line]
        passed = "HYPRIDLE PASS" in lines and not errors
        print("\n".join(lines + errors))
        if not passed:
            print("--- full output ---\n" + out)
        return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
