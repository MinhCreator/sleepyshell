#!/usr/bin/env python3
"""hypridle must keep running whatever the charger does, and an old hypridle.conf must be reported.

systemd refuses a sixth start of a unit within 10 s and leaves it failed: a loose plug, which makes the Bar run
idle.py --background at each change, ended hypridle, and with it the idle lock and the lock before sleep.
A run that systemd does not answer, or that is killed between the write and the restart, must not leave the old timers
for good, and screens dimmed by a hypridle that is replaced must not stay dark. A run that waited for another one must
not write the settings it read before that.
Runs scripts/idle.py with a stand-in systemctl that counts starts like systemd; no real unit is touched.

    python3 tests/idle_restart.py
"""
import fcntl
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# state: active, inactive or failed; starts: starts since the counter was reset (the limit of 5 is systemd's default)
SYSTEMCTL = """#!/bin/sh
cd "$UNITDIR" || exit 1
echo "$*" >>calls
case "$*" in
    *is-active*) [ "$(cat state)" = active ] ;;
    *show*--value*)
        [ ! -e mute ] || { echo 'Failed to connect to bus' >&2; exit 1; }
        [ ! -e deadly ] || { rm deadly; kill -9 $PPID; exit 1; }
        cat state ;;
    *reset-failed*) echo 0 >starts; [ "$(cat state)" != failed ] || echo inactive >state
        [ ! -e deadlyreset ] || { rm deadlyreset; kill -9 $PPID; exit 1; } ;;
    *restart*)
        [ ! -e lost ] || { rm lost; echo 'Failed to connect to bus' >&2; exit 1; }
        n=$(($(cat starts) + 1)); echo "$n" >starts
        if [ "$n" -gt 5 ] || [ -e broken ]; then echo failed >state; exit 1; fi
        echo active >state ;;
esac
"""


