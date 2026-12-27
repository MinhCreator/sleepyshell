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
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

failures = []


def check(ok, what):
    print(("PASS  " if ok else "FAIL  ") + what)
    if not ok:
        failures.append(what)


def main():
    tmp = Path(tempfile.mkdtemp(prefix="opentest-"))
    try:
        shell, files, stand_ins = tmp / "shell", tmp / "files", tmp / "bin"
        shell.mkdir()
        for name in ("services", "components", "themes", "scripts"):
            shutil.copytree(ROOT / name, shell / name)
        shutil.copy(ROOT / "Theme.qml", shell / "Theme.qml")
        shutil.copy(ROOT / "tests" / "image_open.qml", shell / "shell.qml")
        files.mkdir()
        (files / "good one.png").write_bytes(b"\x89PNG\r\n\x1a\nrest")
        (files / "page.png").write_text("<!DOCTYPE html><script></script>")
        (files / "drawing.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
        os.mkfifo(files / "pipe.png")
        opened = tmp / "opened"
        stand_ins.mkdir()
        (stand_ins / "xdg-open").write_text(f'#!/bin/sh\nprintf "%s\\n" "$1" >> "{opened}"\n')
        (stand_ins / "xdg-open").chmod(0o755)
        apps_log = tmp / "apps.log"
        os.mkfifo(apps_log)
        # held open for writing too, so the reader sees no end between two writers
        log = os.open(apps_log, os.O_RDWR)

        env = {"PATH": f"{stand_ins}:{os.environ['PATH']}", "LANG": "C.UTF-8", "QT_QPA_PLATFORM": "offscreen",
               "OPENTEST_DIR": str(files), "SLEEPYSHELL_APPS_LOG": str(apps_log)}
        for var, name in (("HOME", "home"), ("XDG_RUNTIME_DIR", "run"), ("XDG_CONFIG_HOME", "home/config"),
                          ("XDG_CACHE_HOME", "home/cache"), ("XDG_STATE_HOME", "home/state"),
                          ("XDG_DATA_HOME", "home/data")):
            (tmp / name).mkdir(mode=0o700, parents=True, exist_ok=True)
            env[var] = str(tmp / name)

        out = subprocess.run(["dbus-run-session", "--", "timeout", "20", "qs", "--no-color", "-p", str(shell / "shell.qml")],
                             env=env, timeout=30, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout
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

        script = str(shell / "scripts" / "copyimage.sh")
        for name in ("drawing.svg", "pipe.png", "missing.png"):
            r = subprocess.run(["sh", script, str(files / name), "--open"], env=env, timeout=30)
            check(r.returncode == 1, f"not opened: {name}")
        check(opened.read_text().splitlines() == got, "nothing else reached xdg-open")
        print(f"image_open: {len(failures)} failures")
        return 1 if failures else 0
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    sys.exit(main())
