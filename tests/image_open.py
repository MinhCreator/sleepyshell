#!/usr/bin/env python3
"""A click opens a file a notification names only when its first bytes say it is an image.

xdg-open picks the handler by content, so a web page named x.png opened in the browser. Runs
tests/image_open.qml headless in a throwaway copy of the shell, takes what it would launch from the apps log,
and runs that here with a stand-in xdg-open. Nothing is really opened. Needs qs. Exits 0 when every step passes.

    python3 tests/image_open.py
"""
import json
import os
import select
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import PRIVATE_BUS, Shell

failures = []


def check(ok, what):
    print(("PASS  " if ok else "FAIL  ") + what)
    if not ok:
        failures.append(what)


def main():
    with Shell("image_open.qml") as shell:
        files = shell.dir / "files"
        files.mkdir()
        (files / "good one.png").write_bytes(b"\x89PNG\r\n\x1a\nrest")
        (files / "page.png").write_text("<!DOCTYPE html><script></script>")
        (files / "drawing.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
        os.mkfifo(files / "pipe.png")
        opened = shell.dir / "opened"
        shell.stand_in("xdg-open", f'#!/bin/sh\nprintf "%s\\n" "$1" >> "{opened}"\n')
        apps_log = shell.dir / "apps.log"
        os.mkfifo(apps_log)
        # held open for writing too, so the reader sees no end between two writers
        log = os.open(apps_log, os.O_RDWR)

        extra = {"OPENTEST_DIR": str(files), "SLEEPYSHELL_APPS_LOG": str(apps_log)}
        env = shell.env(extra)
        out = shell.run(env=extra, wrap=PRIVATE_BUS, timeout=20)
        said = [line.split("OPENTEST ", 1)[1] for line in out.splitlines() if "OPENTEST " in line]
        if not said:
            check(False, "the harness said nothing\n" + out)
            return 1
        paths = json.loads(said[0])
        check(paths[:3] == ["", "", ""], f"a path with a NUL or a control character is refused: {paths[:3]}")
        check(paths[3] == str(files / "good one.png"), "an image path with a space is taken")

        data = b""
        while data.count(b"\n") < 2:
            if not select.select([log], [], [], 20)[0]:
                break
            data += os.read(log, 65536)
        os.close(log)
        launches = [json.loads(line[4:]) for line in data.decode().splitlines()]
        check(len(launches) == 2, f"two launches: {launches}")
        for argv in launches:
            subprocess.run(argv, env=env, timeout=30)
        got = opened.read_text().splitlines() if opened.exists() else []
        check(got == [str(files / "good one.png")], f"only the image is opened: {got}")

        script = str(shell.root / "scripts" / "copyimage.sh")
        for name in ("drawing.svg", "pipe.png", "missing.png"):
            r = subprocess.run(["sh", script, str(files / name), "--open"], env=env, timeout=30)
            check(r.returncode == 1, f"not opened: {name}")
        check(opened.read_text().splitlines() == got, "nothing else reached xdg-open")
        print(f"image_open: {len(failures)} failures")
        return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
