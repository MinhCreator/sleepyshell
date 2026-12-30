import QtQuick
import Quickshell
import Quickshell.Io
import qs.services

// The harness of tests/keybind_edit.py: removes keybinds from the file it wrote, applies, and asks which keys are taken.
ShellRoot {
    id: t
    readonly property var binds: Keybinds // qmllint disable unqualified
    readonly property bool ready: HyprConfig.ready // qmllint disable unqualified
    property int failed: 0
    property bool started: false
    property bool finished: false
    readonly property bool loaded: ready && t.binds.customText !== ""

    onLoadedChanged: if (loaded && !started) {
        started = true;
        Qt.callLater(run);
    }

    function check(ok, what) {
        if (ok)
            return;
        failed++;
        console.log("EDITTEST FAIL " + what);
    }

    function place(combo) {
        return t.binds.custom.map(b => b.combo).lastIndexOf(combo);
    }

    // An import with "Take imported" for `key`, into a file with these lines. Returns the preview's row and the lines that would go.
    function take(lines, key, meanwhile) {
        t.binds.discard();
        t.binds.customText = lines.join("\n") + "\n";
        t.binds.importPlan = t.binds.plan({ format: "lua", errors: [], binds: [{ line: 1, combo: "SUPER + " + key, run: "echo new", action: "Run echo new", flags: [], lua: "" }] });
        t.binds.setAllConflicts("theirs");
        const item = t.binds.importPlan.items[0];
        if (meanwhile)
            t.binds.customText += meanwhile + "\n";
        const added = t.binds.confirmImport();
        const gone = t.binds.removed.map(id => JSON.parse(id).text.trim());
        t.binds.discard();
        return { item: item, added: added, gone: gone };
    }

    // an import removes only what its preview named
    function imports() {
        const file = t.binds.customText;
        const plain = 'hl.bind("SUPER + 4", hl.dsp.exec_cmd("echo mine"))';
        const second = 'hl.bind("SUPER + 4", hl.dsp.exec_cmd("echo second"))';
        const loop = ["for i = 1, 9 do", '    hl.bind("SUPER + " .. i, hl.dsp.focus({ workspace = i }))', "end"];
        const named = ["for _, n in ipairs({ 1, 2 }) do", '    hl.bind("SUPER + " .. n, hl.dsp.focus({ workspace = n }))', "end"];

        const one = take([plain], "4");
        check(!one.item.builtin && one.item.note === "Yours: Run echo mine" && one.added === 1 && one.gone.join() === plain, "one plain keybind is replaced: " + JSON.stringify(one));
        const two = take([plain, second], "4");
        check(two.item.note.includes("echo mine") && two.item.note.includes("echo second") && two.added === 1 && two.gone.length === 2, "the preview names both keybinds it replaces: " + JSON.stringify(two));

        const kept = { "a loop": [loop, "4"], "a keybind, then a loop": [[plain].concat(loop), "4"], "a loop, then a keybind": [loop.concat([plain]), "4"],
            "a loop whose variable is also the name of a key": [named, "N"] };
        for (const what in kept) {
            const r = take(kept[what][0], kept[what][1]);
            check(r.item.builtin && r.added === 0 && r.gone.length === 0, what + " stays: " + JSON.stringify(r));
        }

        const late = take([plain], "4", second);
        check(late.added === 1 && late.gone.join() === plain, "a keybind that came after the preview stays: " + JSON.stringify(late));
        t.binds.customText = file;
    }

    // a keybind that is part of the code before or after it is refused, whichever line that code is on
    function joined() {
        const file = t.binds.customText;
        const bind = 'hl.bind("SUPER + 4", hl.dsp.exec_cmd("echo mine"))';
        const tried = text => {
            t.binds.customText = text;
            const refusal = t.binds.remove(0);
            const staged = t.binds.dirty;
            t.binds.discard();
            return refusal.includes("edit it by hand") && !staged ? "refused" : refusal === "" && staged ? "removed" : "unclear: " + refusal;
        };
        for (const part of [bind + "\n:set_enabled(false)\n", bind + " -- note\n\n  :set_enabled(false)\n", bind + "\n.x = 1\n", bind + "\n(f or g)()\n",
                "f()\n" + bind + ";\n(f or g)()\n", bind + '\n"text"\n', "local h =\n" + bind + "\n", "local h = -- note\n" + bind + "\nf()\n", "f(1,\n" + bind + "\n)\n",
                "local h = a or\n" + bind + "\n", "local h = a\nand b == c or not\n" + bind + "\n", "local h = f() ..\n" + bind + "\n", "return\n" + bind + "\n", "local h = {\n" + bind + "\n}\n"])
            check(tried(part) === "refused", "part of other code is refused: " + tried(part) + ": " + part.replace(/\n/g, "|"));
        for (const whole of [bind, "f()\n" + bind + "\ng()\n", "local a = 1\n" + bind + ";\nlocal b = 2\n", 'local a = "return"\n' + bind + "\n-- and :this\norder = 1\n",
                "if a then\n" + bind + "\nend\n", "local a = {}\n" + bind + "\nreturn a\n"])
            check(tried(whole) === "removed", "a statement of its own is removed: " + tried(whole) + ": " + whole.replace(/\n/g, "|"));
        t.binds.customText = file;
    }

    // nothing can follow the `return` that ends a file: adding is refused, removing still works
    function ended() {
        const file = t.binds.customText;
        const bind = 'hl.bind("SUPER + 4", hl.dsp.exec_cmd("echo mine"))\n';
        for (const end of ["return", "return {}\n", "return { a = 1 } -- end\n-- note\n", "return function() if a then return 1 end return 2 end\n", "local function f() return 1 end\nreturn f\n",
                "repeat local a = b until a\nreturn;\n"]) {
            t.binds.customText = bind + end;
            const what = ": " + end.replace(/\n/g, "|");
            check(t.binds.add("SUPER + 9", "echo new").includes("add it by hand") && !t.binds.dirty, "adding after the last return is refused" + what);
            check(t.binds.setShellBind("sleepyshell:clicks", "SUPER + 9").includes("add it by hand") && !t.binds.dirty, "a shell shortcut too" + what);
            check(t.binds.remove(0) === "" && t.binds.dirty, "removing works" + what);
            t.binds.discard();
        }
        for (const body of ["local function f() return 1 end\n", "if a then return end\n", "for i = 1, 2 do\n    while a do\n        return\n    end\nend\n", "repeat return until a\n",
                "if a then f() elseif b then return else f() end\n", 'local a = "return" -- return\n--[[\nreturn\n]]\n', "local returned = 1\n"]) {
            t.binds.customText = bind + body;
            check(t.binds.add("SUPER + 9", "echo new") === "" && t.binds.dirty, "a return inside a block does not end the file: " + body.replace(/\n/g, "|"));
            t.binds.discard();
        }

        t.binds.customText = file;
    }

    function run() {
        imports();
        joined();
        ended();
        const combos = t.binds.custom.map(b => b.combo.slice(-1)).join("");
        check(combos === "ABCDEGGH", "the keybinds of the file, without the one in a comment: " + combos);
        check(t.binds.custom.find(b => b.combo === "SUPER + B")?.run === 'echo ")" gone', "a command in long brackets is read");

        // which keys are taken
        const taken = combo => t.binds.conflict(combo)?.action ?? "";
        check(taken("SUPER + Return") === "Run echo main", "code:36 is Return: " + taken("SUPER + Return"));
        check(taken("SUPER + F2") !== "", "a loop's F2 is taken");
        check(taken("SUPER + 5") === "", "a loop over F1 to F3 does not take 5: " + taken("SUPER + 5"));

        // two keybinds on one line: refused, nothing staged
        const refusal = t.binds.remove(place("SUPER + D"));
        check(String(refusal).includes("edit it by hand") && !t.binds.dirty, "a shared line is refused: " + refusal);
        t.binds.discard();

        const plan = t.binds.plan({ format: "lua", errors: [], binds: ["D", "G"].map(k => ({ line: 1, combo: "SUPER + " + k, run: "echo new", action: "Run echo new", flags: [], lua: "" })) });
        check(plan.items[0].builtin && !plan.items[1].builtin, "an import does not offer to replace a keybind that shares its line");

        // a line that only names the event in its comment is not the event's keybind
        check(t.binds.shellBindOf("sleepyshell:keys")?.combo === "SUPER + H", "the keybind that sends the event is found");
        waits.start();
    }

    // Applies that write nothing, because of a hand edit the tab has not read yet, and one onto a file Sleepysettings did not create
    QtObject {
        id: waits
        readonly property string bind: 'hl.bind("SUPER + 4", hl.dsp.exec_cmd("echo mine"))\n'
        readonly property string mark: "-- Keybinds added in Sleepysettings\n"
        // [the file, what is staged, the file after the hand edit, words of the message]
        readonly property var cases: [
            [bind, () => t.binds.remove(0), bind.replace("mine", "changed"), "changed by hand"],
            [bind + bind, () => t.binds.remove(1), bind, "changed by hand"],
            [bind, () => t.binds.remove(0), bind + ":set_enabled(false)\n", "edit it by hand"],
            [bind, () => t.binds.add("SUPER + 9", "echo new"), bind + "return {}\n", "add it by hand"]
        ]
        property int at: -1
        property string file: ""
        property int asked: 0
        property bool sent: false

        function start() {
            file = t.binds.customText;
            next();
        }
        // the file with `text`, a draft of `stage` on it, then the hand edit and Apply, before the tab reads the file again
        function apply(text, stage, edited) {
            sent = false;
            t.binds.discard();
            disk.setText(text);
            t.binds.customText = text;
            t.check(stage() === "" && t.binds.dirty, "staged on " + text);
            disk.setText(edited);
            sent = true;
            t.binds.apply();
        }
        function next() {
            at++;
            if (at < cases.length)
                apply(mark + cases[at][0], cases[at][1], mark + cases[at][2]);
            else
                apply(bind, () => t.binds.remove(0), bind + "f()\n");
        }
        function refused() {
            const words = cases[at]?.[3] ?? "no message";
            disk.reload();
            disk.waitForJob();
            t.check(t.binds.writeError.includes(words) && t.binds.dirty, "Apply says why (" + words + "): " + t.binds.writeError);
            t.check(disk.text() === mark + (cases[at]?.[2] ?? ""), "a refused Apply leaves the file: " + disk.text());
            t.check(t.binds.writeError.includes("Discard") !== t.binds.writeError.includes("still there to apply"), "one advice, not two: " + t.binds.writeError);
            sent = false;
            t.binds.discard();
            t.check(t.binds.writeError === "", "Discard takes the message away");
            next();
        }
        // the first yes comes after one more hand edit, so it is asked again
        function ask() {
            asked++;
            t.check(t.binds.customAsk.removed.join() === bind.trim() && t.binds.dirty, "the lines are shown: " + JSON.stringify(t.binds.customAsk));
            if (asked === 1)
                disk.setText(bind + "g()\n");
            t.binds.confirmWrite();
        }
        function accepted() {
            disk.reload();
            disk.waitForJob();
            t.check(asked === 2 && disk.text().startsWith(mark.trim()) && disk.text().endsWith("\ng()\n") && !disk.text().includes(bind),
                "the accepted change is written after " + asked + " questions: " + disk.text());
            asked = 0;
            disk.setText(file);
            t.binds.customText = file;
            t.last();
        }
    }

    function last() {
        t.binds.removeShellBind("sleepyshell:keys");
        for (const key of ["A", "B", "G"])
            t.binds.remove(place("SUPER + " + key));
        // a line written by hand while the draft waits, which the tab has not read yet
        disk.setText(t.binds.customText + 'hl.bind("SUPER + J", hl.dsp.exec_cmd("echo by hand"))\n');
        finished = true;
        t.binds.apply();
    }

    // the user's own editor: the text is in the file when setText returns
    FileView {
        id: disk
        path: t.binds.customPath
        blockWrites: true
    }

    Connections {
        id: applied
        target: t.binds
        enabled: waits.at >= 0
        function onCustomAskChanged() {
            if (t.binds.customAsk)
                Qt.callLater(waits.ask);
        }
        function onDirtyChanged() {
            if (t.binds.dirty)
                return;
            if (t.finished) {
                t.done();
            } else if (waits.asked > 0) {
                waits.sent = false;
                Qt.callLater(waits.accepted);
            } else if (waits.sent) {
                t.check(false, "Apply wrote the file, case " + waits.at);
                t.done();
            }
        }
        function onWriteErrorChanged() {
            if (t.binds.writeError === "")
                return;
            if (waits.at < waits.cases.length) {
                Qt.callLater(waits.refused);
            } else {
                t.check(false, t.binds.writeError);
                t.done();
            }
        }
    }
    function done() {
        if (failed === 0)
            console.log("EDITTEST PASS");
        Qt.callLater(Qt.quit);
    }
}
