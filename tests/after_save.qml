pragma ComponentBehavior: Bound

import QtQuick
import Quickshell
import Quickshell.Io
import qs.services
import qs.sleepysettings

// The harness of tests/after_save.py, which copies it as shell.qml into a throwaway shell folder. The steps give the
// Bar's answers to each Apply and count how often the tab's script ran.
ShellRoot {
    id: t
    property int failures: 0
    readonly property var tabs: [["theme", "themeContrast"], ["idle", "idleDimMin"]]
    property int at: 0
    property string key: ""
    // what to do once `ready` is true; asked again at every sign of life of the tab
    property var ready: null
    property var then: null

    function check(ok, what) {
        if (!ok)
            t.failures++;
        console.log("AFTERSAVE " + (ok ? "ok   " : "FAIL ") + win.tab + ": " + what);
    }
    function when(ready, then) {
        t.ready = ready;
        t.then = then;
        t.look();
    }
    function look() {
        if (!t.ready || !t.ready())
            return;
        const go = t.then;
        t.ready = null;
        Qt.callLater(go);
    }
    function runs() {
        ran.reload();
        return ran.text().split("\n").filter(l => l === win.tab).length;
    }
    // Apply a new value; the Bar has not answered yet
    function apply() {
        Settings.stage(t.key, Settings.get(t.key) + 1); // qmllint disable unqualified
        win.current.apply();
    }
    // Apply, and the 15 seconds without an answer are over
    function applyAndRunOut(then) {
        t.apply();
        let wait = null;
        for (const i of [win.current].concat(Array.from(win.current.children)))
            wait = wait ?? Array.from(i.resources).find(r => r.interval === 15000);
        wait.interval = 1;
        t.when(() => win.current.runError.startsWith("Still waiting"), () => {
            wait.interval = 15000;
            then();
        });
    }

    function start() {
        win.tab = t.tabs[t.at][0]; // qmllint disable missing-property
        t.key = t.tabs[t.at][1];
        t.when(() => win.current.needsText === "" && win.current.fileText === "", t.unsaved);
    }
    function unsaved() {
        for (const [what, answer] of [["refused", () => Settings.refused([t.key], "", "damaged")], // qmllint disable unqualified
                                      ["the Bar goes away", () => Settings.linkLost()]]) { // qmllint disable unqualified
            t.apply();
            t.check(win.current.busy, what + ": busy until the answer");
            answer();
            t.check(!win.current.busy && win.current.dirty, what + ": not busy, still unapplied");
            Settings.drop([t.key]); // qmllint disable unqualified
        }
        t.applyAndRunOut(t.late);
    }
    function late() {
        t.check(!win.current.busy && t.runs() === 0, "no answer in time: not busy, and nothing ran so far");
        Settings.landed([t.key]); // qmllint disable unqualified
        t.check(win.current.busy && win.current.runError === "", "the late answer: busy again, and the message goes");
        t.when(() => t.runs() > 0 && !win.current.busy, () => {
            t.check(t.runs() === 1, "the late answer: it ran once");
            t.applyAndRunOut(t.twice);
        });
    }
    // Apply again while the first answer is still to come: that answer is about the older values
    function twice() {
        t.apply();
        Settings.landed([t.key]); // qmllint disable unqualified
        Settings.refused([t.key], "", "damaged"); // qmllint disable unqualified
        t.check(!win.current.busy, "applied twice, the second refused: not busy");
        Settings.drop([t.key]); // qmllint disable unqualified
        t.apply();
        Settings.landed([t.key]); // qmllint disable unqualified
        t.when(() => t.runs() > 1 && !win.current.busy, () => {
            t.check(t.runs() === 2, "saved: it ran once, and nothing before it: " + t.runs());
            t.at++;
            if (t.at < t.tabs.length) {
                t.start();
                return;
            }
            console.log(t.failures ? "AFTERSAVE DONE with failures" : "AFTERSAVE PASS");
            Qt.quit();
        });
    }

    Sleepysettings {
        id: win
        open: true
    }
    FileView {
        id: ran
        path: Quickshell.env("TEST") + "/ran"
        blockAllReads: true
    }
    QtObject {
        id: bar
        readonly property bool connected: true
        function commit(values) {}
        function toggle(name) {}
    }
    Connections {
        target: win.current
        function onBusyChanged() { t.look(); }
        function onRunErrorChanged() { t.look(); }
        function onNeedsTextChanged() { t.look(); }
        function onFileTextChanged() { t.look(); }
    }
    Connections {
        target: Deps // qmllint disable unqualified
        function onReadyChanged() {
            if (!Deps.ready) // qmllint disable unqualified
                return;
            // here and not at the start: the window's own link sets itself then
            Settings.link = bar; // qmllint disable unqualified
            t.start();
        }
    }
}
