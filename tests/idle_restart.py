#!/usr/bin/env python3
"""hypridle must keep running whatever the charger does, and an old hypridle.conf must be reported.

systemd refuses a sixth start of a unit within 10 s and leaves it failed: a loose plug, which makes the Bar run
idle.py --background at each change, ended hypridle, and with it the idle lock and the lock before sleep.
A run that systemd does not answer, or that is killed between the write and the restart, must not leave the old timers
for good, and screens dimmed by a hypridle that is replaced must not stay dark.
Runs scripts/idle.py with a stand-in systemctl that counts starts like systemd; no real unit is touched.

    python3 tests/idle_restart.py
"""
import os
import subprocess
import sys
import tempfile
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
    *reset-failed*) echo 0 >starts; [ "$(cat state)" != failed ] || echo inactive >state ;;
    *restart*)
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

        def reset(state="active"):
            (unit / "state").write_text(state + "\n")
            (unit / "starts").write_text("0\n")
            for name in ("calls", "said", "broken", "mute", "deadly"):
                (unit / name).unlink(missing_ok=True)

        def idle(*args):
            return subprocess.run([sys.executable, "-I", "-B", str(ROOT / "scripts" / "idle.py"), *args], env=env,
                                  timeout=60, capture_output=True, text=True)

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
        check("a restart that fails is told", done.returncode != 0 and "hypridle" in said(), (done.returncode, said()))

        def lines():
            return (unit / "calls").read_text().splitlines()

        reset()
        idle("--background", "--battery")
        check("screens dimmed by the old hypridle are lit again after the restart",
              "restart" in lines()[-2].split() and "sleepyshell:undim" in lines()[-1], lines())

        reset()
        (unit / "mute").touch()
        done = idle("--background", "--ac")
        check("no answer from systemd is told", done.returncode != 0 and "hypridle" in said(), (done.returncode, said()))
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
