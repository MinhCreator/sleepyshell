#!/usr/bin/env python3
"""CPU and memory are read only while something shows them, by one reader that starts no process.

Runs tests/sys_usage.qml headless in a throwaway copy of the shell, with stand-ins for sh, head and grep
that note what they were started with. Needs qs. Exits 0 when every step passes.

    python3 tests/sys_usage.py
"""
import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import Shell, tagged


def main():
    with Shell("sys_usage.qml", "sleepybar") as shell:
        log = shell.dir / "started"
        log.touch()
        for name in ("sh", "head", "grep"):
            shell.stand_in(name, f'#!/bin/sh\nprintf "%s\\n" "{name} $*" >> "{log}"\nexec {shutil.which(name)} "$@"\n')

        # the timeout only fails the test: every step waits for a signal
        out = shell.run(env={"USAGETEST_LOG": str(log)}, late="USAGETEST FAIL timed out: a sample never came")
        lines = tagged(out, "USAGETEST")
        passed = "USAGETEST PASS" in lines
        print("\n".join(lines))
        if not passed:
            print("--- full output ---\n" + out)
        return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
