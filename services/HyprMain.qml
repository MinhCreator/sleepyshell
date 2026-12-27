pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

// Where the parts of the user's Hyprland config lie. A part (nightlight.lua, sleepybinds.lua, ...) sits in
// hypr/modules/ or beside hyprland.lua; the require line in hyprland.lua says which, so the shell writes the file that
// Hyprland loads. Cheap enough for the Bar: it reads one file (HyprConfig, for the settings window, follows them all).
Singleton {
    id: root

    readonly property string dir: Xdg.configHome + "/hypr" // qmllint disable missing-property
    readonly property string text: file.text()

    // the path of a part; without a require line for it, in modules/ as the installer sets it up
    function part(name) {
        const flat = new RegExp("^[ \\t]*require[ \\t]*\\(?[ \\t]*[\"']" + name + "[\"']", "m").test(root.text);
        return root.dir + (flat ? "/" : "/modules/") + name + ".lua";
    }

    FileView {
        id: file
        path: root.dir + "/hyprland.lua"
        // the first answer must be right: a write to the wrong place would be lost without a word
        blockLoading: true
        watchChanges: true
        printErrors: false
        onFileChanged: reload()
    }
}
