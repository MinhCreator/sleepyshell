import QtQuick
import QtTest
import Quickshell
import qs.sleepysettings.components

// The harness of tests/field_label.py, which copies it as shell.qml into a throwaway shell folder: the pointer
// goes over a cut label, and the tooltip (StyledText) must get the label as text, never as markup.
// The linter cannot find the "qs" modules, so it takes every use of them for an unknown name:
// qmllint disable
ShellRoot {
    id: t

    // a USB stick's label is part of its mount path
    readonly property string hostile: "/run/media/u/<img src=\"http://example.org/x\"> & <b>STICK</b> with a long name"

    QtObject {
        id: tip
        function show(item, text, warn) {
            const ok = text === "/run/media/u/&lt;img src=\"http://example.org/x\"&gt; &amp; &lt;b&gt;STICK&lt;/b&gt; with a long name";
            console.log("LABELTEST " + (ok ? "PASS" : "FAIL " + text));
            Qt.callLater(Qt.quit);
        }
        function hide(item) {
        }
    }

    FloatingWindow {
        implicitWidth: 400
        implicitHeight: 100

        FieldLabel {
            id: label
            width: 180
            height: 20
            text: t.hostile
            tooltip: tip
        }

        TestEvent {
            id: pointer
        }
    }

    Component.onCompleted: Qt.callLater(() => {
        pointer.mouseMove(label, 5, 10, -1, Qt.NoButton, Qt.NoModifier);
        pointer.mouseMove(label, 20, 10, -1, Qt.NoButton, Qt.NoModifier);
    })
}
