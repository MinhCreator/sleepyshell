#!/usr/bin/env python3
"""A save that is not written (a read-only folder, a damaged file) must be answered "not saved", never "saved".

Runs tests/save_failure.qml headless in a throwaway copy of the shell, so the real
sleepysettings.toml is never touched. Needs qs, and a user other than root (the failure is
a read-only folder). Exits 0 when every step passes.

    python3 tests/save_failure.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    if os.geteuid() == 0:
        print("save_failure: run as a normal user, root writes into a read-only folder")
        return 1
    tmp = Path(tempfile.mkdtemp(prefix="savetest-"))
    shell = tmp / "shell"
    try:
        shell.mkdir()
        for name in ("services", "components", "themes", "scripts"):
            shutil.copytree(ROOT / name, shell / name)
        shutil.copy(ROOT / "Theme.qml", shell / "Theme.qml")
        shutil.copy(ROOT / "tests" / "save_failure.qml", shell / "shell.qml")

        # nothing of the running session: no display, no bus, its own home and runtime folder
        env = {"PATH": os.environ["PATH"], "LANG": "C.UTF-8", "QT_QPA_PLATFORM": "offscreen"}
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
            out = (e.stdout or b"").decode(errors="replace") + "\nSAVETEST FAIL timed out: a step got no answer\n"

        lines = [line[line.index("SAVETEST"):] for line in out.splitlines() if "SAVETEST" in line]
        passed = "SAVETEST PASS" in lines
        print("\n".join(lines))
        if not passed:
            print("--- full output ---\n" + out)
        return 0 if passed else 1
    finally:
        if shell.is_dir():
            shell.chmod(0o755)
        shutil.rmtree(tmp)


if __name__ == "__main__":
    sys.exit(main())
