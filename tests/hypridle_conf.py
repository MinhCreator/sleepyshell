#!/usr/bin/env python3
"""Create (Config) and Apply (Idle tab) write hypridle.conf only after the right question, and say why when they do not.

Runs tests/hypridle_conf.qml headless in a throwaway copy of the shell: the real Sleepysettings window, with a stand-in
for idle.py that notes its arguments and ends as the step's plan says. Needs qs. Exits 0 when every step passes.

    python3 tests/hypridle_conf.py
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import SETTINGS_WINDOW, Shell, script_errors, tagged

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
    with Shell("hypridle_conf.qml", *SETTINGS_WINDOW) as shell:
        (shell.root / "scripts" / "idle.py").write_text(IDLE)
        (shell.dir / "calls").touch()
        for name in ("awww", "swww", "magick", "matugen", "hypridle"):
            shell.stand_in(name, "#!/bin/sh\nexit 0\n")
        (shell.home / ".config" / "hypr").mkdir(parents=True)
        out = shell.run(env={"TEST": str(shell.dir)}, timeout=60, late="HYPRIDLE FAIL timed out")

    lines = tagged(out, "HYPRIDLE")
    errors = script_errors(out)
    passed = "HYPRIDLE PASS" in lines and not errors
    print("\n".join(lines + errors))
    if not passed:
        print("--- full output ---\n" + out)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
