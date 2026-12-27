import QtQuick
import Quickshell
import qs.services
import qs.sleepybar.widgets.tray

// The harness of tests/outside_regex.py, which copies it as shell.qml into a throwaway shell folder: megabytes of
// the characters that made a pattern take the square of their number. It blocks for minutes when one is matched
// whole, so the runner's timeout is the check.
// The linter cannot find the "qs" modules, so it takes every use of them for an unknown name:
// qmllint disable
ShellRoot {
    Tray {
        id: tray
        bar: null
    }

    Component.onCompleted: {
        const n = 1000000;
        const failures = [];
        if (Notifs.keepassCaller("KeePassXC", "was used by a" + " ".repeat(n) + "b") !== null)
            failures.push("an overlong caller was read");
        const c = Notifs.keepassCaller("KeePassXC", "x was used by /usr/bin/secret-tool (PID: 12)  ");
        if (!c || c.cmd !== "secret-tool" || c.pid !== 12)
            failures.push("an ordinary caller was not read");
        if (tray.iconSource("image://icon/x?path=" + "/".repeat(n) + "x") !== "")
            failures.push("an overlong icon folder was taken");
        if (tray.iconSource("image://icon/no-such-icon-here?path=/a//") !== "file:///a/no-such-icon-here")
            failures.push("an ordinary icon folder was not taken");
        console.log("REGEXTEST " + (failures.length ? "FAIL " + failures.join("; ") : "PASS"));
        Qt.callLater(Qt.quit);
    }
}
