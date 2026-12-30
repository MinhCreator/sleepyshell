#!/usr/bin/env python3
"""A KeePassXC card updated in place names the new reader, not the previous one.

Runs tests/caller_update.qml headless in a throwaway copy of the shell. Needs qs. Exits 0 when it passes.

    python3 tests/caller_update.py
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import PRIVATE_BUS, Shell


def main():
    with Shell("caller_update.qml", "sleepybar") as shell:
        # the timeout only fails the test
        out = shell.run(wrap=PRIVATE_BUS, timeout=20)
    passed = "CALLERTEST PASS" in out
    print("caller_update: PASS" if passed else "caller_update: FAIL\n" + out)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
