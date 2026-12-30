import QtQuick
import Quickshell
import Quickshell.Io
import qs.services

// The harness of tests/monitor_apply.py: Apply, the countdown and Revert with a script that works, waits, hangs or breaks.
ShellRoot {
    id: t
    readonly property var displays: Displays // qmllint disable unqualified
    readonly property string old: 'hl.monitor({\n    output = "A",\n    vrr    = 1,\n})\n'
    readonly property string edited: 'hl.monitor({\n    output = "A",\n    vrr    = 2,\n})\n'
    property int failed: 0
    property var steps: [works, waits, hangs, halfway, broken, byHand, gone, stuck, create]
    // what runs when the write of Apply has ended, and when the program `run` started has
    property var written: null
    property var ran: null
    // programs asked for while another one still runs
    property var waiting: []

    function check(ok, what) {
        if (ok)
            return;
        failed++;
        console.log("APPLYTEST FAIL " + what.replace(/\n/g, "|"));
    }

    function next() {
        const step = steps.shift();
        if (step) {
            step();
            return;
        }
        if (failed === 0)
            console.log("APPLYTEST PASS");
        Qt.callLater(Qt.quit);
    }

    function disk() {
        reader.reload();
        // text() waits for the read, `loaded` does not
        const text = reader.text();
        return reader.loaded ? text : "";
    }

    // setText does nothing with the text it last saw, so it looks first
    function put(text) {
        editor.reload();
        editor.text();
        editor.setText(text);
    }

    function run(command, then) {
        if (runner.running) {
            waiting.push([command, then]);
            return;
        }
        ran = then;
        runner.command = command;
        runner.running = true;
    }

    // the old file is there and seen, vrr is edited, and Apply is pressed
    function apply(how, then) {
        mode.setText(how);
        put(old);
        t.displays.fileText = old;
        t.displays.setMonitors(JSON.stringify([{ name: "A", model: "", availableModes: [], width: 1920, height: 1080, refreshRate: 60, scale: 1, vrr: false }]));
        t.displays.resetDraft();
        t.displays.setDraft("A", "vrr", 2);
        written = then;
        t.displays.apply();
    }

    function applied(what) {
        check(t.displays.pending && t.displays.countdown === 15 && t.displays.writeError === "" && disk() === edited, what + ": the countdown runs: " + t.displays.writeError + disk());
    }

    function refused(what) {
        check(!t.displays.pending, what + ": no countdown");
        check(t.displays.dirty && t.displays.draft["A"].vrr === 2, what + ": the edit is still there to apply");
        check(t.displays.writeError.includes("still there to apply"), what + ": the tab says so: " + t.displays.writeError);
    }

    function reverted(what) {
        check(!t.displays.pending && !t.displays.dirty && t.displays.writeError === "" && disk() === old && t.displays.fileText === old, what + ": the old file is back: " + t.displays.writeError + disk());
    }

    // the last second of the countdown passes with nobody there, and the script is broken by then
    function works() {
        apply("works", () => {
            applied("works");
            run(["sh", "-c", 'cat "$1".bak-*', "sh", t.displays.path], () => {
                check(copies.text === old, "a dated copy of the old file: " + copies.text);
                mode.setText("broken");
                t.displays.countdown = 1;
                countdown.enabled = true;
            });
        });
    }
    Connections {
        id: countdown
        target: t.displays
        enabled: false
        function onPendingChanged() {
            countdown.enabled = false;
            Qt.callLater(() => {
                t.reverted("by itself");
                t.next();
            });
        }
    }

    function waits() {
        apply("waits", () => {
            applied("waits");
            t.displays.revert();
            reverted("waits");
            next();
        });
        check(t.displays.writing && !t.displays.pending && disk() === old, "no countdown before the file is written");
        run(["sh", "-c", 'echo >"$HOME/go"'], null);
    }

    // the new file is there, so the screen can be dark: the countdown must come although the script never ends
    function hangs() {
        t.displays.writeSeconds = 1;
        apply("hangs", () => {
            t.displays.writeSeconds = 10;
            applied("hangs");
            t.displays.revert();
            reverted("hangs");
            next();
        });
    }

    function halfway() {
        apply("halfway", () => {
            refused("halfway");
            check(disk() === old, "a file cut short is put back: " + disk());
            next();
        });
    }

    function broken() {
        apply("broken", () => {
            refused("broken");
            check(disk() === old, "nothing is written: " + disk());
            next();
        });
    }

    // the file changes after the window read it: it is read again, and the next Apply keeps the hand edit
    function byHand() {
        apply("waits", () => {
            refused("by hand");
            check(disk() === "-- mine\n" + old && t.displays.fileText === disk(), "the hand edit is read: " + t.displays.fileText);
            mode.setText("works");
            written = () => {
                check(t.displays.pending && disk() === "-- mine\n" + edited, "Apply again keeps the hand edit: " + disk());
                t.displays.revert();
                check(disk() === "-- mine\n" + old, "Revert keeps it too: " + disk());
                next();
            };
            t.displays.apply();
        });
        put("-- mine\n" + old);
        run(["sh", "-c", 'echo >"$HOME/go"'], null);
    }

    function gone() {
        apply("waits", () => {
            refused("gone");
            check(t.displays.fileText === "" && disk() === "", "a deleted file is not made again: " + disk());
            next();
        });
        run(["sh", "-c", 'rm -- "$1"; echo >"$HOME/go"', "sh", t.displays.path], null);
    }

    // the old file cannot be written back: the countdown starts again, until it can
    function stuck() {
        apply("works", () => run(["chmod", "400", t.displays.path], () => {
            t.displays.countdown = 1;
            t.displays.revert();
            check(t.displays.pending && t.displays.countdown === 15 && disk() === edited, "Revert is tried again: " + disk());
            check(t.displays.writeError.includes("monitors.lua.bak-"), "the tab names the copy: " + t.displays.writeError);
            run(["chmod", "600", t.displays.path], () => {
                t.displays.revert();
                reverted("stuck");
                next();
            });
        }));
    }

    function create() {
        t.displays.createFile();
        check(disk() === old && t.displays.fileText === old, "Create leaves a file that is there alone: " + disk());
        run(["rm", "--", t.displays.path], () => {
            t.displays.createFile();
            check(disk().includes('output   = "A"') && t.displays.fileText === disk() && !t.displays.pending, "Create makes the file: " + disk());
            next();
        });
    }

    Connections {
        target: t.displays
        function onWritingChanged() {
            const then = t.written;
            if (t.displays.writing || !then)
                return;
            t.written = null;
            Qt.callLater(then);
        }
    }

    Process {
        id: runner
        stdout: StdioCollector {
            id: copies
        }
        onExited: {
            const then = t.ran;
            t.ran = null;
            Qt.callLater(() => {
                if (then)
                    then();
                if (t.waiting.length > 0)
                    t.run(...t.waiting.shift());
            });
        }
    }

    FileView {
        id: mode
        path: Quickshell.env("HOME") + "/mode"
        preload: false
        atomicWrites: false
        blockWrites: true
    }
    FileView {
        id: editor
        path: t.displays.path
        preload: false
        atomicWrites: false
        blockWrites: true
        blockAllReads: true
    }
    FileView {
        id: reader
        path: t.displays.path
        preload: false
        blockAllReads: true
    }

    Component.onCompleted: next()
}
