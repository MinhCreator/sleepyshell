import QtQuick
import Quickshell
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

    Component.onCompleted: {
        name();
        edited();
        changedElsewhere();
        comments();
        unreadable();
        ended();
        if (failed === 0)
            console.log("MONITORTEST PASS");
        Qt.callLater(Qt.quit);
    }
}
