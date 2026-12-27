#!/usr/bin/env python3
"""The settings socket opens only in a runtime folder that is the user's alone.

Runs tests/socket_folder.qml headless in a throwaway copy of the shell, once for each kind of
XDG_RUNTIME_DIR. Needs qs, and a user other than root. Exits 0 when every case passes.
qs crashes at start where it cannot make its own files in the runtime folder, so a missing
folder and another user's are given straight to the check command that Settings runs.

    python3 tests/socket_folder.py

The throwaway folders go into $SOCKET_TEST_DIR, else ~/.cache: not under /tmp, which is
refused by name, and short enough for a socket path (108 bytes).
"""
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REFUSED_LINE = "no live link to the settings window"


def run(shell, tmp, runtime, opens, path, go):
    """One start of the harness: its report (None without one) and the whole output."""
    # nothing of the running session: no display, no bus, its own home
    env = {"PATH": path, "LANG": "C.UTF-8", "QT_QPA_PLATFORM": "offscreen", "XDG_RUNTIME_DIR": str(runtime),
           "SOCKETTEST_LINK": "1" if opens else "0", "SOCKETTEST_GO": str(go or "")}
    for var, name in (("HOME", "home"), ("XDG_CONFIG_HOME", "home/config"), ("XDG_CACHE_HOME", "home/cache"),
                      ("XDG_STATE_HOME", "home/state"), ("XDG_DATA_HOME", "home/data")):
        (tmp / name).mkdir(mode=0o700, parents=True, exist_ok=True)
        env[var] = str(tmp / name)
    try:
        # the timeout only fails the test: the harness waits for signals
        out = subprocess.run([shutil.which("qs"), "--no-color", "-p", str(shell / "shell.qml")], env=env, timeout=30,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout
    except subprocess.TimeoutExpired as e:
        return None, (e.stdout or b"").decode(errors="replace") + "\ntimed out: no report"
    for line in out.splitlines():
        if "SOCKETTEST " in line:
            return json.loads(line.split("SOCKETTEST ", 1)[1]), out
    return None, out


def main():
    if os.geteuid() == 0:
        print("socket_folder: run as a normal user, root owns the folder that must be refused")
        return 1
    base = Path(os.environ.get("SOCKET_TEST_DIR") or Path.home() / ".cache").resolve()
    if str(base).startswith(("/tmp/", "/var/tmp/", "/dev/shm/")) or str(base) in ("/tmp", "/var/tmp", "/dev/shm"):
        print(f"socket_folder: set SOCKET_TEST_DIR to a folder outside the shared ones, not {base}")
        return 1
    # the folder of another user, which only root could make: the kernel has one. It has no rights for
    # group or others, so nothing but its owner can get it refused
    foreign = Path("/proc/1/fd")
    info = foreign.stat()
    if info.st_uid != 0 or info.st_mode & 0o077 or not stat.S_ISDIR(info.st_mode):
        print(f"socket_folder: {foreign} is not a root-only folder here, the owner case would prove nothing")
        return 1

    base.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="s-", dir=base))
    shared = Path(tempfile.mkdtemp(prefix="s-", dir="/tmp"))
    fails = 0
    try:
        shell = tmp / "shell"
        shell.mkdir()
        for name in ("services", "components", "themes", "scripts", "sleepysettings"):
            shutil.copytree(ROOT / name, shell / name)
        shutil.copy(ROOT / "Theme.qml", shell / "Theme.qml")
        shutil.copy(ROOT / "tests" / "socket_folder.qml", shell / "shell.qml")
        name = "sleepyshell-settings-" + hashlib.md5(str(shell).encode()).hexdigest()[:12] + ".sock"
        if len(os.fsencode(tmp / "to-good" / name)) > 107:
            print(f"socket_folder: {base} is too long for a socket path, set SOCKET_TEST_DIR to a shorter one")
            return 1

        def folder(label, mode):
            made = tmp / label
            made.mkdir()
            made.chmod(mode)
            return made

        def link(label, target):
            made = tmp / label
            made.symlink_to(target)
            return made

        def only(label, *commands):
            """A PATH with these commands and no others."""
            made = folder(label, 0o700)
            for command in ("qs", *commands):
                (made / command).symlink_to(shutil.which(command))
            return str(made)

        # a stat that waits until the harness says that the shell folder is known: the slow folder check
        go = tmp / "go"
        os.mkfifo(go)
        slow = only("slow-stat", "sh", "realpath")
        (Path(slow) / "stat").write_text(f'#!/bin/sh\nread -r _ <"$SOCKETTEST_GO"\nexec {shutil.which("stat")} "$@"\n')
        (Path(slow) / "stat").chmod(0o755)

        good = folder("good", 0o700)
        bad = folder("bad", 0o755)
        path = os.environ["PATH"]
        # label, XDG_RUNTIME_DIR, the folder the socket must be in (None: refused), PATH
        cases = [
            ("own folder, 0700", good, good, path),
            ("own folder, slow check", good, good, slow),
            ("0755", bad, None, path),
            ("0755, slow check", bad, None, slow),
            ("0770", folder("group", 0o770), None, path),
            ("link to a good folder", link("to-good", good), good, path),
            ("link to a 0755 folder", link("to-bad", bad), None, path),
            ("under /tmp", shared, None, path),
            ("link into /tmp", link("to-tmp", shared), None, path),
            ("no stat command", good, None, only("no-stat", "sh", "realpath")),
            ("no sh command", good, None, only("no-sh", "stat", "realpath")),
        ]
        check = None
        for label, runtime, opens, path in cases:
            report, out = run(shell, tmp, runtime, opens is not None, path, go if path == slow else None)
            command = report.pop("check", None) if report else None
            check = check or command
            # one path and no other on the way there: an unchecked one must never be opened
            want = {"path": f"{opens}/{name}" if opens else "", "paths": [f"{opens}/{name}"] if opens else [], "refused": opens is None,
                    "serving": opens is not None, "linked": opens is not None, "unset": ""}
            lines = out.count(REFUSED_LINE)
            ok = report == want and lines == (0 if opens else 1)
            fails += not ok
            print(f"{'ok  ' if ok else 'FAIL'} {label}")
            if not ok:
                print(f"     wanted {want}, {0 if opens else 1} log line\n     got    {report}, {lines} log line")
                if report is None:
                    print(out)
        # label, the folder to check, what the check prints ("": refused, so also a failing exit)
        checks = [
            ("check: own folder", good, str(good)),
            ("check: missing folder", tmp / "missing", ""),
            ("check: link to nothing", link("to-missing", tmp / "missing"), ""),
            ("check: a file, not a folder", shell / "shell.qml", ""),
            ("check: another user's folder", foreign, ""),
        ]
        for label, target, want in checks:
            got = subprocess.run([*check, str(target)], capture_output=True, text=True) if check else None
            ok = got is not None and got.stdout == want and (got.returncode == 0) == bool(want)
            fails += not ok
            print(f"{'ok  ' if ok else 'FAIL'} {label}")
            if not ok:
                print("     Settings has no folder check" if got is None else
                      f"     wanted {want!r}, got {got.stdout!r}, exit {got.returncode}")
        total = len(cases) + len(checks)
        print("socket_folder: PASS" if not fails else f"socket_folder: FAILED {fails} of {total}")
        return 1 if fails else 0
    finally:
        shutil.rmtree(tmp)
        shutil.rmtree(shared)


if __name__ == "__main__":
    sys.exit(main())
