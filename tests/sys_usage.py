#!/usr/bin/env python3
"""CPU and memory are read only while something shows them, by one reader that starts no process.

Runs tests/sys_usage.qml headless in a throwaway copy of the shell, with stand-ins for sh, head and grep
that note what they were started with. Needs qs. Exits 0 when every step passes.

    python3 tests/sys_usage.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    tmp = Path(tempfile.mkdtemp(prefix="usagetest-"))
    try:
        shell, stand_ins, log = tmp / "shell", tmp / "bin", tmp / "started"
        shell.mkdir()
        for name in ("services", "components", "themes", "scripts", "sleepybar"):
            shutil.copytree(ROOT / name, shell / name)
        shutil.copy(ROOT / "Theme.qml", shell / "Theme.qml")
        shutil.copy(ROOT / "tests" / "sys_usage.qml", shell / "shell.qml")
        log.touch()
        stand_ins.mkdir()
        for name in ("sh", "head", "grep"):
            stand_in = stand_ins / name
            stand_in.write_text(f'#!/bin/sh\nprintf "%s\\n" "{name} $*" >> "{log}"\nexec {shutil.which(name)} "$@"\n')
            stand_in.chmod(0o755)

        # nothing of the running session: no display, no bus, its own home and runtime folder
        env = {"PATH": f"{stand_ins}:{os.environ['PATH']}", "LANG": "C.UTF-8", "QT_QPA_PLATFORM": "offscreen",
               "USAGETEST_LOG": str(log)}
        for var, name in (("HOME", "home"), ("XDG_RUNTIME_DIR", "run"), ("XDG_CONFIG_HOME", "home/config"),
                          ("XDG_CACHE_HOME", "home/cache"), ("XDG_STATE_HOME", "home/state"),
                          ("XDG_DATA_HOME", "home/data")):
            (tmp / name).mkdir(mode=0o700, parents=True, exist_ok=True)
            env[var] = str(tmp / name)

        try:
            # the timeout only fails the test: every step waits for a signal
            out = subprocess.run(["qs", "--no-color", "-p", str(shell / "shell.qml")], env=env, timeout=30,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout
        except subprocess.TimeoutExpired as e:
            out = (e.stdout or b"").decode(errors="replace") + "\nUSAGETEST FAIL timed out: a sample never came\n"

        lines = [line[line.index("USAGETEST"):] for line in out.splitlines() if "USAGETEST" in line]
        passed = "USAGETEST PASS" in lines
        print("\n".join(lines))
        if not passed:
            print("--- full output ---\n" + out)
        return 0 if passed else 1
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    sys.exit(main())
