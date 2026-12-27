import QtQuick
import Quickshell
import qs.services
import qs.sleepybar.widgets.updates

// The harness of tests/updates_once.py, which copies it as shell.qml into a throwaway shell folder: two Updates
// Widgets, as on two monitors, are both asked to check. Ends when both have the result; the runner counts the runs
// and holds the only timeout. It touches the Widgets only, so it asks the same of any design behind them.
ShellRoot {
    id: t

    property bool asked: false
    property bool told: false
    // the glyph of a Widget that is not checking
    readonly property int idle: 0xF03D6

    function look() {
        if (!asked || told || first.glyph !== idle || second.glyph !== idle || first.text === "" || second.text === "")
            return;
        told = true;
        console.log("UPDATESTEST result " + first.text + " " + second.text);
        Qt.quit();
    }

    Updates {
        id: first
        bar: null
        onGlyphChanged: t.look()
        onTextChanged: t.look()
    }
    Updates {
        id: second
        bar: null
        onGlyphChanged: t.look()
        onTextChanged: t.look()
    }

    // later: a click can only come once both Widgets are complete
    Component.onCompleted: Qt.callLater(() => {
        first.clicked(Qt.RightButton);
        second.clicked(Qt.RightButton);
        t.asked = true;
        t.look();
    })
}
