#!/usr/bin/env python3
"""A cut label shows in full in the tooltip as text: a device's name is never markup.

Runs tests/field_label.qml headless in a throwaway copy of the shell. Needs qs. Exits 0 when it passes.

    python3 tests/field_label.py
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import PRIVATE_BUS, Shell


def main():
    with Shell("field_label.qml", "sleepysettings") as shell:
        # the timeout only fails the test
        out = shell.run(wrap=PRIVATE_BUS, timeout=20)
    passed = "LABELTEST PASS" in out
    print("field_label: PASS" if passed else "field_label: FAIL\n" + out)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
