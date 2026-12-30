#!/usr/bin/env python3
"""Apply on the Display tab writes the edited values of the edited monitors and nothing else; comments are never read as values, a
block that cannot be read safely is not editable, and an output's name stays a name, whatever is in it. Revert keeps an edit that
was made by hand during the countdown, and the file is still Lua (checked when luac is there).

Runs tests/monitor_block.qml headless in a throwaway copy of the services. Needs qs.

    python3 tests/monitor_block.py
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import Shell, tagged


def main():
    with Shell("monitor_block.qml") as shell:
        # Apply writes the file here
        (shell.home / ".config" / "hypr" / "modules").mkdir(parents=True)

        out = shell.run(late="MONITORTEST FAIL timed out")
        lines = tagged(out, "MONITORTEST")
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


if __name__ == "__main__":
    sys.exit(main())
