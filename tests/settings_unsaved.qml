import QtQuick
import Quickshell
import qs.services
import qs.sleepysettings

// The harness of tests/settings_unsaved.py, which copies it as shell.qml into a throwaway shell folder: the real
// Sleepysettings window, with a stand-in for the bar that only takes the commits. The steps give the bar's answers.
ShellRoot {
    id: t
    property int failures: 0

    function check(ok, what) {
        if (!ok)
            t.failures++;
        console.log("UNSAVED " + (ok ? "ok   " : "FAIL ") + what);
    }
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

    Sleepysettings {
        id: win
        open: true
    }
    QtObject {
        id: bar
        readonly property bool connected: true
        property int commits: 0
        function commit(values) { commits++; }
        function toggle(name) {}
    }

    // leave the tab with an unapplied change and choose Apply in the question
    function applyAndLeave(next) {
        win.leave(next);
        const dialog = t.find(win.contentItem, i => "askLine" in i);
        t.check(dialog.visible, "leaving asks first");
        dialog.finish(dialog.applyFn);
    }

    Component.onCompleted: Qt.callLater(() => {
        const applyBar = t.find(win.contentItem, i => "idleText" in i && "collapsed" in i);
        const note = () => t.find(win.current, i => i.objectName === "unsavedNote")?.text ?? "";
        Settings.link = bar;
        for (const [tab, key] of [["bar", "barHeight"], ["idle", "idleDimMin"], ["theme", "themeContrast"]]) {
            win.tab = tab;
            const old = Settings.stored(key);
            Settings.stage(key, old + 1);
            t.applyAndLeave(() => win.tab = "left");
            t.check(win.tab === tab, tab + ": the window stays until the bar has answered");
            Settings.refused([key], "", "damaged");
            t.check(win.tab === tab && win.current.dirty, tab + ": not saved: it stays there and unapplied");
            t.check(!win.current.busy, tab + ": and is not busy");
            t.check(note().startsWith("Not saved: ") && note().includes("mistake"), tab + ": it says why: " + note());
            t.check(applyBar.dirtyText.startsWith("Not saved"), tab + ": the Apply bar says so: " + applyBar.dirtyText);
            // a save from elsewhere later does not carry out the leave that was given up
            Settings.committed([key]);
            t.check(win.tab === tab, tab + ": the failed Apply does not leave later");
            Settings.drop([key]);
            t.check(note() === "", tab + ": discarded: the reason goes");
        }
        win.tab = "bar";
        Settings.stage("barHeight", Settings.barHeight + 1);
        t.applyAndLeave(() => win.tab = "left");
        Settings.landed(["barHeight"]);
        t.check(win.tab === "left", "saved: it leaves");
        t.check(bar.commits === 4, "one commit for each Apply: " + bar.commits);
        console.log(t.failures ? "UNSAVED DONE with failures" : "UNSAVED PASS");
        Qt.quit();
    })
}
