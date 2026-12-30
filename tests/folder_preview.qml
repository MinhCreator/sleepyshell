import QtQuick
import Quickshell
import qs.services
import qs.sleepysettings

// The harness of tests/folder_preview.py, which copies it as shell.qml into a throwaway shell folder: the real
// Sleepysettings window on the Theme tab. It says which folder icons the preview's tip shows once they are drawn.
ShellRoot {
    id: t

    Sleepysettings {
        id: win
        open: true
    }

    // the pictures after "With:" in the switch's tip
    readonly property string shown: {
        const tip = win.current?.folderTip ?? ""; // qmllint disable missing-property
        const at = tip.indexOf("With: ");
        return at < 0 ? "" : (tip.slice(at).match(/file:\/\/[^"]+/g) ?? []).join(" ");
    }
    property bool told: false
    onShownChanged: {
        if (t.told || t.shown.split(" ").length !== 5)
            return;
        t.told = true;
        console.log("PREVIEW " + t.shown);
        Qt.quit();
    }

    Component.onCompleted: Qt.callLater(() => win.tab = "theme") // qmllint disable missing-property
}
