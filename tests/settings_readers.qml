import QtQuick
import Quickshell
import Quickshell.Io
import qs.services

// The harness of tests/settings_readers.py, which copies it as shell.qml into a throwaway shell folder. It reads
// every file of the list $READERS_IN and writes to $READERS_OUT what the Shell makes of each, with its settings schema.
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

    FileView {
        id: file
        preload: false
        blockAllReads: true
    }

    Component.onCompleted: Qt.callLater(t.write)

    // the values as text: JSON has no Infinity
    function write() {
        const read = {};
        for (const path of JSON.parse(Quickshell.env("READERS_IN"))) {
            file.path = path;
            t.shell.loadText(file.text());
            const values = [];
            for (const x of t.shell.broken ? [] : t.shell.extras)
                values.push([x.key, t.shown(x.value)]);
            for (const k of t.shell.broken ? [] : Object.keys(t.shell.schema))
                values.push([k, t.shown(t.shell.stored(k))]);
            read[path] = { why: t.shell.brokenWhy, values: values };
        }
        out.setText(JSON.stringify({ schema: t.shell.schema, read: read }));
    }
    function shown(v) {
        if (typeof v === "number")
            return isFinite(v) ? v : String(v);
        return Array.isArray(v) ? v.map(t.shown) : v;
    }
}
