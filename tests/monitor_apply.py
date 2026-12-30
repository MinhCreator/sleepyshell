#!/usr/bin/env python3
"""Apply on the Display tab keeps a dated copy, says when the write failed, and starts the countdown only when the new monitors
file is there; the countdown puts the old file back also when the script does not work, and tries again when it cannot.

Runs tests/monitor_apply.qml headless in a throwaway copy of the services, with a stand-in python3 that runs the real script or
breaks it in the way the file "mode" says. Needs qs.

    python3 tests/monitor_apply.py
"""
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import Shell, tagged

# $4 is the monitors file; the other scripts of the services get no answer
PYTHON = """#!/usr/bin/env bash
[[ $3 == write-monitors ]] || exit 1
case $(cat "$HOME/mode") in
    works) exec "$REAL_PYTHON" "$@" ;;
    waits) read -r _ <"$HOME/go"; exec "$REAL_PYTHON" "$@" ;;
    hangs) "$REAL_PYTHON" "$@"; exec sleep 300 ;;
    halfway) printf 'hl.moni' >"$4"; exit 1 ;;
    broken) exit 1 ;;
esac
"""
OLD = 'hl.monitor({\n    output = "A",\n    vrr    = 1,\n})\n'


def main():
    with Shell("monitor_apply.qml") as shell:
        shell.stand_in("python3", PYTHON)
        env = {"REAL_PYTHON": sys.executable}
        shell.env()  # makes the home
        os.mkfifo(shell.home / "go")
        modules = shell.home / ".config" / "hypr" / "modules"
        modules.mkdir(parents=True)
        (modules / "monitors.lua").write_text(OLD)
        # the timeout only fails the test
        out = shell.run(env=env, timeout=60, late="APPLYTEST FAIL timed out")

    lines = tagged(out, "APPLYTEST")
    passed = "APPLYTEST PASS" in lines
    print("\n".join(lines))
    if not passed:
        print("--- full output ---\n" + out)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
