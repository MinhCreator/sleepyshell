import QtQuick
import Quickshell
import Quickshell.Io
import qs.services

// The harness of tests/flat_layout.py: which files the shell takes for the parts of this Hyprland config. With
// FLAT_MOVE set it then writes that text into hyprland.lua and says again where night light lies, once that changes.
ShellRoot {
    id: root
    readonly property string night: NightLight.path // qmllint disable unqualified
    property string first: ""
    onNightChanged: if (first !== "" && night !== first) {
        console.log("MOVED " + night);
        Qt.callLater(Qt.quit);
    }
    FileView {
        id: main
        path: Quickshell.env("HOME") + "/.config/hypr/hyprland.lua"
        atomicWrites: false
        printErrors: false
    }
    Component.onCompleted: {
        first = night;
        console.log("LAYOUT " + JSON.stringify([night, Keybinds.defaultCustomPath, Keybinds.fallbackBindsPath])); // qmllint disable unqualified
        if (Quickshell.env("FLAT_MOVE"))
            main.setText(Quickshell.env("FLAT_MOVE"));
        else
            Qt.callLater(Qt.quit);
    }
}
