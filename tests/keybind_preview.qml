import QtQuick
import Quickshell
import qs.services
import qs.sleepysettings

// The harness of tests/keybind_preview.py: the import preview with a command whose end is far past the width of a row.
ShellRoot {
    id: t

    // harmless words; what matters is that the end is read by the one who says yes
    readonly property string command: "kitty" + " ".repeat(300) + "; echo THE-END"

    Item {
        width: 560
        height: 800

        KeybindShare {
            id: share
            width: parent.width // qmllint disable unqualified
        }
    }

    function find(item, name, out) {
        if (item.objectName === name)
            out.push(item);
        for (const c of item.children)
            find(c, name, out);
        return out;
    }

    Component.onCompleted: {
        Keybinds.importPlan = Keybinds.plan({
            format: "lua",
            errors: [],
            binds: [{ line: 1, combo: "SUPER + F12", run: t.command, action: "Run " + t.command, flags: [], lua: "" }]
        });
        Qt.callLater(() => {
            const shown = t.find(share, "importRun", []).filter(x => x.visible);
            // the row wraps anywhere and cuts nothing: no elide, no limit of lines
            const ok = shown.length === 1 && shown[0].text === t.command && shown[0].wrapMode === Text.WrapAnywhere
                && shown[0].elide === Text.ElideNone && shown[0].maximumLineCount > 1000 && shown[0].textFormat === Text.PlainText;
            console.log("PREVIEWTEST " + (ok ? "PASS" : "FAIL the whole command is shown, wrapped (rows found: " + shown.length + ")"));
            Qt.quit();
        });
    }
}
