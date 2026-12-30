#!/usr/bin/env python3
"""The preview of a keybind import shows each command in full, also a long one, and names the options, first of all that it
works while the screen is locked.

Runs tests/keybind_preview.qml headless in a throwaway copy of the shell. Needs qs.

    python3 tests/keybind_preview.py
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import Shell, tagged


def main():
    with Shell("keybind_preview.qml", "data", "sleepysettings") as shell:
        out = shell.run(late="PREVIEWTEST FAIL timed out")
        lines = tagged(out, "PREVIEWTEST")
        passed = "PREVIEWTEST PASS" in lines
        print("\n".join(lines))
        if not passed:
            print("--- full output ---\n" + out)
        return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
