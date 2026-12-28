#!/usr/bin/env python3
"""The lock command of hypridle.conf still starts the lock screen when the shell's folder has #, $ or braces in its name.

Runs `scripts/idle.py --print` from a throwaway copy in such a folder, reads lock_cmd the way hyprlang does (its
parseLine: # starts a comment, ## is one #, $NAME is an environment variable, {{ starts a sum, a backslash before a brace is dropped) and runs it with sh and a
fake qs that records the path it got. Needs python, sh and flock. Exits 0 when every case passes.

    python3 tests/idle_lock_path.py
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAMES = ["plain", "c# projects", "a##b###c", "$HOME and $XDG_RUNTIME_DIR", "{{1+1}} {{{x", "it's #1 $'q'", r"a\{{1+1}} b\}} c\{d\}"]


def hyprlang(line, env):
    """The value of a `key = value` line, as hyprlang 0.6 reads it (src/config.cpp, CConfig::parseLine)."""
    line = line.strip()
    at = line.find("#")
    while at >= 0:
        if line[at + 1:at + 2] != "#":
            line = line[:at]
            break
        line = line[:at + 1] + line[at + 2:]
        at = line.find("#", at + 2)
    value = line.partition("=")[2].strip()
    for name in sorted(env, key=len, reverse=True):
        value = value.replace("$" + name, env[name])
    assert not re.search(r"(?<!\\)\{\{", value), "hyprlang would read a sum: " + value
    return re.sub(r"\\([{}])", r"\1", value)


def main():
    tmp = Path(tempfile.mkdtemp(prefix="idlelock-"))
    failures = []
    try:
        (tmp / "bin").mkdir()
        fakes = {"qs": 'printf "%s" "$3" >"$OUT"',
                 "systemd-run": 'while [ "$1" != -- ]; do shift; done; shift; exec "$@"'}
        for name, body in fakes.items():
            (tmp / "bin" / name).write_text("#!/bin/sh\n" + body + "\n")
            (tmp / "bin" / name).chmod(0o755)
        (tmp / "run").mkdir(mode=0o700)
        env = {"PATH": f"{tmp / 'bin'}:{os.environ['PATH']}", "HOME": str(tmp / "home"), "OUT": str(tmp / "got"),
               "XDG_RUNTIME_DIR": str(tmp / "run")}
        for name in NAMES:
            shell = tmp / name / "shell"
            shutil.copytree(ROOT / "scripts", shell / "scripts")
            done = subprocess.run([sys.executable, "-I", "-B", str(shell / "scripts" / "idle.py"), "--print", "--ac"],
                                  env=env, cwd=tmp, capture_output=True, text=True, timeout=60)
            line = next((x for x in done.stdout.splitlines() if x.strip().startswith("lock_cmd")), "")
            # without and with the scope of its own that a hypridle run by systemd gives the lock
            for unit in ({}, {"INVOCATION_ID": "1"}):
                (tmp / "got").unlink(missing_ok=True)
                try:
                    subprocess.run(["sh", "-c", hyprlang(line, env | unit)], env=env | unit, cwd=tmp,
                                   capture_output=True, timeout=60)
                except AssertionError as exc:
                    failures.append(f"{name!r}: {exc}")
                    continue
                got = (tmp / "got").read_text() if (tmp / "got").exists() else None
                if got != str(shell / "sleepylock.qml"):
                    failures.append(f"{name!r} {unit}: qs got {got!r}")

        shell = tmp / "two\nlines" / "shell"
        shutil.copytree(ROOT / "scripts", shell / "scripts")
        done = subprocess.run([sys.executable, "-I", "-B", str(shell / "scripts" / "idle.py"), "--print", "--ac"],
                              env=env, cwd=tmp, capture_output=True, text=True, timeout=60)
        if done.returncode != 7 or "lock_cmd" in done.stdout:
            failures.append(f"a line break in the folder name: exit {done.returncode}, wrote {done.stdout!r}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for f in failures:
        print("FAIL:", f)
    print("idle_lock_path:", "failed" if failures else "ok")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
