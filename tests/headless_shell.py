#!/usr/bin/env python3
"""A test's headless Shell reaches nothing of the session it was started from, and nothing of it stays behind.

Runs tests/headless_shell.qml through tests/_headless.py. Needs qs and busctl. Exits 0 when every step passes.

    python3 -I tests/headless_shell.py
"""
import os
import select
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import PRIVATE_BUS, Shell, tagged

LATE = "PROBETEST late"
failures = []


def check(ok, what):
    print(("PASS  " if ok else "FAIL  ") + what)
    if not ok:
        failures.append(what)


def reach():
    # a session that must not be seen, whatever the one running this test has
    for var in ("HOME", "WAYLAND_DISPLAY", "DBUS_SESSION_BUS_ADDRESS", "DBUS_SYSTEM_BUS_ADDRESS"):
        os.environ[var] = "/leaked"
    with Shell("headless_shell.qml") as shell:
        out = shell.run(env={"PROBE": "reach"})
        got = dict(line.split(" ", 1)[1].rsplit(" ", 1) for line in tagged(out, "PROBETEST"))
        for name, wanted in (("system bus", "refused"), ("user bus", "refused"), ("HOME", f"{shell.dir}/home"),
                             ("WAYLAND_DISPLAY", "unset"), ("DBUS_SESSION_BUS_ADDRESS", "unset"),
                             ("DBUS_SYSTEM_BUS_ADDRESS", f"unix:path={shell.dir}/no-bus")):
            check(got.get(name) == wanted, f"{name}: {got.get(name)}, wanted {wanted}")
        if failures:
            print("--- full output ---\n" + out)


def private_bus():
    """a session bus of the run's own, and still no system bus"""
    os.environ["DBUS_SESSION_BUS_ADDRESS"] = "/leaked"
    with Shell("headless_shell.qml") as shell:
        out = shell.run(env={"PROBE": "reach"}, wrap=PRIVATE_BUS)
        got = dict(line.split(" ", 1)[1].rsplit(" ", 1) for line in tagged(out, "PROBETEST"))
        for name, wanted in (("system bus", "refused"), ("user bus", "reached")):
            check(got.get(name) == wanted, f"private bus, {name}: {got.get(name)}, wanted {wanted}")


def hang():
    """past the time limit, with a program the Shell started, and a folder the test took its own rights from"""
    started = None
    with Shell("headless_shell.qml") as shell:
        pid = shell.dir / "pid"
        shell.stand_in("forever", f'#!/bin/sh\necho $$ >"{pid}"\nexec sleep infinity\n')
        out = shell.run(env={"PROBE": "hang"}, timeout=10, late=LATE)
        check(out.endswith("\n" + LATE), "a Shell past its time limit is said to be late")
        check(pid.exists(), "the Shell had started its program")
        if pid.exists():
            try:
                started = os.pidfd_open(int(pid.read_text()))
            except ProcessLookupError:
                pass  # ended and collected already
        shell.root.chmod(0o555)
    if started is not None:
        check(bool(select.select([started], [], [], 5)[0]), "the program the Shell started is gone")
        os.close(started)
    check(not shell.dir.exists(), "the folder is gone")


def failed():
    try:
        with Shell("headless_shell.qml") as shell:
            raise KeyError("the test failed")
    except KeyError:
        pass
    check(not shell.dir.exists(), "the folder is gone after a test that failed")


def main():
    reach()
    private_bus()
    hang()
    failed()
    print(f"headless_shell: {len(failures)} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
