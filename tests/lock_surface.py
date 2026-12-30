#!/usr/bin/env python3
"""What the keyboard can do to the lock screen's password field.

Runs tests/lock_surface.qml headless in a throwaway copy of the shell: the real SleepylockSurface, no lock,
no PAM. Needs qs.

    python3 tests/lock_surface.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    with tempfile.TemporaryDirectory(prefix="locksurface-") as tmp:
        tmp = Path(tmp)
        shell = tmp / "shell"
        shell.mkdir()
        for name in ("sleepylock", "services", "components", "themes", "scripts"):
            shutil.copytree(ROOT / name, shell / name)
        shutil.copy(ROOT / "Theme.qml", shell / "Theme.qml")
        shutil.copy(ROOT / "tests" / "lock_surface.qml", shell / "shell.qml")
        # the lock must show whatever [palette] holds
        (shell / "sleepysettings.toml").write_text('[palette]\nsurface = 5\nprimary = "red"\non_surface = [1]\n')
        # nothing of the running session: no display, no bus, its own home and runtime folder
        env = {"PATH": os.environ["PATH"], "LANG": "C.UTF-8", "QT_QPA_PLATFORM": "offscreen",
               "DBUS_SYSTEM_BUS_ADDRESS": "unix:path=/nonexistent", "DBUS_SESSION_BUS_ADDRESS": "unix:path=/nonexistent"}
        for var, name in (("HOME", "home"), ("XDG_RUNTIME_DIR", "run"), ("XDG_CONFIG_HOME", "home/config"),
                          ("XDG_CACHE_HOME", "home/cache"), ("XDG_STATE_HOME", "home/state"),
                          ("XDG_DATA_HOME", "home/data")):
            (tmp / name).mkdir(parents=True, exist_ok=True, mode=0o700)
            env[var] = str(tmp / name)
        # far larger than the window the test shows it in
        (tmp / "big.ppm").write_bytes(b"P6 4000 3000 255\n" + bytes(4000 * 3000 * 3))
        env["LOCKTEST_IMAGE"] = str(tmp / "big.ppm")
        try:
            out = subprocess.run(["qs", "-p", str(shell)], env=env, timeout=60, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True).stdout
        except subprocess.TimeoutExpired as e:
            out = (e.stdout or b"").decode(errors="replace") + "\ntimed out\n"
        results = [line[line.index("LOCKTEST"):] for line in out.splitlines() if "LOCKTEST" in line]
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
