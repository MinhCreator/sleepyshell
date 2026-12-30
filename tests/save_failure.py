#!/usr/bin/env python3
"""A save that is not written (a read-only folder, a damaged file) must be answered "not saved", never "saved".

Runs tests/save_failure.qml headless in a throwaway copy of the shell, so the real
sleepysettings.toml is never touched. Needs qs, and a user other than root (the failure is
a read-only folder). Exits 0 when every step passes.

    python3 tests/save_failure.py
"""
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import Shell, tagged


def main():
    if os.geteuid() == 0:
        print("save_failure: run as a normal user, root writes into a read-only folder")
        return 1
    with Shell("save_failure.qml") as shell:
        # the timeout only fails the test: every step waits for a signal
        out = shell.run(late="SAVETEST FAIL timed out: a step got no answer")
        lines = tagged(out, "SAVETEST")
        passed = "SAVETEST PASS" in lines
        print("\n".join(lines))
        if not passed:
            print("--- full output ---\n" + out)
        return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
