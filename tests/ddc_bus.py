#!/usr/bin/env python3
"""One command at a time talks to a monitor, also when the Shell and Sleepysettings send at once (scripts/ddc.py): a second
command for the same bus waits, one for another bus does not, the wait has a limit, and a lock that cannot be used stops nothing.

The script runs whole, but every /dev/i2c-N it opens is a stand-in made here (MONITOR below): no real bus is ever opened.
Needs python3. Exits 0 when every case passes.

    python3 tests/ddc_bus.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DDC = ROOT / "scripts" / "ddc.py"

# Runs ddc.py with a stand-in for the device: it says what happens on stdout ("EVENT ...") and, with HOLD, keeps the
# bus until a line comes in on stdin. Its clock moves only in sleep(), so that a limit takes no real time.
MONITOR = r'''
import fcntl, os, runpy, sys, time

real_open, real_flock, real_sleep, fd, now = os.open, fcntl.flock, time.sleep, None, 0.0

def say(what):
    print("EVENT", what, flush=True)

def fake_open(path, flags, *args, **kw):
    global fd
    if not str(path).startswith("/dev/"):
        return real_open(path, flags, *args, **kw)
    fd = real_open("/dev/null", os.O_RDWR)
    say("opened")
    if "HOLD" in os.environ:
        sys.stdin.readline()
    return fd

def fake_ioctl(got, *args):
    assert got == fd
    return 0

def fake_read(got, size):
    assert got == fd
    # brightness 40 of 100, as a monitor sends it
    msg = bytes([0x6E, 0x88, 0x02, 0x00, 0x10, 0x00, 0x00, 0x64, 0x00, 0x28])
    c = 0x50
    for b in msg:
        c ^= b
    return msg + bytes([c])

def fake_flock(*args):
    try:
        return real_flock(*args)
    except BlockingIOError:
        if now == 0.0:
            say("waits")
        raise

def fake_sleep(seconds):
    global now
    now += seconds
    real_sleep(seconds if "REAL_TIME" in os.environ else 0)

os.open, os.read, fcntl.ioctl, fcntl.flock = fake_open, fake_read, fake_ioctl, fake_flock
time.sleep, time.monotonic = fake_sleep, lambda: now
sys.argv = sys.argv[1:]
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
finally:
    say(f"ended after {now:.0f}")
'''

READING = json.dumps({"max": 100, "current": 40})
failures = []


def check(ok, what):
    if not ok:
        failures.append(what)
        print(f"ddc_bus: FAIL {what}")


class Command:
    """ddc.py on a stand-in monitor, with the runtime folder given ("" for none)."""

    def __init__(self, tmp, runtime, bus, *flags):
        env = {"PATH": os.environ["PATH"], "HOME": str(tmp), "LANG": "C.UTF-8"} | dict.fromkeys(flags, "1")
        if runtime != "":
            env["XDG_RUNTIME_DIR"] = str(runtime)
        self.proc = subprocess.Popen(["python3", "-I", str(tmp / "monitor.py"), str(DDC), "get", str(bus), "0x10"], env=env,
                                     cwd=tmp, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    def event(self):
        for line in self.proc.stdout:
            if line.startswith("EVENT "):
                return line[6:].strip()
        return "gone"

    def rest(self):
        """Let go of a held bus; what the command still says. The timeout only fails the test."""
        return self.proc.communicate("\n", timeout=30)[0]


def main():
    tmp = Path(tempfile.mkdtemp(prefix="ddcbustest-"))
    started = []

    def command(*args):
        started.append(Command(tmp, *args))
        return started[-1]

    try:
        (tmp / "monitor.py").write_text(MONITOR)
        run = tmp / "run"
        run.mkdir(mode=0o700)

        first = command(run, 7, "HOLD")
        check(first.event() == "opened", "the first command has the bus")
        second = command(run, 7, "REAL_TIME")
        got = second.event()
        check(got == "waits", f"a second command for the same bus waits: {got}")
        other = command(run, 8)
        got = other.event()
        check(got == "opened", f"a command for another bus does not wait: {got}")
        check(READING in other.rest(), "the command for the other bus gets its answer")
        check(READING in first.rest(), "the first command gets its answer")
        check(READING in second.rest(), "the second command gets its answer after the first")

        # the one before it never ends
        first = command(run, 7, "HOLD")
        check(first.event() == "opened", "the bus is free again")
        out = command(run, 7).rest()
        check(READING in out and "ended after 10" in out, f"a command goes on after 10 seconds behind one that hangs: {out}")
        first.rest()

        # a lock that cannot be used: the command runs without it, and makes nothing elsewhere
        locks = [p.name for p in run.iterdir()]
        check(len(locks) == 2, f"one lock file for each bus: {locks}")
        for name in ("linked", "blocked", "shared", "relative"):
            (tmp / name).mkdir(mode=0o700)
        for name in locks:
            (tmp / "linked" / name).symlink_to(tmp / "victim")
            (tmp / "blocked" / name).mkdir()
        (tmp / "shared").chmod(0o777)
        for what, runtime in (("no runtime folder", ""), ("a relative one", "relative"), ("a missing one", tmp / "missing"),
                              ("one that others can write", tmp / "shared"), ("a planted link", tmp / "linked"),
                              ("a folder in its place", tmp / "blocked")):
            out = command(runtime, 7).rest()
            check(READING in out, f"{what}: the command still works: {out}")
        check(not (tmp / "victim").exists(), "a planted link is not followed")
        check(not any(list((tmp / name).iterdir()) for name in ("shared", "relative")), "no lock in a folder that is not private")
    finally:
        for c in started:
            c.proc.kill()
            c.proc.wait()
        shutil.rmtree(tmp)
    print(f"ddc_bus: {len(failures)} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
