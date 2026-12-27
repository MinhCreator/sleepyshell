import QtQuick
import qs
import qs.components

// A stand-in for a physical keyboard that has stopped working, until it is replaced: ext-session-lock hides
// every other client's surface, so a separate on-screen keyboard cannot show over the lock. Each key edits the
// shared password text (Sleepylock.qml's currentText) the way typing does, so the PAM check and every screen's
// copy of the field work unchanged. US layout: a digit row, letters with a one-shot Shift, and a page with every
// other printable ASCII sign.
Rectangle {
    id: kb
    required property var context
    property bool shifted: false
    property bool symbols: false

    readonly property int keyW: 52
    readonly property int keyH: 48
    readonly property int pad: Theme.panelPad
    // the widest page has 11 keys a row; the size stays the same on both pages
    readonly property int columns: 11

    readonly property var digits: ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0"]
    readonly property var letterRows: [["q", "w", "e", "r", "t", "y", "u", "i", "o", "p"], ["a", "s", "d", "f", "g", "h", "j", "k", "l"],
        ["z", "x", "c", "v", "b", "n", "m"]]
    readonly property var symbolRows: [["!", "@", "#", "$", "%", "^", "&", "*", "(", ")", "-"], ["_", "=", "+", "[", "]", "{", "}", "\\", "|", ";", ":"],
        ["'", "\"", ",", ".", "/", "?", "`", "~", "<", ">"]]
    readonly property var rows: symbols ? symbolRows : letterRows

    implicitWidth: columns * keyW + (columns - 1) * Theme.gap + 2 * pad
    implicitHeight: 5 * keyH + 4 * Theme.gap + 2 * pad
    radius: Theme.radiusXl
    color: Theme.popupBg

    // keys do nothing while PAM checks, as the field is read-only then
    function press(name) {
        if (context.unlockInProgress)
            return;
        if (name === "shift")
            shifted = !shifted;
        else if (name === "symbols") {
            symbols = !symbols;
            shifted = false;
        } else if (name === "backspace")
            context.currentText = context.currentText.slice(0, -1);
        else if (name === "enter")
            context.tryUnlock();
        else {
            context.currentText += shifted ? name.toUpperCase() : name;
            shifted = false;
        }
    }

    // keeps clicks between the keys from reaching the lock face under the keyboard
    MouseArea {
        anchors.fill: parent
    }

    component Key: Item {
        id: key
        property string name
        property string label: kb.shifted ? name.toUpperCase() : name
        property int cp: 0
        property real units: 1
        property bool on: false

        objectName: "osk-key-" + name
        width: units * kb.keyW + (Math.ceil(units) - 1) * Theme.gap
        height: kb.keyH

        Rectangle {
            id: face
            anchors.fill: parent
            radius: Theme.radiusSm
            color: key.on ? Theme.accent : Theme.tileBg

            // a snap, no easing or shadow: each frame redraws the whole lock screen, and eased lifts on every
            // key the pointer crossed kept it redrawing at the full frame rate
            Lift {
                radius: face.radius
                eased: false
                shadow: false
            }
        }

        Text {
            anchors.centerIn: parent
            z: face.z   // the Lift raises the face while hovered
            textFormat: Text.PlainText
            text: key.cp ? String.fromCodePoint(key.cp) : key.label
            font.family: key.cp ? Theme.iconFont : Theme.font
            font.pixelSize: Theme.fontSize + 4
            color: key.on ? Theme.accentFg : Theme.fg
        }

        MouseArea {
            anchors.fill: parent
            cursorShape: Qt.PointingHandCursor
            onClicked: kb.press(key.name)
        }
    }

    Column {
        anchors.centerIn: parent
        spacing: Theme.gap

        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: Theme.gap
            Repeater {
                model: kb.digits
                Key {
                    required property string modelData
                    name: modelData
                    label: modelData
                }
            }
        }

        Repeater {
            model: kb.rows

            Row {
                id: line
                required property var modelData
                required property int index
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: Theme.gap

                Key {
                    visible: !kb.symbols && line.index === 2
                    name: "shift"
                    cp: 0xF0636
                    units: 1.5
                    on: kb.shifted
                }

                Repeater {
                    model: line.modelData
                    Key {
                        required property string modelData
                        name: modelData
                        label: kb.symbols ? modelData : (kb.shifted ? modelData.toUpperCase() : modelData)
                    }
                }
            }
        }

        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: Theme.gap

            Key {
                name: "symbols"
                label: kb.symbols ? "abc" : "?123"
                units: 2
            }
            Key {
                name: " "
                objectName: "osk-key-space"
                label: "space"
                units: 5
            }
            Key {
                name: "backspace"
                cp: 0xF006E
                units: 2
            }
            Key {
                name: "enter"
                cp: 0xF0311
                units: 2
                on: kb.context.currentText !== ""
            }
        }
    }
}
