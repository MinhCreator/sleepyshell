#!/usr/bin/env python3
"""A notification cannot fill the screen: its lines, lengths and buttons are bounded. Nor can the name of a device or a recording program.

Runs tests/notif_limits.qml headless in a throwaway copy of the shell. Needs qs. Exits 0 when it passes.

    python3 tests/notif_limits.py
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import PRIVATE_BUS, Shell, tagged


def main():
    with Shell("notif_limits.qml", "sleepybar") as shell:
        # the timeout only fails the test
        out = shell.run(wrap=PRIVATE_BUS, timeout=60)
    passed = "LIMITTEST PASS" in out
    said = tagged(out, "LIMITTEST")
    print("notif_limits: " + (said[0] if said else "no answer") if passed else "notif_limits: FAIL\n" + out)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
