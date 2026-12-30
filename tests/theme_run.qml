import QtQuick
import Quickshell
import qs.services
import qs.sleepysettings

// The harness of tests/theme_run.py, which copies it as shell.qml into a throwaway shell folder. Each step applies a
// change in the Theme tab and waits until the tab is no longer busy; the stand-in theme.py ended with the step's code.
ShellRoot {
    id: t
    property int failures: 0
    property int step: -1
    // a word the tab's message must have, "" for no message
    readonly property var steps: [
        { name: "no pictures (3)", says: "wallpaper folder" },
        { name: "no answer (124)", says: "matugen didn't answer" },
        { name: "matugen failed (7)", says: "matugen" },
        { name: "killed", says: "ended with an error" },
        { name: "a good run", says: "" }
    ]

    function find(item, test) {
        if (test(item))
            return item;
        for (const c of item.children) {
            const found = t.find(c, test);
            if (found)
                return found;
        }
        return null;
    }

    function next() {
        t.step++;
        if (t.step === t.steps.length) {
            console.log(t.failures ? "THEMERUN DONE with failures" : "THEMERUN PASS");
            Qt.quit();
            return;
        }
        Settings.stage("themeContrast", t.step % 2 ? 0 : 0.5); // qmllint disable unqualified
        win.current.apply();
    }

    function check() {
        const s = t.steps[t.step];
        const said = t.find(win.current, i => i.objectName === "runError")?.text ?? "";
        const ok = s.says === "" ? said === "" : said.includes(s.says);
        if (!ok)
            t.failures++;
        console.log("THEMERUN " + (ok ? "ok   " : "FAIL ") + s.name + ": " + said);
        t.next();
    }

    Sleepysettings {
        id: win
        open: true
    }

    Connections {
        target: win.current
        function onBusyChanged() {
            if (!win.current.busy && t.step >= 0)
                Qt.callLater(t.check);
        }
    }

    // the tab runs nothing while the programs are not known yet
    Connections {
        target: Deps // qmllint disable unqualified
        function onReadyChanged() {
            if (Deps.ready && t.step < 0) // qmllint disable unqualified
                t.next();
        }
    }

    Component.onCompleted: win.tab = "theme" // qmllint disable missing-property
}
