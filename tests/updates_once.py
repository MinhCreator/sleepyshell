#!/usr/bin/env python3
"""Two Bars asking for a check at the same time must start one check, and both must show its result.

Runs tests/updates_once.qml headless in a throwaway copy of the shell. pacman, paru and fakeroot are
fakes first on PATH, so the real scripts/checkupdates.sh runs and nothing reaches the system. Needs qs.
Exits 0 when there was one run and both Widgets show its count.

    python3 tests/updates_once.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# two repository updates and one from the AUR; every sync of the database is one line in $RUNS
FAKES = {
    "pacman": """case $1 in
    -Sy) echo run >>"$RUNS" ;;
    -Qu) printf 'one 1-1 -> 2-1\\ntwo 1-1 -> 2-1\\n' ;;
    -Si) ;;
    *) exit 1 ;;
esac""",
    "paru": "echo 'three 1-1 -> 2-1'",
    "fakeroot": 'shift\nexec "$@"',
}


def main():
    tmp = Path(tempfile.mkdtemp(prefix="updatestest-"))
    shell = tmp / "shell"
    try:
        shell.mkdir()
        for name in ("services", "components", "themes", "scripts", "sleepybar"):
            shutil.copytree(ROOT / name, shell / name)
        shutil.copy(ROOT / "Theme.qml", shell / "Theme.qml")
        shutil.copy(ROOT / "tests" / "updates_once.qml", shell / "shell.qml")

        (tmp / "bin").mkdir()
        for name, body in FAKES.items():
            (tmp / "bin" / name).write_text("#!/bin/sh\n" + body + "\n")
            (tmp / "bin" / name).chmod(0o755)
        runs = tmp / "runs"

        # nothing of the running session: no display, no bus, its own home and runtime folder
        env = {"PATH": f"{tmp / 'bin'}:{os.environ['PATH']}", "RUNS": str(runs), "LANG": "C.UTF-8",
               "QT_QPA_PLATFORM": "offscreen"}
        for var, name in (("HOME", "home"), ("XDG_RUNTIME_DIR", "run"), ("XDG_CONFIG_HOME", "home/config"),
                          ("XDG_CACHE_HOME", "home/cache"), ("XDG_STATE_HOME", "home/state"),
                          ("XDG_DATA_HOME", "home/data")):
            (tmp / name).mkdir(mode=0o700, parents=True, exist_ok=True)
            env[var] = str(tmp / name)

        try:
            # the timeout only fails the test; it is shorter than the service's own first check (20 s)
            out = subprocess.run(["qs", "--no-color", "-p", str(shell / "shell.qml")], env=env, timeout=15,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout
        except subprocess.TimeoutExpired as e:
            out = (e.stdout or b"").decode(errors="replace") + "\nUPDATESTEST timed out: no result\n"

        results = [line[line.index("UPDATESTEST"):] for line in out.splitlines() if "UPDATESTEST" in line]
        count = len(runs.read_text().splitlines()) if runs.exists() else 0
        passed = count == 1 and results == ["UPDATESTEST result 3 3"]
        print("\n".join(results))
        print(f"updates_once: {count} check run(s), wanted 1: {'PASS' if passed else 'FAIL'}")
        if not passed:
            print("--- full output ---\n" + out)
        return 0 if passed else 1
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    sys.exit(main())
