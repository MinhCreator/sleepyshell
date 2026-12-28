#!/usr/bin/env python3
"""The lock process around the compositor's lock: when it ends, how, and what may change it while locked.

Runs sleepylock.qml headless in a throwaway copy of the shell, with a stand-in for the compositor's session lock
and for PAM: nothing is locked and no password is checked. gdbus and awww are fakes first on PATH. Needs qs.

    python3 tests/lock_session.py
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

FAKE_QML = {
    "WlSessionLock": """import QtQuick
import Quickshell
QtObject {
    id: lock
    property bool locked: false
    property bool secure: false
    default property Component surface
    onLockedChanged: {
        if (!locked)
            return;
        if (Quickshell.env("LOCKTEST") === "refused") {
            // the compositor's `finished`: locked reads false, never secure
            Qt.callLater(() => lock.locked = false);
        } else if (Quickshell.env("LOCKTEST") === "late") {
            // after the start; GUARD in the test then lets the time limit run out
            Qt.callLater(() => lock.secure = true);
        } else if (Quickshell.env("LOCKTEST") === "never") {
            return;
        } else {
            lock.secure = true;
            Qt.callLater(() => {
                console.log("LOCKTEST watching " + Quickshell.watchFiles);
                Qt.quit();
            });
        }
    }
}
""",
    "WlSessionLockSurface": """import QtQuick
QtObject {
    default property list<QtObject> data
    property color color
    property var screen
}
""",
    "PamContext": """import QtQuick
QtObject {
    property string config
    property string message
    property bool responseRequired
    signal pamMessage
    signal completed(int result)
    function start() { return false; }
    function abort() {}
    function respond(text) {}
}
""",
}

# Hyprland confirms a lock after 5 s at the latest, when a monitor draws no lock frame
HYPRLAND_MS = 5000
# The time limit of sleepylock.qml does not run here: its own signal is sent, once the lock is confirmed or, in the
# case "never", without that. So no test waits for it.
LIMIT = re.compile(r"        interval: (\d+)\n        running: true\n")
GUARD = """        running: false
        readonly property bool held: lock.secure
        onHeldChanged: {
            if (!held)
                return;
            triggered();
            console.log("LOCKTEST held");
            Qt.callLater(Qt.quit);
        }
        Component.onCompleted: if (Quickshell.env("LOCKTEST") === "never") Qt.callLater(triggered)
"""

FAKE_BIN = {
    "gdbus": """case "$*" in
    *GetSession*) echo "(objectpath '/org/freedesktop/login1/session/_1',)" ;;
    *PreparingForSleep*) echo "(<false>,)" ;;
esac""",
    "awww": "exit 0",
}


def run(case):
    with tempfile.TemporaryDirectory(prefix="locksession-") as tmp:
        tmp = Path(tmp)
        shell = tmp / "shell"
        shell.mkdir()
        for name in ("sleepylock", "services", "components", "themes", "scripts"):
            shutil.copytree(ROOT / name, shell / name)
        shutil.copy(ROOT / "Theme.qml", shell / "Theme.qml")
        text = (ROOT / "sleepylock.qml").read_text()
        assert len(LIMIT.findall(text)) == 1, "sleepylock.qml: the time limit is not found"
        (shell / "shell.qml").write_text(LIMIT.sub(lambda _: GUARD, text) if case in ("late", "never") else text)
        # a layer-shell window, which offscreen has none of
        (shell / "components" / "ReloadToast.qml").write_text("import QtQuick\nItem {}\n")
        (shell / "fakes").mkdir()
        for name, body in FAKE_QML.items():
            (shell / "fakes" / f"{name}.qml").write_text(body)
        lock = shell / "sleepylock" / "Sleepylock.qml"
        text = lock.read_text()
        for real in ("import Quickshell.Wayland\n", "import Quickshell.Services.Pam\n"):
            assert real in text, real
        lock.write_text(text.replace("import Quickshell.Wayland\n", "import qs.fakes\n")
                        .replace("import Quickshell.Services.Pam\n", ""))

        (tmp / "bin").mkdir()
        for name, body in FAKE_BIN.items():
            (tmp / "bin" / name).write_text("#!/bin/sh\n" + body + "\n")
            (tmp / "bin" / name).chmod(0o755)
        # nothing of the running session: no display, no bus, its own home and runtime folder
        env = {"PATH": f"{tmp / 'bin'}:{os.environ['PATH']}", "LANG": "C.UTF-8", "QT_QPA_PLATFORM": "offscreen",
               "LOCKTEST": case, "DBUS_SYSTEM_BUS_ADDRESS": "unix:path=/nonexistent",
               "DBUS_SESSION_BUS_ADDRESS": "unix:path=/nonexistent"}
        for var, name in (("HOME", "home"), ("XDG_RUNTIME_DIR", "run"), ("XDG_CONFIG_HOME", "home/config"),
                          ("XDG_CACHE_HOME", "home/cache"), ("XDG_STATE_HOME", "home/state"),
                          ("XDG_DATA_HOME", "home/data")):
            (tmp / name).mkdir(parents=True, exist_ok=True, mode=0o700)
            env[var] = str(tmp / name)
        try:
            done = subprocess.run(["qs", "-p", str(shell)], env=env, timeout=60, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, text=True)
        except subprocess.TimeoutExpired as e:
            return None, (e.stdout or b"").decode(errors="replace") + "\ntimed out\n"
        return done.returncode, done.stdout


def main():
    bad = 0

    def check(what, ok, out):
        nonlocal bad
        print(f"lock_session: {what}: {'PASS' if ok else 'FAIL'}")
        if not ok:
            bad = 1
            print("--- full output ---\n" + out)

    code, out = run("taken")
    check("a file saved while locked does not reload the lock", "LOCKTEST watching false" in out, out)
    code, out = run("refused")
    check("a lock the compositor refused ends in failure, not as an unlock", code == 1, out + f"\nexit {code}")
    code, out = run("late")
    check("a lock the compositor confirms late is kept", code == 0 and "LOCKTEST held" in out, out + f"\nexit {code}")
    limit = int(LIMIT.search((ROOT / "sleepylock.qml").read_text()).group(1))
    check("the time limit is longer than Hyprland needs", limit > HYPRLAND_MS, f"{limit} ms")
    code, out = run("never")
    check("a lock the compositor never confirms ends in failure", code == 1 and "did not take the lock" in out,
          out + f"\nexit {code}")
    return bad


if __name__ == "__main__":
    sys.exit(main())
