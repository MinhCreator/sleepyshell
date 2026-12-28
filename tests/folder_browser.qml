import QtQuick
import Quickshell
import qs.sleepysettings.components

// The harness of tests/folder_browser.py, which copies it as shell.qml into a throwaway shell folder: the settings
// window's folder chooser, opened on a folder with "#", "?" and "%" in its name.
ShellRoot {
    id: t
    // follows the list; the runner holds the only timeout
    readonly property string names: browser.names().join()
    onNamesChanged: {
        if (t.names !== "inside/")
            return;
        console.log("FOLDER PASS");
        Qt.quit();
    }

    FolderBrowser {
        id: browser
        // as in the window: it exists first and is opened on a folder later
        Component.onCompleted: browser.open(Quickshell.env("HOME") + "/a#b?c%41", null)
    }
}
