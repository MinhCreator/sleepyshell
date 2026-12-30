#!/usr/bin/env python3
"""The Theme and the Idle tab run their script only after the Bar has saved the keys of that Apply.

Runs tests/after_save.qml headless in a throwaway copy of the shell: the real Sleepysettings window, with stand-ins for
the Bar's answers and for theme.py and idle.py, which only note that they ran. Needs qs. Exits 0 when every step passes.

    python3 tests/after_save.py
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import SETTINGS_WINDOW, Shell, script_errors, tagged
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
    with Shell("after_save.qml", *SETTINGS_WINDOW) as shell:
        (shell.root / "scripts" / "theme.py").write_text(THEME)
        (shell.root / "scripts" / "idle.py").write_text(IDLE)
        (shell.dir / "ran").touch()
        for name in ("awww", "swww", "magick", "matugen", "hypridle"):
            shell.stand_in(name, "#!/bin/sh\nexit 0\n")
        (shell.home / ".config" / "hypr").mkdir(parents=True)
        (shell.home / ".config" / "hypr" / "hypridle.conf").touch()
        out = shell.run(env={"TEST": str(shell.dir)}, timeout=60, late="AFTERSAVE FAIL timed out")

    lines = tagged(out, "AFTERSAVE")
    errors = script_errors(out)
    passed = "AFTERSAVE PASS" in lines and not errors
    print("\n".join(lines + errors))
    if not passed:
        print("--- full output ---\n" + out)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
