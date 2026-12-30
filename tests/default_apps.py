#!/usr/bin/env python3
"""Setting a default app is a success only when mimeapps.list holds it afterwards: xdg-mime exits 0 also when it could
not write the file. And a name with a backslash never reaches xdg-mime, whose awk would make a second line of it.

Runs scripts/defaultapps.py with its own HOME and a fake xdg-mime first on PATH. Needs python and sh. Exits 0 when
every case passes.

    python3 tests/default_apps.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# like xdg-mime: `default APP TYPE...`; $MODE says what reaches the file
FAKE = r"""#!/bin/sh
echo "$*" >>"$HOME/calls"
list="$XDG_CONFIG_HOME/mimeapps.list"
app=$2
shift 2
case $MODE in
    written) { echo '[Default Applications]'; for t in "$@"; do echo "$t=$app;"; done; } >"$list" ;;
    first) printf '[Default Applications]\n%s=%s\n' "$1" "$app" >"$list" ;;
    failed) echo 'no room' >&2; exit 4 ;;
esac
exit 0
"""
TWO = "a.desktop\\napplication\\57pdf=b.desktop"
# (what xdg-mime does, the app, is it a success, a part of the message)
CASES = [
    ("written", "good.desktop", True, ""),
    ("nothing", "good.desktop", False, "mimeapps.list does not hold it"),
    ("first", "good.desktop", False, "image/jpeg"),
    ("failed", "good.desktop", False, "no room"),
    ("written", TWO, False, "refused"),
]


def main():
    failures = []
    for mode, app, success, says in CASES:
        tmp = Path(tempfile.mkdtemp(prefix="defaultapps-"))
        try:
            apps = tmp / "data" / "applications"
            for d in (apps, tmp / "bin", tmp / "config"):
                d.mkdir(parents=True)
            for name in ("good.desktop", TWO):
                (apps / name).write_text("[Desktop Entry]\nName=Good\nExec=good\nMimeType=image/png;image/jpeg;\n")
            (tmp / "bin" / "xdg-mime").write_text(FAKE)
            (tmp / "bin" / "xdg-mime").chmod(0o755)
            env = {"PATH": f"{tmp / 'bin'}:{os.environ['PATH']}", "HOME": str(tmp), "XDG_DATA_HOME": str(tmp / "data"),
                   "XDG_DATA_DIRS": str(tmp / "none"), "XDG_CONFIG_HOME": str(tmp / "config"), "MODE": mode, "LANG": "C.UTF-8"}
            done = subprocess.run([sys.executable, "-I", "-B", str(ROOT / "scripts" / "defaultapps.py"), "apply", "image=" + app],
                                  env=env, capture_output=True, text=True, timeout=30)
            said = json.loads(done.stdout or "{}")
            if said.get("ok") is not success or (done.returncode == 0) is not success or says not in " ".join(said["errors"]) \
                    or len(said["errors"]) != (0 if success else 1):
                failures.append(f"xdg-mime {mode}, {app}: exit {done.returncode}, {said} {done.stderr[-300:]}")
            if app == TWO and (tmp / "calls").exists():
                failures.append(f"{app}: xdg-mime was called")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    for f in failures:
        print("FAIL:", f)
    print("default_apps:", "failed" if failures else "ok")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
