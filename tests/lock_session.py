#!/usr/bin/env python3
"""The lock process around the compositor's lock: when it ends, how, and what may change it while locked.

Runs sleepylock.qml headless in a throwaway copy of the shell, with a stand-in for the compositor's session lock
and for PAM: nothing is locked and no password is checked. gdbus and awww are fakes first on PATH. Needs qs.

    python3 tests/lock_session.py
"""
import os
import re
import signal
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import ROOT, Shell

FAKE_QML = {
    "WlSessionLock": """import QtQuick
import Quickshell
QtObject {
    id: lock
    property bool locked: false
    property bool secure: false
    property int times: 0
    default property Component surface
    onLockedChanged: {
        if (!locked) {
            secure = false;
            return;
        }
        times += 1;
        if (Quickshell.env("LOCKTEST") === "refused") {
            // the compositor's `finished`: locked reads false, never secure
            Qt.callLater(() => lock.locked = false);
        } else if (Quickshell.env("LOCKTEST") === "late") {
            // after the start; GUARD in the test then lets the time limit run out
            Qt.callLater(() => lock.secure = true);
        } else if (Quickshell.env("LOCKTEST") === "never") {
            return;
        } else if (Quickshell.env("LOCKTEST") === "again-refused") {
            // held, unlocked by logind and locked again at once: the second one is refused
            lock.secure = times === 1;
            if (times === 1)
                Qt.callLater(() => { root.unlock(); root.lock(); });
            else
                Qt.callLater(() => lock.locked = false);
        } else if (Quickshell.env("LOCKTEST") === "old-check") {
            // the same while a password check runs, which ends well after the second lock
            lock.secure = true;
            if (times > 1)
                return;
            Qt.callLater(() => {
                root.currentText = "right";
                root.tryUnlock();
                console.log("LOCKTEST checking " + root.unlockInProgress);
                root.unlock();
                root.lock();
                pam.finish(PamResult.Success);
                console.log("LOCKTEST locked " + root.locked);
                Qt.quit();
            });
        } else if (Quickshell.env("LOCKTEST") === "broken-pam") {
            lock.secure = true;
            Qt.callLater(() => {
                for (const broken of [true, false]) {
                    pam.broken = broken;
                    root.currentText = "right";
                    root.tryUnlock();
                    pam.finish(PamResult.Error);
                    console.log("LOCKTEST says " + root.failureText);
                }
                Qt.quit();
            });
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
    property bool active: false
    property bool broken: false
    function start() { active = !broken; return active; }
    function abort() { active = false; }
    function respond(text) {}
    function finish(result) {
        if (!active)
            return;
        active = false;
        completed(result);
    }
}
""",
    "PamResult": """import QtQuick
QtObject {
    enum Result { Success, Failed, Error, MaxTries }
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
    # the harness is the lock's own entry file, sleepylock.qml
    with Shell("../sleepylock.qml", "sleepylock") as shell:
        entry = shell.root / "shell.qml"
        if case in ("late", "never"):
            entry.write_text(LIMIT.sub(lambda _: GUARD, entry.read_text()))
        # a layer-shell window, which offscreen has none of
        (shell.root / "components" / "ReloadToast.qml").write_text("import QtQuick\nItem {}\n")
        (shell.root / "fakes").mkdir()
        for name, body in FAKE_QML.items():
            (shell.root / "fakes" / f"{name}.qml").write_text(body)
        lock = shell.root / "sleepylock" / "Sleepylock.qml"
        text = lock.read_text()
        for real in ("import Quickshell.Wayland\n", "import Quickshell.Services.Pam\n"):
            assert real in text, real
        lock.write_text(text.replace("import Quickshell.Wayland\n", "import qs.fakes\n")
                        .replace("import Quickshell.Services.Pam\n", ""))
        for name, body in FAKE_BIN.items():
            shell.stand_in(name, "#!/bin/sh\n" + body + "\n")

        # no session bus either, and none that could be started. started here, not with run(): the exit code counts
        qs = shell.start(env={"LOCKTEST": case, "DBUS_SESSION_BUS_ADDRESS": "unix:path=/nonexistent"})
        try:
            out = qs.communicate(timeout=60)[0]
            return_code = qs.returncode
        except subprocess.TimeoutExpired:
            os.killpg(qs.pid, signal.SIGKILL)
            return_code, out = None, qs.communicate()[0] + b"\ntimed out\n"
        return return_code, out.decode(errors="replace")


def main():
    assert len(LIMIT.findall((ROOT / "sleepylock.qml").read_text())) == 1, "sleepylock.qml: the time limit is not found"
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
    code, out = run("again-refused")
    check("a second lock in the same process that is refused ends in failure", code == 1, out + f"\nexit {code}")
    code, out = run("old-check")
    check("a check from before an unlock does not open the next lock",
          "LOCKTEST checking true" in out and "LOCKTEST locked true" in out, out)
    code, out = run("broken-pam")
    check("a PAM that does not work is not called a wrong password",
          out.count("LOCKTEST says The password could not be checked") == 2, out)
    return bad


if __name__ == "__main__":
    sys.exit(main())
