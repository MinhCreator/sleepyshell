import QtQuick
import Quickshell
import Quickshell.Io
import qs.services

// The harness of tests/settings_file.py, which copies it as shell.qml into a throwaway shell folder. Each step edits
// sleepysettings.toml as an editor would and saves a setting in the same turn of the event loop, so the file watcher
// cannot have told Settings about the edit yet.
ShellRoot {
    id: t

    property int fails: 0
    property var after: null
    // naming the singleton here starts it, so it has read the file before the first step
    readonly property string path: Settings.path

    function check(ok, what) {
        if (!ok)
            fails++;
        console.log("FILETEST " + (ok ? "ok   " : "FAIL ") + what);
    }
    function disk() {
        reader.reload();
        return reader.text();
    }
    // a hand edit, then a save of the shell's own; `then` runs once that save is answered
    function editThenSave(text, values, then) {
        editor.setText(text);
        after = then;
        Settings.commitValues(values);
    }

    FileView {
        id: editor
        path: t.path
        preload: false
        blockWrites: true
    }
    FileView {
        id: reader
        path: t.path
        preload: false
        blockAllReads: true
    }
    Connections {
        target: Settings
        function onCommitted() {
            const then = t.after;
            t.after = null;
            // at once: a read the watcher started earlier may still be on its way
            if (then)
                then();
        }
    }

    Component.onCompleted: Qt.callLater(step1)

    function step1() {
        t.editThenSave("[bar]\nbarHeight = 36\n", { dnd: true }, () => {
            const text = t.disk();
            t.check(/^barHeight = 36$/m.test(text), "the hand edit is still in the file");
            t.check(/^dnd = true$/m.test(text), "the shell's own change is in the file");
            t.check(Settings.barHeight === 36 && Settings.dnd, "both are in use");
            // the next step once this save's signals have run their course
            Qt.callLater(t.step2);
        });
    }
    // a half-typed hand edit: the file is damaged, so nothing may be written over it
    function step2() {
        const half = "[bar]\nbarHeight = \n";
        t.editThenSave(half, { dnd: false }, () => {
            t.check(t.disk() === half, "a damaged file is left as it is");
            t.check(Settings.broken, "and is reported as damaged");
            t.done();
        });
    }
    function done() {
        console.log("FILETEST " + (fails === 0 ? "PASS" : "FAILED " + fails));
        Qt.quit();
    }
}
