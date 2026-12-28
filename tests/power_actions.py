#!/usr/bin/env python3
"""The critical battery action runs unless the charger is plugged in, and a sleep or lock that fails says so.

A charge that jitters one percent above the limit, or a battery without a state, in the last second of the countdown
dropped the announced suspend without a word. A failed suspend, hibernate or lock was silent too: a closed laptop
stayed on and unlocked. A battery that appears, as at each start, was taken for an empty one before its percent was
known. Runs tests/power_actions.qml headless in a throwaway copy of the shell, with stand-ins for systemctl, loginctl
and notify-send first on PATH: nothing sleeps and nothing is locked. Needs qs. Exits 0 when every step passes.

    python3 tests/power_actions.py
"""
import os
import select
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# each writes one line: its parent (the shell that waits for it), its name and its arguments
FAKE = '#!/bin/sh\necho "$PPID ${0##*/} $*" >"$SEEN"\n'
STAND_IN = """pragma Singleton
import QtQuick
import Quickshell
Singleton {
    function notify(urgency, title, body) { console.log("POWERTEST said " + title); }
    function systemctl(verb) { console.log("POWERTEST did " + verb); }
    function custom(cmd) { console.log("POWERTEST did " + cmd); }
}
"""
BATTERY = {
    "appears just above the limit": ["said Battery low"],
    "appears at the limit": ["said Battery critical", "did suspend"],
    "appears empty": ["said Battery critical", "did suspend"],
    "falls to empty": ["said Battery critical", "did suspend"],
    "just above the limit": ["said Battery critical", "did suspend"],
    "no state, on battery": ["said Battery critical", "did suspend"],
    "no reading, then discharging": ["said Battery critical", "did suspend"],
    "no reading, then charging": ["said Battery critical", "said Charger connected"],
    "charging": ["said Battery critical", "said Charger connected"],
    "limit lowered": ["said Battery critical"],
    "much higher, then low again": ["said Battery critical", "said Battery critical"],
}
SLEEP, LOCK = "systemctl --no-ask-password hibernate", "loginctl lock-session"
SAID = "notify-send -u critical -a Sleepy Shell "
# what is run, what fails, and every program that has to run then, in order
COMMANDS = [
    ("lid hibernate", "systemctl", [SLEEP, LOCK, SAID + f"The machine did not hibernate {SLEEP}: no swap"]),
    ("lid hibernate", "systemctl loginctl", [SLEEP, LOCK, SAID + f"The machine did not hibernate {SLEEP}: no swap "
                                             "The screen could not be locked either."]),
    ("lid lock", "loginctl", [LOCK, SAID + f"The screen was not locked {LOCK}: no swap"]),
    ("menu 0", "loginctl", [LOCK, SAID + f"Lock did not work {LOCK}: no swap"]),
    ("menu 1", "systemctl", ["systemctl suspend", SAID + "Sleep did not work systemctl suspend: no swap"]),
    ("lid hibernate", "", [SLEEP]),
    ("menu 0", "", [LOCK]),
]

failures = []


def check(ok, what):
    print(("PASS  " if ok else "FAIL  ") + what)
    if not ok:
        failures.append(what)


def start(tmp, name, what, stand_in=False, **more):
    """Run the harness to its end and return what it printed."""
    shell = tmp / name / "shell"
    shell.mkdir(parents=True)
    for folder in ("services", "components", "themes", "scripts", "sleepybar"):
        shutil.copytree(ROOT / folder, shell / folder)
    shutil.copy(ROOT / "Theme.qml", shell / "Theme.qml")
    shutil.copy(ROOT / "tests" / "power_actions.qml", shell / "shell.qml")
    # the menu without its window: a layer surface needs the real session
    menu = shell / "sleepybar" / "popups" / "session" / "SessionMenu.qml"
    head, window, _ = menu.read_text().partition("    PanelWindow {\n")
    assert window, "the stand-in no longer fits SessionMenu.qml"
    menu.write_text(head + "}\n")
    if stand_in:
        (shell / "services" / "PowerActions.qml").write_text(STAND_IN)
    # nothing of the running session: no display, no bus, its own home and runtime folder
    env = {"PATH": f"{tmp / 'bin'}:{os.environ['PATH']}", "LANG": "C.UTF-8", "QT_QPA_PLATFORM": "offscreen",
           "POWERTEST": what, **more}
    for var, folder in (("HOME", "home"), ("XDG_RUNTIME_DIR", "run"), ("XDG_CONFIG_HOME", "home/config"),
                        ("XDG_CACHE_HOME", "home/cache"), ("XDG_STATE_HOME", "home/state"), ("XDG_DATA_HOME", "home/data")):
        (tmp / name / folder).mkdir(mode=0o700, parents=True, exist_ok=True)
        env[var] = str(tmp / name / folder)
    try:
        # the timeout only fails the test
        return subprocess.run(["qs", "--no-color", "-p", str(shell / "shell.qml")], env=env, timeout=40,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout
    except subprocess.TimeoutExpired as e:
        return (e.stdout or b"").decode(errors="replace") + "\ntimed out\n"


def battery(tmp):
    out = start(tmp, "battery", "battery", stand_in=True)
    seen, case = {}, None
    for line in (x.split("POWERTEST ")[1] for x in out.splitlines() if "POWERTEST " in x):
        if line.startswith("case "):
            case = seen.setdefault(line[5:], [])
        elif line != "end" and case is not None:
            case.append(line)
    for name, wanted in BATTERY.items():
        check(seen.get(name) == wanted, f"battery, {name}: {seen.get(name)}, wanted {wanted}")
    if failures:
        print("--- full output ---\n" + out)


def commands(tmp):
    seen = tmp / "seen"
    os.mkfifo(seen)
    for name in ("systemctl", "loginctl", "notify-send"):
        fails = f'case " $FAILS " in *" {name} "*) echo "no swap" >&2; exit 1 ;; esac\n'
        (tmp / "bin" / name).write_text(FAKE + fails)
        (tmp / "bin" / name).chmod(0o755)
    # open for both, so the end of one writer is not the end of the file
    pipe = os.open(seen, os.O_RDWR)
    for i, (what, fails, wanted) in enumerate(COMMANDS):
        out = start(tmp, f"command{i}", what, SEEN=str(seen), FAILS=fails)
        got, waiter = b"", None
        while got.count(b"\n") < len(wanted) and select.select([pipe], [], [], 5)[0]:
            got += os.read(pipe, 65536)
        lines = [line.split(" ", 1) for line in got.decode().splitlines()]
        if lines:
            # the shell that ran them ends after its last program: nothing more can come then
            try:
                waiter = os.pidfd_open(int(lines[0][0]))
            except ProcessLookupError:
                pass
            if waiter is not None:
                select.select([waiter], [], [], 5)
                os.close(waiter)
            while select.select([pipe], [], [], 0)[0]:
                lines += [line.split(" ", 1) for line in os.read(pipe, 65536).decode().splitlines()]
        ran = [line[1] for line in lines]
        check(ran == wanted, f"{what}, failing: {fails or 'nothing'}: ran {ran}, wanted {wanted}")
        if ran != wanted:
            print("--- full output ---\n" + out)
    os.close(pipe)


def main():
    tmp = Path(tempfile.mkdtemp(prefix="powertest-"))
    try:
        (tmp / "bin").mkdir()
        battery(tmp)
        commands(tmp)
        print(f"power_actions: {len(failures)} failures")
        return 1 if failures else 0
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    sys.exit(main())
