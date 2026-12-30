import QtQuick
import Quickshell
import Quickshell.Io
import qs.services

// The harness of tests/settings_readers.py, which copies it as shell.qml into a throwaway shell folder. It writes the
// Shell's settings schema to the file $READERS_OUT.
ShellRoot {
    id: t

    readonly property var shell: Settings // qmllint disable unqualified

    FileView {
        id: out
        path: Quickshell.env("READERS_OUT")
        preload: false
        blockWrites: true
        onSaved: Qt.quit()
    }

    Component.onCompleted: Qt.callLater(t.write)

    function write() {
        out.setText(JSON.stringify({ schema: t.shell.schema }));
    }
}
