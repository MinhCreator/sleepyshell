#!/usr/bin/env python3
"""The automatic wallpaper changer goes on by name past a picture awww refuses and in a folder that is a link, a refused
wallpaper is not reported as a success, and only the user's own lock screen stops the changer.

Runs `scripts/theme.py` with its own HOME and /proc; awww, magick and matugen are fakes first on PATH. awww names a
picture with its links resolved, as the real one does, and refuses the names with "bad". Needs python and sh.
Exits 0 when every case passes.

    python3 tests/theme_changer.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FAKES = {
    "awww": """if [ "$1" = query ]; then
    [ ! -e "$HOME/now" ] || echo ": DP-1: 1x1, scale: 1, currently displaying: image: $(cat "$HOME/now")"
    exit 0
fi
case $2 in *bad*) exit 1 ;; esac
realpath "$2" >"$HOME/now" """,
    "magick": "cat >/dev/null; echo '  1: (1,2,3) #010203 x'",
    "matugen": "exit 0",
}


def main():
    tmp = Path(tempfile.mkdtemp(prefix="changer-"))
    failures = []
    try:
        (tmp / "bin").mkdir()
        (tmp / "proc").mkdir()
        for name, body in FAKES.items():
            (tmp / "bin" / name).write_text("#!/bin/sh\n" + body + "\n")
            (tmp / "bin" / name).chmod(0o755)
        real = tmp / "real"
        real.mkdir()
        for name in ("a.png", "b-bad.png", "c-bad.png", "d.png"):
            (real / name).write_bytes(b"\x89PNG\r\n\x1a\n")
        (tmp / "walls").symlink_to(real)
        (tmp / "settings.toml").write_text(f'[theme]\nwallpaperDir = "{tmp / "walls"}"\nwallpaperOrder = "name"\n')
        env = {"PATH": f"{tmp / 'bin'}:{os.environ['PATH']}", "HOME": str(tmp), "LANG": "C.UTF-8",
               "THEME_SETTINGS": str(tmp / "settings.toml"), "THEME_PROC": str(tmp / "proc")}

        def theme(*args, code=""):
            """One run; `code` runs first in the same process."""
            start = (f"import sys; sys.path.insert(0, {str(ROOT / 'scripts')!r}); import os, theme; {code}\n"
                     f"sys.exit(theme.main({list(args)!r}))")
            done = subprocess.run([sys.executable, "-I", "-B", "-c", start], env=env, cwd=tmp, stdin=subprocess.DEVNULL,
                                  capture_output=True, text=True, timeout=30)
            now = tmp / "now"
            return done, Path(now.read_text().strip()).name if now.exists() else ""

        for want in ("a.png", "d.png", "a.png"):
            done, now = theme("--auto")
            if now != want or done.returncode != 0:
                failures.append(f"--auto: {now!r} on screen instead of {want}, exit {done.returncode}: {done.stderr[-300:]}")
        done, now = theme(str(real / "b-bad.png"))
        if done.returncode != 11 or "not set" not in done.stderr:
            failures.append(f"a refused wallpaper: exit {done.returncode}: {done.stderr[-300:]!r}")

        lock = tmp / "proc" / "1"
        lock.mkdir()
        (lock / "cmdline").write_bytes(b"qs\0-p\0/x/sleepylock.qml\0")
        done, now = theme("--auto")
        if now != "a.png" or "locked" not in done.stdout:
            failures.append(f"the user's own lock: {now} on screen: {done.stdout}")
        # the same process, seen by a user it does not belong to
        done, now = theme("--auto", code="os.getuid = lambda: -1")
        if now != "d.png":
            failures.append(f"another user's lock stopped the changer: {done.stdout}{done.stderr[-300:]}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for f in failures:
        print("FAIL:", f)
    print("theme_changer:", "failed" if failures else "ok")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
