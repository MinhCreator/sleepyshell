#!/usr/bin/env python3
"""A lock screen that dies must not leave the launch guard (sleepylock.lock) taken.

The lock starts helpers (gdbus monitor) that outlive it when it is killed or crashes. With the flock's file
descriptor inherited by them, every later lock from the Bar or hypridle exited 75 without a word.
Runs the command of services/SleepylockLauncher.qml's kind (hypridle.conf's lock_cmd, from scripts/idle.py)
and the launcher's own, each with a fake qs that leaves a child behind and dies: the guard is free again and the user
is told. Needs flock.

    python3 tests/lock_flock.py
"""
import fcntl
import os
import re
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def free(path):
    with open(path) as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
    return True


def launcher_command():
    text = (ROOT / "services" / "SleepylockLauncher.qml").read_text()
    script = re.search(r"execDetached\(\[\"sh\", \"-c\", '(.*?)', \"sh\"", text, re.S).group(1)
    return ["sh", "-c", script, "sh", "/nowhere/sleepylock.qml"]


def idle_command(env):
    out = subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / "idle.py"), "--print", "--ac"], env=env,
                         capture_output=True, text=True, check=True).stdout
    return ["sh", "-c", re.search(r"^    lock_cmd = (.*)$", out, re.M).group(1)]


def main():
    bad = 0
    with tempfile.TemporaryDirectory(prefix="lockflock-") as tmp:
        tmp = Path(tmp)
        (tmp / "bin").mkdir()
        (tmp / "run").mkdir(mode=0o700)
        # a lock screen that starts a helper that runs until it is killed, then dies; the helper's output is not the test's pipe
        for name, body in {"qs": 'tail -f /dev/null >/dev/null 2>&1 &\necho $! >"$PIDFILE"\nexit 1', "notify-send": 'echo "$*" >"$NOTED"',
                           "systemd-run": "exit 1"}.items():
            (tmp / "bin" / name).write_text("#!/bin/sh\n" + body + "\n")
            (tmp / "bin" / name).chmod(0o755)
        env = {"PATH": f"{tmp / 'bin'}:{os.environ['PATH']}", "HOME": str(tmp), "XDG_RUNTIME_DIR": str(tmp / "run"),
               "XDG_CONFIG_HOME": str(tmp / "config"), "PIDFILE": str(tmp / "pid"), "NOTED": str(tmp / "noted"),
               "SLEEPYSHELL_SETTINGS": str(tmp / "none.toml")}
        for name, command in (("launcher", launcher_command()), ("hypridle lock_cmd", idle_command(env))):
            (tmp / "noted").unlink(missing_ok=True)
            subprocess.run(command, env=env, timeout=30)
            said = (tmp / "noted").exists()
            print(f"lock_flock: {name}: a lock that failed says so: {'PASS' if said else 'FAIL'}")
            bad |= not said
            child = int((tmp / "pid").read_text())
            try:
                ok = free(tmp / "run" / "sleepylock.lock")
            finally:
                os.kill(child, signal.SIGKILL)
            print(f"lock_flock: {name}: guard free after the lock died: {'PASS' if ok else 'FAIL'}")
            bad |= not ok
            # another lock holds the guard: nothing failed, so nothing is said
            (tmp / "noted").unlink(missing_ok=True)
            (tmp / "pid").unlink(missing_ok=True)
            with open(tmp / "run" / "sleepylock.lock") as f:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                subprocess.run(command, env=env, timeout=30)
            quiet = not (tmp / "noted").exists() and not (tmp / "pid").exists()
            print(f"lock_flock: {name}: quiet while another lock runs: {'PASS' if quiet else 'FAIL'}")
            bad |= not quiet
            # a guard that cannot be opened must not keep the lock from starting
            guard = tmp / "run" / "sleepylock.lock"
            guard.unlink()
            guard.mkdir()
            guard.chmod(0)
            subprocess.run(command, env=env, timeout=30)
            started = (tmp / "pid").exists()
            if started:
                os.kill(int((tmp / "pid").read_text()), signal.SIGKILL)
            guard.rmdir()
            print(f"lock_flock: {name}: starts without a usable guard: {'PASS' if started else 'FAIL'}")
            bad |= not started
        # hypridle as a systemd unit: the trial scope works, the real one does not
        (tmp / "bin" / "systemd-run").write_text('#!/bin/sh\ncase "$*" in *"-- true") exit 0 ;; esac\nexit 1\n')
        (tmp / "pid").unlink(missing_ok=True)
        subprocess.run(idle_command(env), env=env | {"INVOCATION_ID": "1"}, timeout=30)
        started = (tmp / "pid").exists()
        if started:
            os.kill(int((tmp / "pid").read_text()), signal.SIGKILL)
        print(f"lock_flock: hypridle lock_cmd: starts when its scope cannot be made: {'PASS' if started else 'FAIL'}")
        bad |= not started
    return bad


if __name__ == "__main__":
    sys.exit(main())
