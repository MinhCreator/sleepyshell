import QtQuick
import Quickshell
import qs.services

// The harness of tests/keybind_edit.py: removes keybinds from the file it wrote, applies, and asks which keys are taken.
ShellRoot {
    id: t
    readonly property var binds: Keybinds // qmllint disable unqualified
    readonly property bool ready: HyprConfig.ready // qmllint disable unqualified
    property int failed: 0
    property bool started: false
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

    function run() {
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
        t.binds.removeShellBind("sleepyshell:keys");
        for (const key of ["A", "B", "G"])
            t.binds.remove(place("SUPER + " + key));
        // a line written by hand while the draft waits
        t.binds.customText += 'hl.bind("SUPER + J", hl.dsp.exec_cmd("echo by hand"))\n';
        applied.enabled = true;
        t.binds.apply();
    }

    Connections {
        id: applied
        target: t.binds
        enabled: false
        function onDirtyChanged() {
            t.done();
        }
        function onWriteErrorChanged() {
            t.check(t.binds.writeError === "", t.binds.writeError);
            if (t.binds.writeError !== "")
                t.done();
        }
    }
    function done() {
        if (failed === 0)
            console.log("EDITTEST PASS");
        Qt.callLater(Qt.quit);
    }
}
