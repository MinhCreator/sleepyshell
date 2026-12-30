import QtQuick
import Quickshell
import Quickshell.Io
import qs.services

// The harness of tests/settings_file.py, which copies it as shell.qml into a throwaway shell folder. The steps with a
// hand edit change sleepysettings.toml as an editor would and save a setting in the same turn of the event loop, so the
// file watcher cannot have told Settings about the edit yet.
ShellRoot {
    id: t

    property int fails: 0
    property var after: null
    property string answered: ""   // the last answer: "saved", or why not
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
        function onCommitted(keys) { t.answer("saved", keys); }
        function onWriteFailed(keys, why) { t.answer(String(why), keys); }
    }
    function answer(what, keys) {
        const then = t.after;
        t.after = null;
        t.answered = what;
        // at once: a read the watcher started earlier may still be on its way
        if (then)
            then(keys);
    }

    Component.onCompleted: Qt.callLater(step1)

    function step1() {
        t.editThenSave("[bar]\nbarHeight = 36\n", { dnd: true }, () => {
            const text = t.disk();
            t.check(/^barHeight = 36$/m.test(text), "the hand edit is still in the file");
            t.check(/^dnd = true$/m.test(text), "the shell's own change is in the file");
            t.check(Settings.barHeight === 36 && Settings.dnd, "both are in use");
            // the next step once this save's signals have run their course
            Qt.callLater(t.unknownKeys);
        });
    }
    // names every JavaScript object has are keys and sections like any other, and stay in the file
    function unknownKeys() {
        const long = "k".repeat(300);
        t.editThenSave("theme = 7\n[constructor]\nmine = 1\n[other]\ntoString = 2\nhasOwnProperty = 3\n\"" + long + "\" = 4\n", { dnd: true }, () => {
            const text = t.disk();
            t.check(/^\[constructor\]\nmine = 1$/m.test(text), "an unknown section named constructor stays");
            t.check(/^toString = 2$/m.test(text) && /^hasOwnProperty = 3$/m.test(text), "unknown keys named toString and hasOwnProperty stay");
            Settings.loadText(text);
            t.check(!Settings.broken, "the Shell reads its own file with a very long key: " + Settings.brokenWhy);
            // TOML allows no key and section of one name, so the scripts would refuse the file
            t.check(text.indexOf("\ntheme = 7\n") > text.indexOf("\n[theme]\n"), "a key named like a section moves into that section");
            Qt.callLater(t.step2);
        });
    }
    // two saves in the same turn: each is answered once the file holds its own values, not before
    function step2() {
        const first = keys => {
            t.check(/^barHeight = 37$/m.test(t.disk()), "the first save is in the file when it is answered");
            t.after = second;
            if (keys.includes("toastMax"))
                second(keys);
        };
        const second = keys => {
            t.after = null;
            t.check(keys.join() === "toastMax", "the second save has its own answer: " + JSON.stringify(keys));
            t.check(/^toastMax = 6$/m.test(t.disk()), "the second save is in the file when it is answered");
            Qt.callLater(t.palette1);
        };
        after = first;
        Settings.commitValues({ barHeight: 37 });
        Settings.commitValues({ toastMax: 6 });
    }
    // the theme writes [palette], the shell only carries it: every byte of it comes from the file as it is at the save,
    // with the comments that are its own, and the next section's comment stays out of it
    readonly property string palette: "# made by the theme\n#  replaced at the next run\n[palette]   # sea\nprimary   = '#ABCDEF' # blue\n\n"
        + "# not a role\ncorner_radius = 1_2\nbarHeight = 40\n"
    function palette1() {
        const old = "[bar]\nbarHeight = 31\n\n# old\n[palette]\nprimary = \"#111111\"\n";
        t.editThenSave(old, { toastMax: 6 }, () => {
            t.check(/^toastMax = 6$/m.test(t.disk()) && t.disk().endsWith("\n\n# old\n[palette]\nprimary = \"#111111\"\n"), "[palette] is in the saved file");
            Qt.callLater(t.palette2);
        });
    }
    function palette2() {
        t.editThenSave(t.palette + "\n# the bar\n[bar]\nbarHeight = 32\n", { toastMax: 5 }, () => {
            const text = t.disk();
            t.check(text.endsWith("\n\n" + t.palette), "a newer [palette] is kept byte for byte: " + JSON.stringify(text.slice(-260)));
            t.check(text.split("[palette]").length === 2 && !text.includes("#111111"), "and it is there once");
            t.check(/^toastMax = 5$/m.test(text) && /^barHeight = 32$/m.test(text), "with the applied settings");
            t.check(Settings.barHeight === 32, "a key in [palette] is no setting");
            Qt.callLater(t.palette3);
        });
    }
    function palette3() {
        const before = t.disk();
        after = () => {
            t.check(t.disk() === before.replace("toastMax = 5", "toastMax = 6"), "the next save changes only its own setting");
            Qt.callLater(t.palette4);
        };
        Settings.commitValues({ toastMax: 6 });
    }
    function palette4() {
        t.editThenSave("[bar]\nbarHeight = 33\n", { toastMax: 5 }, () => {
            t.check(/^toastMax = 5$/m.test(t.disk()) && !t.disk().includes("[palette]"), "a file without [palette] gets none");
            Qt.callLater(t.palette5);
        });
    }
    // starting over from a damaged file keeps a [palette] that is not the damaged part
    function palette5() {
        t.editThenSave("[bar]\nbarHeight = \n\n" + t.palette, { dnd: true }, () => {
            t.check(Settings.broken, "damaged outside [palette]");
            Settings.saved.connect(t.startedOver);
            Settings.replaceBroken();
        });
    }
    function startedOver() {
        Settings.saved.disconnect(t.startedOver);
        t.check(t.disk().endsWith("\n\n" + t.palette), "starting over keeps [palette]");
        Qt.callLater(t.palette6);
    }
    // a damaged [palette] would leave the new file damaged too
    function palette6() {
        t.editThenSave("[palette]\nprimary = \n", { dnd: false }, () => {
            Settings.saved.connect(t.startedOverAgain);
            Settings.replaceBroken();
        });
    }
    function startedOverAgain() {
        Settings.saved.disconnect(t.startedOverAgain);
        t.check(/^toastMax = /m.test(t.disk()) && !t.disk().includes("[palette]"), "starting over leaves a damaged [palette] out");
        Qt.callLater(t.step3);
    }
    // a half-typed hand edit: the file is damaged, so nothing may be written over it
    function step3() {
        const half = "[bar]\nbarHeight = \n";
        t.editThenSave(half, { dnd: false }, () => {
            t.check(t.disk() === half, "a damaged file is left as it is");
            t.check(Settings.broken, "and is reported as damaged");
            t.check(t.answered === "damaged", "the save is answered as not saved: " + t.answered);
            t.done();
        });
    }
    function done() {
        console.log("FILETEST " + (fails === 0 ? "PASS" : "FAILED " + fails));
        Qt.quit();
    }
}
