import QtQuick
import Quickshell
import qs.services

// The harness of tests/icon_mark.py, which copies it as shell.qml into a throwaway shell folder: the address the Theme tab
// gets for an icon's file, and whether a picture loads from it.
// The linter cannot find the "qs" modules, so it takes every use of them for an unknown name:
// qmllint disable
ShellRoot {
    id: t

    readonly property string address: Appearance.mark(Quickshell.env("MARKTEST_FILE"))

    Image {
        id: icon
        source: t.address
    }

    function report() {
        console.log("MARKTEST " + JSON.stringify([t.address, icon.status === Image.Ready]));
        Qt.quit();
    }
    // a local picture loads at once; Qt.quit counts only once the event loop runs
    Component.onCompleted: Qt.callLater(t.report)
}
