#!/usr/bin/env python3
"""What the keyboard can do to the lock screen's password field.

Runs tests/lock_surface.qml headless in a throwaway copy of the shell: the real SleepylockSurface, no lock,
no PAM. Needs qs.

    python3 tests/lock_surface.py
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import Shell, tagged


def main():
    with Shell("lock_surface.qml", "sleepylock") as shell:
        # the lock must show whatever [palette] holds
        (shell.root / "sleepysettings.toml").write_text('[palette]\nsurface = 5\nprimary = "red"\non_surface = [1]\n')
        # far larger than the window the test shows it in
        (shell.dir / "big.ppm").write_bytes(b"P6 4000 3000 255\n" + bytes(4000 * 3000 * 3))
        # no session bus either, and none that could be started
        out = shell.run(env={"LOCKTEST_IMAGE": str(shell.dir / "big.ppm"),
                             "DBUS_SESSION_BUS_ADDRESS": "unix:path=/nonexistent"}, timeout=60)
        results = tagged(out, "LOCKTEST")
        passed = "LOCKTEST done" in results and not any("FAIL" in r for r in results)
        if "Theme: [palette]" not in out:
            passed = False
            results.append("FAIL the bad [palette] was not read")
        print("\n".join(results))
        print(f"lock_surface: {'PASS' if passed else 'FAIL'}")
        if not passed:
            print("--- full output ---\n" + out)
        return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
