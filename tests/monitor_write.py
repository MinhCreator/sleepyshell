#!/usr/bin/env python3
"""hyprconf.py write-monitors: the monitors file is written in place, after a dated copy, and only when it still holds the text
that Sleepysettings read. Without a copy nothing is written, and a write that stops halfway puts the old text back.

Runs the command on files in a throwaway folder that is also HOME. Needs python. Exits 0 when every case passes.

    python3 tests/monitor_write.py
"""
import json
import os
import resource
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "hyprconf.py"
OLD = 'hl.monitor({ output = "A", vrr = 1 }) -- ü\r\n'
NEW = 'hl.monitor({ output = "A", vrr = 2 }) -- ü\r\n'


def main():
    tmp = Path(tempfile.mkdtemp(prefix="monitorwrite-"))
    failures = []

    def check(what, ok):
        if not ok:
            failures.append(what)

    def run(path, old, new, limit=None):
        def small_disk():
            resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit))
        done = subprocess.run([sys.executable, "-I", str(SCRIPT), "write-monitors", str(path)],
                              input=json.dumps({"old": old, "new": new}).encode(), capture_output=True, timeout=30,
                              env={"HOME": str(tmp), "PATH": os.environ["PATH"]}, preexec_fn=small_disk if limit else None)
        try:
            return done.returncode, json.loads(done.stdout)
        except ValueError:
            return done.returncode, {"message": done.stderr.decode()[-300:]}

    def made(folder, text=OLD):
        p = tmp / folder / "monitors.lua"
        p.parent.mkdir()
        p.write_bytes(text.encode())
        p.chmod(0o640)
        return p

    def copies(p):
        return [c.read_bytes().decode() for c in p.parent.glob("monitors.lua.bak-*")]

    def text(p):
        return p.read_bytes().decode()

    try:
        p = made("plain")
        before = p.stat()
        code, answer = run(p, OLD, NEW)
        check(f"plain: {code} {answer}", code == 0 and answer.get("ok") is True)
        check("plain: the new text is not in the file", text(p) == NEW)
        check(f"plain: no dated copy of the old text: {copies(p)}", copies(p) == [OLD])
        check("plain: not in place", p.stat().st_ino == before.st_ino and p.stat().st_mode == before.st_mode)

        p = made("nocopy")
        p.parent.chmod(0o500)
        code, answer = run(p, OLD, NEW)
        p.parent.chmod(0o700)
        check(f"no copy: {code} {answer}", code == 1 and "left as it was" in answer["message"] and str(tmp) not in answer["message"])
        check("no copy: the file was written", text(p) == OLD and copies(p) == [])

        # the disk takes 300 bytes
        p = made("full", "-- mine\n")
        code, answer = run(p, "-- mine\n", NEW * 20, limit=300)
        check(f"full disk: {code} {answer}", code == 1 and "Could not write" in answer["message"] and "left as it was" in answer["message"] and str(tmp) not in answer["message"])
        check(f"full disk: the old text is not back: {text(p)!r}", text(p) == "-- mine\n" and copies(p) == ["-- mine\n"])

        p = made("byhand", OLD + "-- by hand\n")
        code, answer = run(p, OLD, NEW)
        check(f"changed by hand: {code} {answer}", code == 3 and answer.get("ok") is False)
        check("changed by hand: something was written", text(p) == OLD + "-- by hand\n" and copies(p) == [])

        p = made("gone")
        p.unlink()
        code, answer = run(p, OLD, NEW)
        check(f"gone: {code} {answer}", code == 3 and not p.exists())
        code, answer = run(p, "", NEW)
        check(f"new file: {code} {answer}", code == 0 and p.exists() and text(p) == NEW and copies(p) == [])
    finally:
        shutil.rmtree(tmp)
    for f in failures:
        print("FAIL:", f)
    print("monitor_write:", "failed" if failures else "ok")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
