import QtQuick
import Quickshell
import qs.services

// The harness of tests/notif_memory.py, which copies it as shell.qml into a throwaway shell folder: it says what is
// listed once the last notification ("END") has come.
// The linter cannot find the "qs" modules, so it takes every use of them for an unknown name:
// qmllint disable
ShellRoot {
    readonly property var list: Notifs.list
    onListChanged: if (list.some(n => n.summary === "END"))
        Qt.callLater(() => {
            const pictures = list.filter(n => String(n.image).startsWith("image://qsimage/")).length;
            const texts = list.filter(n => n.summary === "text").length;
            let click = "ok";
            try {
                Notifs.imagePath(list.find(n => n.summary === "typed"));
            } catch (e) {
                click = "threw";
            }
            console.log("MEMTEST " + JSON.stringify({ pictures: pictures, texts: texts, small: list.filter(n => n.summary === "small").length, click: click, chimes: Chime.played }));
            Qt.quit();
        })
}
