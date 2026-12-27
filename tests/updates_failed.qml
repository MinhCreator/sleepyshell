import QtQuick
import Quickshell
import qs.services

// The harness of tests/updates_failed.py, which copies it as shell.qml into a throwaway shell folder: two checks, the
// second one with the AUR down. Ends with what the service shows after it; the runner holds the only timeout.
// the linter does not see the members of a singleton of qs.services (there is no qmldir): they are not missing
// qmllint disable unqualified
ShellRoot {
    id: t

    property int step: 0

    function look() {
        if (Updates.checking)
            return;
        if (step === 0 && Updates.total > 0) {
            step = 1;
            Updates.check();
        } else if (step === 1 && Updates.failed) {
            step = 2;
            console.log("UPDATESTEST result " + Updates.repo + " " + Updates.aur + " " + Updates.packages.map(p => p.name).join(","));
            Qt.quit();
        }
    }

    Connections {
        target: Updates
        function onCheckingChanged() {
            Qt.callLater(t.look);
        }
    }

    Component.onCompleted: {
        Updates.users++;
        // later: the programs the check needs are looked for first
        Qt.callLater(() => Updates.check());
    }
}
