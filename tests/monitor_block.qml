import QtQuick
import Quickshell
import Quickshell.Io
import qs.services

// The harness of tests/monitor_block.py: what Sleepysettings reads from monitors.lua and what Apply would write.
ShellRoot {
    id: t
    readonly property var displays: Displays // qmllint disable unqualified
    property int failed: 0

    function check(ok, what) {
        if (ok)
            return;
        failed++;
        console.log("MONITORTEST FAIL " + what.replace(/\n/g, "|"));
    }

    function monitors(names) {
        return JSON.stringify(names.map(n => ({ name: n, model: "", availableModes: ["1920x1080@60.00Hz"], width: 1920, height: 1080, refreshRate: 60, scale: 1.333333, vrr: false })));
    }

    // the file as it is on disk, seen without an edit
    function open(text, names) {
        t.displays.monitors = [];
        t.displays.fileText = text;
        t.displays.setMonitors(monitors(names));
        t.displays.resetDraft();
    }

    function name() {
        const name = 'X", disabled = true, y = "';
        const draft = { mode: "1920x1080@60", scale: 1, vrr: 0, transform: 0, bitdepth: 8, cm: "srgb", sdrbrightness: 1, sdrsaturation: 1 };
        const text = t.displays.blockText(name, [], draft);
        const found = t.displays.blocks(text);
        check(found.length === 1 && found[0].output === name && !/^\s*disabled\s*=/m.test(text)
            && text.includes('output   = "X\\", disabled = true, y = \\""'), "the name is one escaped string: " + text);
    }

    // only the edited monitor's block changes, and in it only the edited value
    function edited() {
        const a = 'hl.monitor({\n    output = "A",\n    mode   = "preferred",\n    scale  = "auto",\n    vrr    = 1,\n})\n';
        const b = 'hl.monitor({ output = "B", scale = 1.333333 })\n';
        open(a + b, ["A", "B", "C"]);
        t.displays.setDraft("A", "vrr", 2);
        const text = t.displays.compose();
        check(text === a.replace("= 1", "= 2") + b, "only the edited value is written: " + text);
    }

    // a file changed elsewhere while an edit waits: the edit stays, nothing else goes back to its old value
    function changedElsewhere() {
        const file = 'hl.monitor({\n    output = "A",\n    vrr    = 1,\n    scale  = 1,\n})\nhl.monitor({\n    output = "B",\n    scale  = 1,\n})\n';
        const now = file.replace(/scale {2}= 1/g, "scale  = 2");
        open(file, ["A", "B"]);
        t.displays.setDraft("A", "vrr", 2);
        t.displays.fileText = now;
        t.displays.setMonitors(monitors(["A", "B"]));
        const text = t.displays.compose();
        check(text === now.replace("= 1", "= 2"), "a change made elsewhere stays: " + text);
    }

    function comments() {
        const read = body => {
            open("hl.monitor({\n" + body + "\n})\n", ["A"]);
            const c = t.displays.configured("A");
            return c.mode + " " + c.vrr + " " + t.displays.editable("A");
        };
        let got = read('output = "A", mode = "a", -- vrr = 2');
        check(got === "a 0 true", "a comment after a value is no key: " + got);
        got = read('output = "A", --[[ vrr = 2,\n mode = "b", ]] mode = "a",');
        check(got === "a 0 true", "a block comment is no key: " + got);
        got = read('output = "A", mode = "a -- b", vrr = 2');
        check(got === "a -- b 2 true", "two dashes in a string are no comment: " + got);
        got = read("output = 'A', mode = [[a]], vrr = 2");
        check(got === "a 2 true", "every kind of string is read: " + got);

        open('--[[\nhl.monitor({ output = "A", vrr = 1 })\n]]\nlocal s = "--" hl.monitor({ output = "A", vrr = 2 })\n', ["A"]);
        check(t.displays.configured("A").vrr === 2, "a block in a comment is no block, one after a string is");
    }

    function unreadable() {
        for (const v of ["vrr = on", "scale = 1 + 1", "scale = f(1, 2)", "scale = 1\n + 1", "reserved = { top = 1 }", "vrr = 1, vrr = 2", '["vrr"] = 1']) {
            open('hl.monitor({ output = "A", ' + v + " })\n", ["A"]);
            check(!t.displays.editable("A"), "not editable: " + v);
        }
        // a key the tab never sets is written back as it was
        open('hl.monitor({\n    output   = "A",\n    position = left,\n    vrr      = 1,\n})\n', ["A"]);
        t.displays.setDraft("A", "vrr", 2);
        check(t.displays.editable("A") && t.displays.compose().includes("position = left,\n    vrr      = 2,"), "another key's variable stays");
    }

    // nothing can follow the `return` that ends a file: a new block is refused and the edit stays, an old block is still edited
    function ended() {
        const file = 'hl.monitor({\n    output = "A",\n    vrr    = 1,\n})\nreturn {}\n';
        open(file, ["A", "B"]);
        t.displays.setDraft("B", "vrr", 2);
        t.displays.apply();
        check(!t.displays.pending && t.displays.fileText === file && t.displays.dirty && t.displays.writeError.includes("add it by hand"), "a block after the last return is refused: " + t.displays.fileText);
        t.displays.resetDraft();
        check(t.displays.writeError === "", "Discard takes the message away");
        t.displays.setDraft("A", "vrr", 2);
        check(t.displays.refusal() === "" && t.displays.compose() === file.replace("= 1", "= 2"), "an old block is still edited: " + t.displays.compose());
    }

    // Apply `name`'s new vrr on a file that holds `file`; `then` goes on once the file is written
    property var then: null
    function applied(file, name, then) {
        editor.reload();
        // setText does nothing with the text it last saw, so it looks first
        editor.text();
        editor.setText(file);
        open(file, ["A", "B"]);
        t.displays.setDraft(name, "vrr", 2);
        t.then = then;
        t.displays.apply();
    }
    Connections {
        target: t.displays
        function onPendingChanged() {
            const then = t.then;
            t.then = null;
            if (then)
                Qt.callLater(then);
        }
        function onWriteErrorChanged() {
            if (!t.then || t.displays.writeError === "")
                return;
            t.check(false, "Apply: " + t.displays.writeError);
            t.done();
        }
    }

    // Revert after a hand edit during the countdown: `edit` makes it from the text that Apply wrote. `then` gets the file on disk.
    function reverted(file, name, edit, then) {
        applied(file, name, () => {
            reader.reload();
            const applied = reader.text();
            check(applied !== file && applied === t.displays.fileText, "Apply wrote the file: " + applied);
            const now = edit(applied);
            editor.reload();
            if (now !== editor.text())
                editor.setText(now);
            // at once: the watcher has not told the service about the edit yet
            t.displays.revert();
            reader.reload();
            const text = reader.text();
            // the runner gives it to luac
            console.log("MONITORLUA " + JSON.stringify(text));
            check(!t.displays.pending && !t.displays.dirty && t.displays.fileText === text, "the tab shows the file: " + t.displays.fileText);
            then(text);
        });
    }

    // Revert takes back what Apply wrote and nothing else
    function revert() {
        const a = 'hl.monitor({\n    output = "A", -- mine\n    scale  = "auto",\n    vrr    = 1,\n})\n';
        const hand = "-- by hand\n";
        const steps = [
            ["without a hand edit the old file is back", "A", x => x, a],
            ["a hand edit beside the block stays", "A", x => hand + x + hand, hand + a + hand],
            ["an added block goes, the hand edit stays", "B", x => x + hand, a + hand],
            ["a block put back by hand is fine", "A", () => a + hand, a + hand],
            // the block itself was edited, or is part of other code now: the file stays as the user left it, and the tab says so
            ["an edited block stays", "A", x => x.replace("= 2", "= 3")],
            ["an edited added block stays", "B", x => x.replace("= 2", "= 3")],
            ["a block in other code stays", "B", x => x + ":f()\n"],
            ["a block that is there twice stays", "A", x => x + x],
            ["a removed block stays", "A", () => hand]
        ];
        const next = () => {
            const step = steps.shift();
            if (!step) {
                deleted();
                return;
            }
            const [what, name, edit, back] = step;
            let mine = "";
            reverted(a, name, x => mine = edit(x), got => {
                const error = t.displays.writeError;
                check(back !== undefined ? got === back && error === "" : got === mine && error.includes("by hand") && error.includes(name), what + ": " + error + ": " + got);
                next();
            });
        };
        next();
    }

    // the file was deleted during the countdown: there is no hand edit to lose, so the old one comes back
    function deleted() {
        applied('hl.monitor({\n    output = "A",\n    vrr    = 1,\n})\n', "A", () => remover.running = true);
    }
    Process {
        id: remover
        command: ["rm", "--", t.displays.path]
        onExited: {
            t.displays.revert();
            reader.reload();
            t.check(reader.text().includes("vrr    = 1") && t.displays.writeError === "", "a deleted file is written again: " + reader.text());
            t.done();
        }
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

    Component.onCompleted: {
        name();
        edited();
        changedElsewhere();
        comments();
        unreadable();
        ended();
        revert();
    }
    function done() {
        if (failed === 0)
            console.log("MONITORTEST PASS");
        Qt.callLater(Qt.quit);
    }
}