def main():
    bad = 0

    def check(what, ok, detail=""):
        nonlocal bad
        print(f"idle_restart: {what}: {'PASS' if ok else 'FAIL ' + str(detail)}")
        bad |= not ok

    with tempfile.TemporaryDirectory(prefix="idlerestart-") as tmp:
        tmp = Path(tmp)
        for name in ("bin", "home", "unit", "run"):
            (tmp / name).mkdir(mode=0o700)
        for name, body in {"systemctl": SYSTEMCTL, "notify-send": '#!/bin/sh\necho "$*" >>"$UNITDIR/said"\n',
                           "hyprctl": '#!/bin/sh\necho "hyprctl $*" >>"$UNITDIR/calls"\n'}.items():
            (tmp / "bin" / name).write_text(body)
            (tmp / "bin" / name).chmod(0o755)
        env = {"PATH": f"{tmp / 'bin'}:{os.environ['PATH']}", "HOME": str(tmp / "home"), "LANG": "C.UTF-8",
               "XDG_RUNTIME_DIR": str(tmp / "run"), "XDG_CONFIG_HOME": str(tmp / "home" / "config"),
               "UNITDIR": str(tmp / "unit"), "SLEEPYSHELL_SETTINGS": str(tmp / "none.toml")}
        unit = tmp / "unit"
        conf = tmp / "home" / "config" / "hypr" / "hypridle.conf"
        settings = tmp / "none.toml"

        def reset(state="active"):
            (unit / "state").write_text(state + "\n")
            (unit / "starts").write_text("0\n")
            for name in ("calls", "said", "broken", "mute", "deadly", "deadlyreset", "lost"):
                (unit / name).unlink(missing_ok=True)

        def idle(*args):
            return subprocess.run([sys.executable, "-I", "-B", str(ROOT / "scripts" / "idle.py"), *args], env=env,
                                  timeout=60, capture_output=True, text=True)

        def while_waiting(new, *args):
            """Run idle.py while another run has the lock, and save the `new` settings before it gets it."""
            with open(tmp / "run" / "sleepyshell-hypridle.lock", "w") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                inode = f":{os.fstat(lock.fileno()).st_ino} "
                run = subprocess.Popen([sys.executable, "-I", "-B", str(ROOT / "scripts" / "idle.py"), *args], env=env,
                                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                end = time.monotonic() + 60
                # the kernel lists a run that waits for the lock with an arrow
                while not any("->" in x and inode in x for x in Path("/proc/locks").read_text().splitlines()):
                    if run.poll() is not None or time.monotonic() > end:
                        run.kill()
                        return None, "it never waited for the lock: " + run.communicate()[0]
                settings.write_text(new)
            out = run.communicate(timeout=60)[0]
            return run.returncode, out

        def state():
            return (unit / "state").read_text().strip()

        def calls(word):
            f = unit / "calls"
            return sum(word in line.split() for line in f.read_text().splitlines()) if f.exists() else 0

        def said():
            return (unit / "said").read_text() if (unit / "said").exists() else ""

        reset()
        done = idle("--create", "--ac")
        check("the file is made", conf.exists(), done.stdout + done.stderr)

        reset()
        for i in range(12):
            idle("--background", "--battery" if i % 2 == 0 else "--ac")
        check("hypridle runs after 12 quick charger changes", state() == "active", state())

        reset()
        before = conf.stat().st_mtime_ns, conf.stat().st_ino
        idle("--background", "--ac")
        check("the same text is not written again and restarts nothing",
              calls("restart") == 0 and before == (conf.stat().st_mtime_ns, conf.stat().st_ino))
        idle("--ac")
        check("Apply restarts it all the same", calls("restart") == 1)

        reset("failed")
        idle("--background", "--ac")
        check("a hypridle that failed is started again", state() == "active", state())

        reset("inactive")
        idle("--background", "--battery")
        check("a hypridle the user stopped stays stopped", state() == "inactive" and calls("restart") == 0, state())

        reset()
        (unit / "broken").touch()
        done = idle("--background", "--ac")
        check("a restart that fails is told", done.returncode == 10 and "hypridle" in said(), (done.returncode, said()))

        def lines():
            return (unit / "calls").read_text().splitlines()

        reset()
        idle("--background", "--battery")
        check("screens dimmed by the old hypridle are lit again after the restart",
              "restart" in lines()[-2].split() and "sleepyshell:undim" in lines()[-1], lines())

        reset()
        (unit / "mute").touch()
        done = idle("--background", "--ac")
        check("no answer from systemd is told", done.returncode == 10 and "hypridle" in said(), (done.returncode, said()))
        (unit / "mute").unlink()
        idle("--background", "--ac")
        check("the restart is made up for when systemd answers again", calls("restart") == 1, lines())
        idle("--background", "--ac")
        check("and only once", calls("restart") == 1, lines())

        reset()
        (unit / "deadly").touch()
        done = idle("--background", "--battery")
        check("(the run was killed before the restart)", done.returncode == -9 and calls("restart") == 0, done.returncode)
        idle("--background", "--battery")
        check("the next run restarts hypridle for the file of a killed one", calls("restart") == 1, lines())

        reset("failed")
        (unit / "deadlyreset").touch()
        done = idle("--background", "--battery")
        check("(the run was killed after reset-failed)", done.returncode == -9 and state() == "inactive", (done.returncode, state()))
        (unit / "deadly").touch()
        done = idle("--background", "--ac")
        check("(the next one, with another file, was killed too)", done.returncode == -9 and state() == "inactive",
              (done.returncode, state()))
        idle("--background", "--ac")
        check("a hypridle that failed is started by the next run after killed ones", state() == "active", lines())
        reset("inactive")
        idle("--background", "--battery")
        check("and stays off when the user stops it after that", state() == "inactive" and calls("restart") == 0, lines())

        reset("failed")
        (unit / "lost").touch()
        done = idle("--background", "--battery")
        check("(the restart did not reach systemd)", done.returncode == 10 and state() == "inactive", (done.returncode, state()))
        idle("--background", "--battery")
        check("a hypridle that failed is started when systemd answers again", state() == "active", lines())

        reset("failed")
        (unit / "broken").touch()
        idle("--background", "--battery")
        reset("inactive")
        idle("--background", "--battery")
        check("a hypridle that failed again, was mended and then stopped by the user stays stopped",
              state() == "inactive" and calls("restart") == 0, lines())

        reset()
        settings.write_text("[idle]\nidleLockMin = 60\n")
        done = while_waiting("[idle]\nidleLockMin = 3\n", "--background", "--ac")
        check("a run that waited writes the newest settings",
              done[0] == 0 and "timeout = 180\n" in conf.read_text() and "timeout = 3600\n" not in conf.read_text(), done)
        before = conf.read_text()
        done = while_waiting("[idle\n", "--background", "--ac")
        check("a run that waited writes nothing when the settings file is broken by then",
              done[0] == 9 and conf.read_text() == before and "mistake" in said(), done)
        settings.unlink()

        reset()
        idle("--ac")
        idle("--remind")
        check("no reminder for a current file", said() == "", said())
        now = conf.read_text()
        line = next(x for x in now.splitlines() if x.strip().startswith("lock_cmd"))
        old = now.replace(line, "    lock_cmd = qs -n -p old")
        conf.write_text(old)
        idle("--remind")
        check("an old lock command is reported, the file is not changed",
              "Idle tab" in said() and conf.read_text() == old, said())
        reset()
        conf.write_text("# mine\n" + old)
        idle("--remind")
        check("a file the user wrote is not reported", said() == "", said())
        conf.unlink()
        idle("--remind")
        check("a missing file is not made or reported", said() == "" and not conf.exists(), said())
    return bad


if __name__ == "__main__":
    sys.exit(main())
