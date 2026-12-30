#!/usr/bin/env python3
"""Text from outside is cut to a fair length before a pattern that takes the square of it.

Runs tests/outside_regex.qml headless in a throwaway copy of the shell. Needs qs. Exits 0 when it passes.

    python3 tests/outside_regex.py
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import PRIVATE_BUS, Shell


def main():
    with Shell("outside_regex.qml", "sleepybar") as shell:
        # the timeout is what fails a pattern run on the whole text
        out = shell.run(wrap=PRIVATE_BUS, timeout=60)
    passed = "REGEXTEST PASS" in out
    print("outside_regex: PASS" if passed else "outside_regex: FAIL\n" + out)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
