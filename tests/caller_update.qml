import QtQuick
import Quickshell
import qs.services

// The harness of tests/caller_update.py, which copies it as shell.qml into a throwaway shell folder: KeePassXC
// updating a notification in place (replaces_id) changes who the card names.
// The linter cannot find the "qs" modules, so it takes every use of them for an unknown name:
// qmllint disable
ShellRoot {
    QtObject {
        id: note
        property int id: 7
        property string appName: "KeePassXC"
        property string desktopEntry: ""
        property string summary: "Secret Service"
        property string body: "Entry \"a\" from database \"b\" was used by /usr/bin/first-reader"
        property string image: ""
        property string appIcon: ""
        property var hints: ({})
        property var actions: []
        property int urgency: 1
    }

    Component.onCompleted: {
        const failures = [];
        Notifs.noteCaller(note, false);
        Notifs.watchReplace(note);
        if (Notifs.titleOf(note) !== "first-reader")
            failures.push("the first reader is not named: " + Notifs.titleOf(note));
        note.body = "Entry \"c\" from database \"b\" was used by /usr/bin/second-reader";
        if (Notifs.titleOf(note) !== "second-reader")
            failures.push("an update still names " + Notifs.titleOf(note));
        note.body = "Database locked";
        if (Notifs.titleOf(note) !== "Secret Service")
            failures.push("a card with no reader still names " + Notifs.titleOf(note));
        // an answer for the process looked up before an update is not taken for the new one
        Notifs.callerPending = { 7: { cmd: "secret-tool", pid: 200 } };
        Notifs.setCaller(7, { label: "secret-tool", icon: "" });
        Notifs.gotChain("7 100\nsecret-tool\nold-parent\n");
        if (Notifs.titleOf(note) !== "secret-tool")
            failures.push("an old lookup names " + Notifs.titleOf(note));
        Notifs.gotChain("7 200\nsecret-tool\nnew-parent\n");
        if (Notifs.titleOf(note) !== "new-parent (via secret-tool)")
            failures.push("the lookup's answer is not shown: " + Notifs.titleOf(note));
        console.log("CALLERTEST " + (failures.length ? "FAIL " + failures.join("; ") : "PASS"));
        Qt.callLater(Qt.quit);
    }
}
