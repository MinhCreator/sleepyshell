#!/usr/bin/env python3
"""The folder chooser lists a folder whose name has characters that mean something in a URL.

Runs tests/folder_browser.qml headless in a throwaway copy of the shell. Needs qs. Exits 0 when it passes.

    python3 tests/folder_browser.py
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import SETTINGS_WINDOW, Shell, script_errors, tagged


def main():
    with Shell("folder_browser.qml", *SETTINGS_WINDOW) as shell:
        (shell.home / "a#b?c%41" / "inside").mkdir(parents=True)
        out = shell.run(late="FOLDER FAIL timed out")

    lines = tagged(out, "FOLDER")
    # a script error ends the checks early, so it fails the run too
    errors = script_errors(out)
    passed = "FOLDER PASS" in lines and not errors
    print("\n".join(lines + errors))
    if not passed:
        print("--- full output ---\n" + out)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
