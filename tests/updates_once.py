#!/usr/bin/env python3
"""Two Bars asking for a check at the same time must start one check, and both must show its result.

Runs tests/updates_once.qml headless in a throwaway copy of the shell. pacman, paru and fakeroot are
fakes first on PATH, so the real scripts/checkupdates.sh runs and nothing reaches the system. Needs qs.
Exits 0 when there was one run and both Widgets show its count.

    python3 tests/updates_once.py
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import Shell, tagged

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
    with Shell("updates_once.qml", "sleepybar") as shell:
        for name, body in FAKES.items():
            shell.stand_in(name, "#!/bin/sh\n" + body + "\n")
        runs = shell.dir / "runs"

        # the timeout only fails the test; it is shorter than the service's own first check (20 s)
        out = shell.run(env={"RUNS": str(runs)}, timeout=15, late="UPDATESTEST timed out: no result")
        results = tagged(out, "UPDATESTEST")
        count = len(runs.read_text().splitlines()) if runs.exists() else 0
        passed = count == 1 and results == ["UPDATESTEST result 3 3"]
        print("\n".join(results))
        print(f"updates_once: {count} check run(s), wanted 1: {'PASS' if passed else 'FAIL'}")
        if not passed:
            print("--- full output ---\n" + out)
        return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
