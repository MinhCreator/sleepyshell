pragma ComponentBehavior: Bound

import QtQuick
import Quickshell
import Quickshell.Io
import qs.services
import qs.sleepysettings

// The harness of tests/hypridle_conf.py, which copies it as shell.qml into a throwaway shell folder. Each step writes
// the stand-in's plan, presses what the user would press and waits for what the window then shows.
ShellRoot {
    id: t
    property int failures: 0
    property var steps: []
    property var ready: null
    property var then: null
    property var dialog: null
    // how much of the stand-in's notes belongs to earlier steps
    property int seen: 0

    function check(ok, what) {
        if (!ok)
            t.failures++;
        console.log("HYPRIDLE " + (ok ? "ok   " : "FAIL ") + what);
    }
    function same(got, want, what) {
        t.check(got === want, what + (got === want ? "" : ": got " + JSON.stringify(got) + ", want " + JSON.stringify(want)));
    }
    function when(what, ready, then) {
        console.log("HYPRIDLE waiting for " + what);
        t.ready = ready;
        t.then = then;
    }
    function next() {
        const step = t.steps.shift();
        if (step) {
            step();
            return;
        }
        console.log(t.failures ? "HYPRIDLE DONE with failures" : "HYPRIDLE PASS");
        Qt.quit();
    }

    function find(item, test) {
        if (test(item))
            return item;
        for (const c of item.children ?? []) {
            const hit = t.find(c, test);
            if (hit)
                return hit;
        }
        return null;
    }
    // the text is on screen
    function shown(text) {
        return t.find(win.contentItem, i => i.visible && i.text === text) !== null;
    }
    // the stand-in's next answers; the calls so far are forgotten
    function plan(owned, print, exit) {
        planFile.setText(JSON.stringify({ owned: owned, print: print, exit: exit }));
        callsFile.reload();
        t.seen = callsFile.text().length;
    }
    function calls() {
        callsFile.reload();
        return callsFile.text().slice(t.seen).trim().split("\n").join(" | ");
    }
    function create() {
        FileChecks.create("hypridle");
    }
    function apply() {
        Settings.stage("idleDimMin", Settings.get("idleDimMin") + 1);
        win.current.apply(); // qmllint disable missing-property
        Settings.landed(["idleDimMin"]);
    }
    function asked(then) {
        t.when("the question", () => t.dialog.visible, then);
    }
    // A press while the run before it has not ended does nothing, and no signal says when it has: press until the
    // stand-in notes the `nth` question's --print. Never later, or a second one would start.
    function press(nth) {
        if (t.calls().split("--print").length <= nth)
            t.create();
    }
    function createAsked(nth, then) {
        t.when("the question of Create", () => {
            if (!t.dialog.visible)
                t.press(nth);
            return t.dialog.visible;
        }, then);
    }
    function yes() {
        t.dialog.finish(t.dialog.applyFn);
    }
    function cancel() {
        t.dialog.finish(null);
    }

    readonly property string createBody: "hypridle reads this file. It gets the idle timers set in the Idle tab, as below; nothing else is changed. Edit the timers in the Idle tab afterwards."
    readonly property string replaceBody: "Sleepy Shell did not write ~/.config/hypr/hypridle.conf, so it may hold your own idle setup. Apply replaces all of it with the lines below; a backup is kept beside it (hypridle.conf.bak-<date-time>). Cancel keeps your settings saved and leaves the file as it is."

    function question(title, body, button) {
        t.same(t.dialog.title, title, "title");
        t.same(t.dialog.body, body, "body");
        t.same(t.dialog.line, "first line\nsecond line", "shown lines");
        t.same(t.dialog.applyLabel, button, "button");
    }

    function refusedCreate(code, why) {
        t.steps.push(() => {
            t.plan(false, "first line\nsecond line", code);
            t.createAsked(1, () => {
                t.yes();
                t.when("the reason of a Create that ended " + code, () => t.shown(why), () => {
                    t.same(t.calls(), "--print --ac | --create --ac --expect CONF --expect-target CONF.real", "Create ended " + code + ": calls");
                    t.next();
                });
            });
        });
    }
    function refusedApply(code, why) {
        t.steps.push(() => {
            t.plan(true, "", code);
            t.apply();
            t.when("the reason of an Apply that ended " + code, () => t.shown(why) && !win.current.busy, () => {
                t.same(t.calls(), "--owned | --ac", "Apply ended " + code + ": calls");
                t.next();
            });
        });
    }

    function start() {
        t.dialog = win.current.confirm; // qmllint disable missing-property
        const create = "Create ~/.config/hypr/hypridle.conf?";
        const unsafe = "Nothing was written: the file is in a place Sleepy Shell doesn't write to (outside your home folder, or in a folder others can write).";
        const noLock = "Nothing was written: the lock that keeps two writes apart couldn't be used.";

        // Create: Cancel writes nothing, yes writes once
        t.steps.push(() => {
            t.plan(false, "first line\nsecond line", 0);
            t.createAsked(1, () => {
                t.question(create, t.createBody, "Create");
                t.cancel();
                t.createAsked(2, () => {
                    const again = t.dialog.applyFn;
                    t.yes();
                    again();
                    t.when("the write", () => t.calls().includes("--create"), () => {
                        t.same(t.calls(), "--print --ac | --print --ac | --create --ac --expect CONF --expect-target CONF.real", "Create: calls");
                        t.check(!t.find(win.contentItem, i => i.objectName === "createError" && i.visible), "no reason after a good Create");
                        t.next();
                    });
                });
            });
        });
        t.refusedCreate(5, "Nothing was written: the file exists already.");
        t.refusedCreate(6, "Nothing was written: the file to write changed after you confirmed. Create it again.");
        t.refusedCreate(7, unsafe);
        t.refusedCreate(8, noLock);
        t.refusedCreate(9, "hypridle.conf wasn't created: your settings file has a mistake. Fix the file, then create it again.");
        t.refusedCreate(10, "hypridle.conf is written, but hypridle didn't restart, so it may still use the old timers or not run. Restart it: systemctl --user restart hypridle.service");
        t.refusedCreate(1, "Writing hypridle.conf failed (exit 1).");
        t.steps.push(() => {
            t.plan(false, "", 0);
            t.when("the word about an empty content", () => {
                if (t.shown("The new hypridle.conf couldn't be prepared, so nothing was created."))
                    return true;
                t.press(1);
                return false;
            }, () => {
                t.check(!t.dialog.visible, "empty content: no question");
                t.same(t.calls(), "--print --ac", "empty content: calls");
                t.next();
            });
        });

        t.steps.push(() => {
            t.plan(false, "", 9);
            t.when("the reason why Create has no content to show", () => {
                if (t.shown("hypridle.conf wasn't created: your settings file has a mistake. Fix the file, then create it again."))
                    return true;
                t.press(1);
                return false;
            }, () => {
                t.check(!t.dialog.visible, "a damaged settings file: no question");
                t.next();
            });
        });

        // Apply, with a file there
        t.steps.push(() => {
            confFile.setText("# mine\n");
            FileChecks.refresh();
            t.when("the file to be seen", () => win.current.fileText === "", t.next);
        });
        // Cancel, then yes: the next call list would show a write after the Cancel
        t.steps.push(() => {
            t.plan(false, "first line\nsecond line", 0);
            t.apply();
            t.asked(() => {
                t.question("Replace hypridle.conf?", t.replaceBody, "Replace");
                t.check(!win.current.busy, "not busy while it asks");
                t.cancel();
                t.apply();
                t.asked(() => {
                    const again = t.dialog.applyFn;
                    t.yes();
                    t.when("the replace", () => t.calls().includes("--replace") && !win.current.busy, () => {
                        again();
                        t.check(!win.current.busy, "a second yes starts nothing");
                        t.same(t.calls(), "--owned | --print --ac | --owned | --print --ac | --ac --replace --expect CONF --expect-target CONF.real", "Apply: calls");
                        t.next();
                    });
                });
            });
        });
        // the file changed after the question
        t.steps.push(() => {
            const why = "Nothing was written: the file to write changed after you confirmed. Apply again.";
            t.plan(false, "first line\nsecond line", 6);
            t.apply();
            t.asked(() => {
                t.yes();
                t.when("the reason of a changed file", () => t.shown(why) && !win.current.busy, () => {
                    t.check(true, why);
                    t.next();
                });
            });
        });
        t.refusedApply(10, "hypridle.conf is written, but hypridle didn't restart, so it may still use the old timers or not run. Restart it: systemctl --user restart hypridle.service");
        t.refusedApply(3, "hypridle.conf wasn't changed: Sleepy Shell didn't write it. Apply again to be asked about replacing it.");
        t.refusedApply(4, "hypridle.conf isn't set up yet: Create it in Config.");
        t.refusedApply(7, unsafe);
        t.refusedApply(8, noLock);
        t.refusedApply(9, "hypridle.conf wasn't changed: your settings file has a mistake. Fix the file, then Apply again.");
        t.steps.push(() => {
            t.plan(false, "", 0);
            t.apply();
            t.when("the word about an empty content", () => t.shown("The new hypridle.conf couldn't be prepared, so nothing was replaced.") && !win.current.busy, () => {
                t.check(!t.dialog.visible, "empty content: no question");
                t.same(t.calls(), "--owned | --print --ac", "empty content: calls");
                t.next();
            });
        });
        t.steps.push(() => {
            t.plan(false, "", 9);
            t.apply();
            t.when("the reason why Apply has no content to show", () => t.shown("hypridle.conf wasn't changed: your settings file has a mistake. Fix the file, then Apply again.") && !win.current.busy, () => {
                t.same(t.calls(), "--owned | --print --ac", "a damaged settings file: calls");
                t.next();
            });
        });
        t.next();
    }

    Sleepysettings {
        id: win
        open: true
    }
    FileView {
        id: confFile
        path: Quickshell.env("XDG_CONFIG_HOME") + "/hypr/hypridle.conf"
        blockWrites: true
        printErrors: false
    }
    FileView {
        id: planFile
        path: Quickshell.env("TEST") + "/plan"
        blockWrites: true
        printErrors: false
    }
    FileView {
        id: callsFile
        path: Quickshell.env("TEST") + "/calls"
        blockAllReads: true
    }
    QtObject {
        id: bar
        readonly property bool connected: true
        function commit(values) {}
        function toggle(name) {}
    }
    Timer {
        interval: 10
        repeat: true
        running: true
        onTriggered: {
            if (!t.ready || !t.ready())
                return;
            const go = t.then;
            t.ready = null;
            go();
        }
    }
    Component.onCompleted: t.when("the window", () => {
        if (!Deps.ready)
            return false;
        // here and not at the start: the window's own link sets itself then
        Settings.link = bar;
        win.tab = "idle";
        return FileChecks.problem("hypridle") !== null && FileChecks.problem("hypridle").action === "create";
    }, t.start)
}
