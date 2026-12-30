#!/usr/bin/env python3
"""All controls of a monitor go through one queue: one command at a time, the newest value of a slider wins and always arrives,
a reading asked for before a change does not undo it, and factory reset and power are never sent. A monitor that is slow does
not hold up another one.

Runs tests/monitor_queue.qml headless in a throwaway copy of the services, with a stand-in for scripts/ddc.py. No monitor is
touched. Needs qs.

    python3 tests/monitor_queue.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Writes each command to a log when it starts and when it ends. Bus 8 tells its features only after the last write to bus 7,
# and then gives no answer. The first contrast is held until the harness has dragged the sliders.
STANDIN = r'''
import json, os, sys, time
log = os.environ["QUEUETEST_LOG"]
args = sys.argv[1:]
said = " ".join(args)

def write(what):
    with open(log, "a") as f:
        f.write(what + "\n")

def wait_for(what):
    while what not in open(log).read():
        time.sleep(0.02)

if args[0] == "list":
    print(json.dumps([{"output": o, "bus": b, "model": o, "access": True} for o, b in (("A", 7), ("B", 8))]))
elif args[0] == "probe":
    print(json.dumps({"devices": True, "adapters": {}}))
else:
    write("start " + said)
    # as slow as a quick monitor, so that two at once would show in the log
    time.sleep(0.1)
    if said == "set 7 0x12 77":
        wait_for("dragged")
    elif args[0] == "caps":
        if args[1] == "8":
            wait_for("end set 7 0x60 17")
        print(json.dumps({"model": "", "features": {"4": [], "5": [], "8": [], "16": [], "18": [], "20": [5, 11],
                                                    "96": [15, 17], "214": [1, 4]}}))
    elif args[1] == "8":
        print(json.dumps({"error": "no reply"}))
    elif args[0] == "get":
        print(json.dumps({"current": {"0x14": 5, "0x60": 15}.get(args[2], 50), "max": 100}))
    write("end " + said)
'''

# 0x10 brightness, 0x12 contrast, 0x14 colour preset, 0x60 input source
A = ["caps 7", "get 7 0x10", "get 7 0x12", "get 7 0x14", "get 7 0x60",
     # set while the readings were on their way
     "set 7 0x10 30", "set 7 0x12 77",
     # the end of the drag
     "set 7 0x12 90", "set 7 0x10 90", "set 7 0x60 17"]
# two failures in a row and it counts as off: the other two readings are not sent.
# What the user set meanwhile is, and the last one was asked for by name
B = ["caps 8", "get 8 0x10", "get 8 0x12", "set 8 0x12 40", "get 8 0x10"]


def main():
    tmp = Path(tempfile.mkdtemp(prefix="queuetest-"))
    shell = tmp / "shell"
    try:
        shell.mkdir()
        for name in ("services", "components", "themes", "scripts"):
            shutil.copytree(ROOT / name, shell / name)
        shutil.copy(ROOT / "Theme.qml", shell / "Theme.qml")
        shutil.copy(ROOT / "tests" / "monitor_queue.qml", shell / "shell.qml")
        (shell / "scripts" / "ddc.py").write_text(STANDIN)
        log = tmp / "log"

        # nothing of the running session: no display, no bus, its own home and runtime folder
        env = {"PATH": os.environ["PATH"], "LANG": "C.UTF-8", "QT_QPA_PLATFORM": "offscreen", "QUEUETEST_LOG": str(log),
               "DBUS_SYSTEM_BUS_ADDRESS": f"unix:path={tmp}/no-bus"}
        for var, name in (("HOME", "home"), ("XDG_RUNTIME_DIR", "run"), ("XDG_CONFIG_HOME", "home/config"),
                          ("XDG_CACHE_HOME", "home/cache"), ("XDG_STATE_HOME", "home/state"),
                          ("XDG_DATA_HOME", "home/data")):
            (tmp / name).mkdir(mode=0o700, parents=True, exist_ok=True)
            env[var] = str(tmp / name)
        try:
            # the timeout only fails the test
            out = subprocess.run(["qs", "--no-color", "-p", str(shell / "shell.qml")], env=env, timeout=45,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout
        except subprocess.TimeoutExpired as e:
            out = (e.stdout or b"").decode(errors="replace") + "\nQUEUETEST FAIL timed out\n"
        failures = [line.split("QUEUETEST ", 1)[1] for line in out.splitlines() if "QUEUETEST FAIL" in line]
        if "QUEUETEST END" not in out:
            failures.append("the harness did not reach its end")
        lines = log.read_text().splitlines() if log.exists() else []
        for bus, wanted in (("7", A), ("8", B)):
            got = [line for line in lines if line != "dragged" and line.split()[2] == bus]
            # each command ends before the next one starts. bus 7 may be read again at the end
            pairs = [f"{word} {c}" for c in wanted for word in ("start", "end")]
            if got[:len(pairs)] != pairs or any(" set " in line for line in got[len(pairs):]):
                failures.append(f"bus {bus}, wanted:\n  " + "\n  ".join(pairs) + "\ngot:\n  " + "\n  ".join(got))
        for f in failures:
            print(f"monitor_queue: {f}")
        if failures:
            print("--- full output ---\n" + out)
        print(f"monitor_queue: {len(failures)} failures")
        return 1 if failures else 0
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    sys.exit(main())
