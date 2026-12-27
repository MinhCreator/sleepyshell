import QtQuick
import QtTest
import Quickshell
import qs.sleepylock

// tests/lock_surface.py runs this as a throwaway shell's shell.qml: the real SleepylockSurface over a stand-in
// context (no lock, no PAM), driven by key events.
FloatingWindow {
    id: win
    implicitWidth: 800
    implicitHeight: 800

    QtObject {
        id: fake
        property string currentText: ""
        property bool unlockInProgress: false
        property bool showFailure: false
        property string failureText: ""
        property bool capsLock: false
        property var wallpapers: ({})
        function tryUnlock() {}
        function wake(why) {}
    }

    SleepylockSurface {
        id: surface
        anchors.fill: parent // qmllint disable unqualified unresolved-type
        context: fake
    }

    TestCase {
        when: surface.width > 0
        name: "surface"

        function check(what, got, want) {
            console.log("LOCKTEST " + (got === want ? "PASS " : "FAIL ") + what);
        }

        function type(text) {
            for (const c of text)
                keyClick(c);
        }

        function cleanupTestCase() {
            console.log("LOCKTEST done");
            Qt.quit();
        }

        function test_wallpaper() {
            const image = findChild(surface, "wallpaper");
            fake.wallpapers = {"": Quickshell.env("LOCKTEST_IMAGE")};
            tryCompare(image, "status", Image.Ready);
            check("the wallpaper is decoded at the screen's size, not the file's", image.implicitHeight <= surface.height + 96, true);
        }

        function test_input() {
            Quickshell.clipboardText = "copied";
            type("hunter2");
            check("typing reaches the field", fake.currentText, "hunter2");
            for (let i = 0; i < 7; i++)
                keyClick(Qt.Key_Backspace);
            keyClick(Qt.Key_Z, Qt.ControlModifier);
            check("undo does not bring an erased password back", fake.currentText, "");
            keyClick(Qt.Key_Z, Qt.ControlModifier | Qt.ShiftModifier);
            check("redo does nothing", fake.currentText, "");
            fake.currentText = "";
            keyClick(Qt.Key_V, Qt.ControlModifier);
            check("Ctrl+V does not paste", fake.currentText, "");
            fake.currentText = "";
            keyClick(Qt.Key_Insert, Qt.ShiftModifier);
            check("Shift+Insert does not paste", fake.currentText, "");
        }
    }
}
