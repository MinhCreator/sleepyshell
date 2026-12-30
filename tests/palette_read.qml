import QtQuick
import Quickshell
import Quickshell.Io
import qs
import qs.services

// The harness of tests/palette_read.py, which copies it as shell.qml into a throwaway shell folder. Each step changes
// sleepysettings.toml as the theme would and waits until the colours are the expected ones.
ShellRoot {
    id: t

    readonly property string look: [Theme.surface, Theme.fg, Theme.accent, Theme.primary, Settings.barHeight].join(" ") // qmllint disable unqualified
    property string expected: ""
    property string step: ""
    property var next: null
    readonly property string good: "[palette]\nsurface = \"#a00001\"\non_surface = \"#A00002\"\nprimary_container = \"#a00003\"\nprimary = \"#a00004\"\non_primary = \"#a0000b\"\n"
        + "surface_container = \"#a00005\"\nsurface_container_high = \"#a00006\"\nsurface_container_highest = \"#a00007\"\n"
        + "on_primary_container = \"#a00008\"\nerror_container = \"#a00009\"\non_error_container = \"#a0000a\"\n"

    function waitFor(step, expected, next) {
        t.step = step;
        t.next = next;
        t.expected = expected;
        t.check();
    }
    function check() {
        if (t.next === null || t.look !== t.expected)
            return;
        const then = t.next;
        t.next = null;
        console.log("PALETTE ok   " + t.step);
        Qt.callLater(then);
    }
    onLookChanged: check()

    FileView {
        id: editor
        path: Settings.path // qmllint disable unqualified
        preload: false
        blockWrites: true
    }

    Component.onCompleted: {
        if (Quickshell.env("PALETTE_START_ONLY"))
            waitFor("started with [palette]", "#a00001 #a00002 #a00003 #a00004 36", done);
        else
            // no accent in the colours file, and a primary that is no colour: the built-in ones
            waitFor("without [palette] the colours file counts", "#b00001 #b00002 #00497b #9dcaff 30", changed);
    }
    function changed() {
        editor.setText(t.good);
        waitFor("a new [palette] shows without a restart", "#a00001 #a00002 #a00003 #a00004 30", others);
    }
    function others() {
        const rest = [Theme.container, Theme.containerHigh, Theme.containerHighest, Theme.accentFg, Theme.urgent, Theme.urgentFg].join(" "); // qmllint disable unqualified
        console.log("PALETTE " + (rest === "#a00005 #a00006 #a00007 #a00008 #a00009 #a0000a" ? "ok   the other roles too" : "FAIL the other roles: " + rest));
        // surface is no #rrggbb, on_surface is no text, primary is missing
        const bad = t.good.replace("#a00001", "#80a00001").replace("\"#A00002\"", "5").replace(/^primary = .*\n/m, "");
        editor.setText(bad);
        waitFor("a role it cannot use falls back, the others stay", "#b00001 #b00002 #a00003 #9dcaff 30", () => {
            editor.setText("[bar]\nbarHeight = 36\n\n" + bad);
            waitFor("another setting changes", "#b00001 #b00002 #a00003 #9dcaff 36", removed);
        });
    }
    function removed() {
        editor.setText("[bar]\nbarHeight = 31\n");
        waitFor("[palette] removed: the colours file again", "#b00001 #b00002 #00497b #9dcaff 31", done);
    }
    function done() {
        console.log("PALETTE DONE");
        Qt.quit();
    }
}
