#!/usr/bin/env python3
"""An Apply that is not saved says so on its tab, and the window does not leave the change behind.

Runs tests/settings_unsaved.qml headless in a throwaway copy of the shell, with a stand-in for the bar. Needs qs.
Exits 0 when every step passes.

    python3 tests/settings_unsaved.py
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import SETTINGS_WINDOW, Shell, script_errors, tagged


def main():
    with Shell("settings_unsaved.qml", *SETTINGS_WINDOW) as shell:
        out = shell.run(late="UNSAVED FAIL timed out")

    lines = tagged(out, "UNSAVED")
    # a script error ends the checks early, so it fails the run too
    errors = script_errors(out)
    passed = "UNSAVED PASS" in lines and not errors
    print("\n".join(lines + errors))
    if not passed:
        print("--- full output ---\n" + out)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
