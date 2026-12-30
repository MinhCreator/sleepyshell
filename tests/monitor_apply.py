#!/usr/bin/env python3
"""Apply on the Display tab keeps a dated copy, says when the write failed, and starts the countdown only when the new monitors
file is there; the countdown puts the old file back also when the script does not work, and tries again when it cannot.

Runs tests/monitor_apply.qml headless in a throwaway copy of the services, with a stand-in python3 that runs the real script or
breaks it in the way the file "mode" says. Needs qs.

    python3 tests/monitor_apply.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# $4 is the monitors file; the other scripts of the services get no answer
PYTHON = """#!/usr/bin/env bash
[[ $3 == write-monitors ]] || exit 1
case $(cat "$HOME/mode") in
    works) exec "$REAL_PYTHON" "$@" ;;
    waits) read -r _ <"$HOME/go"; exec "$REAL_PYTHON" "$@" ;;
    hangs) "$REAL_PYTHON" "$@"; exec sleep 300 ;;
    halfway) printf 'hl.moni' >"$4"; exit 1 ;;
    broken) exit 1 ;;
esac
"""
OLD = 'hl.monitor({\n    output = "A",\n    vrr    = 1,\n})\n'


def main():
    tmp = Path(tempfile.mkdtemp(prefix="applytest-"))
    shell = tmp / "shell"
    try:
        shell.mkdir()
        for name in ("services", "components", "themes", "scripts"):
            shutil.copytree(ROOT / name, shell / name)
        shutil.copy(ROOT / "Theme.qml", shell / "Theme.qml")
        shutil.copy(ROOT / "tests" / "monitor_apply.qml", shell / "shell.qml")

        # nothing of the running session: no display, no bus, its own home and runtime folder
        env = {"PATH": f"{tmp}/bin:{os.environ['PATH']}", "LANG": "C.UTF-8", "QT_QPA_PLATFORM": "offscreen",
               "REAL_PYTHON": sys.executable, "DBUS_SYSTEM_BUS_ADDRESS": f"unix:path={tmp}/no-bus"}
        for var, name in (("HOME", "home"), ("XDG_RUNTIME_DIR", "run"), ("XDG_CONFIG_HOME", "home/.config"),
                          ("XDG_CACHE_HOME", "home/cache"), ("XDG_STATE_HOME", "home/state"),
                          ("XDG_DATA_HOME", "home/data")):
            (tmp / name).mkdir(mode=0o700, parents=True, exist_ok=True)
            env[var] = str(tmp / name)
        (tmp / "bin").mkdir()
        (tmp / "bin" / "python3").write_text(PYTHON)
        (tmp / "bin" / "python3").chmod(0o755)
        os.mkfifo(tmp / "home" / "go")
        modules = tmp / "home" / ".config" / "hypr" / "modules"
        modules.mkdir(parents=True)
        (modules / "monitors.lua").write_text(OLD)

        try:
            # the timeout only fails the test
            out = subprocess.run(["qs", "--no-color", "-p", str(shell / "shell.qml")], env=env, timeout=60,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout
        except subprocess.TimeoutExpired as e:
            out = (e.stdout or b"").decode(errors="replace") + "\nAPPLYTEST FAIL timed out\n"

        lines = [line[line.index("APPLYTEST"):] for line in out.splitlines() if "APPLYTEST" in line]
        passed = "APPLYTEST PASS" in lines
        print("\n".join(lines))
        if not passed:
            print("--- full output ---\n" + out)
        return 0 if passed else 1
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    sys.exit(main())
