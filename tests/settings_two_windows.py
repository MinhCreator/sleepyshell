#!/usr/bin/env python3
"""Each settings window connected to the bar gets the answers to its own commits, and its preview ends with it.

Runs tests/settings_two_windows.qml headless in a throwaway copy of the shell, so the real
sleepysettings.toml is never touched. Needs qs. Exits 0 when every step passes.

    python3 tests/settings_two_windows.py
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import Shell, tagged


def main():
    with Shell("settings_two_windows.qml") as shell:
        # the timeout only fails the test: every step waits for a signal
        out = shell.run(late="TWOWIN FAIL timed out: a step got no answer")
        lines = tagged(out, "TWOWIN")
        # an answer to a window that has closed must not end in a script error either
        errors = [line for line in out.splitlines() if "TypeError" in line or "ReferenceError" in line]
        passed = "TWOWIN PASS" in lines and not errors
        print("\n".join(lines + errors))
        if not passed:
            print("--- full output ---\n" + out)
        return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
