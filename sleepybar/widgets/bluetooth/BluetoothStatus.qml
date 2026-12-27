import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Bluetooth
import qs
import qs.components
import qs.services
import qs.sleepybar.components
import "BtGlyph.js" as BtGlyph
import "../../../services/NotifText.js" as NotifText

// Bluetooth status on the right island: shown only while the adapter is on, with the number of
// connected devices before the glyph when there are any.
// Left click opens bluetui in the terminal: it does the pairing and the device work, since the shell has
// no Bluetooth panel of its own here. Right click opens a short menu: the paired devices to connect or
// disconnect, Bluetooth settings (bluetui) and switching Bluetooth off. Switching it on stays a
// control-centre tile, because the icon is hidden while Bluetooth is off.
BarButton {
    id: root
    required property var bar
    readonly property var adapter: Bluetooth.defaultAdapter
    readonly property bool on: adapter?.enabled ?? false
    readonly property int connected: adapter ? adapter.devices.values.filter(d => d.connected).length : 0
    // the menu's devices: paired ones with a name, connected first; capped so the menu cannot outgrow the screen
    readonly property int maxRows: 6
    readonly property var paired: on ? adapter.devices.values.filter(d => d.paired && d.name && d.name !== "").sort((a, b) => (b.connected - a.connected) || a.name.localeCompare(b.name)) : []
    readonly property bool hasManager: Deps.has("bluetui")

    // read by the Loader in Sleepyright.qml, which hides itself (and frees the space) while this is false
    readonly property bool shown: on
    // the island hides the icon while Bluetooth is off; a menu left open would hang from nothing
    onShownChanged: if (!shown)
        menu.open = false

    text: connected > 0 ? String(connected) : ""
    // the figure keeps the bar's text colour, the glyph is coloured by the state: drawn here, not by `glyph`
    iconItem: btGlyph
    inset: true
    bg: menu.open ? Theme.hoverBg : "transparent"
    onClicked: button => {
        if (button === Qt.RightButton)
            menu.toggle();
        // without bluetui the left click opens the menu, whose greyed row says what is missing
        else if (button === Qt.LeftButton && root.hasManager)
            root.openManager();
        else if (button === Qt.LeftButton)
            menu.open = true;
    }

    function openManager() {
        DefaultApps.runInTerminal(["bluetui"], {
            cls: "bluetui",
            title: "Bluetooth"
        });
    }

    function stateText(d) {
        // the device names itself: one line, and no characters that turn the text around
        const name = NotifText.name(d.name);
        if (d.state === BluetoothDeviceState.Connecting)
            return "Connecting to " + name + "…";
        if (d.state === BluetoothDeviceState.Disconnecting)
            return "Disconnecting " + name + "…";
        return (d.connected ? "Disconnect " : "Connect ") + name;
    }

    Component {
        id: btGlyph
        Glyph {
            // connected / on
            cp: root.connected > 0 ? 0xF00B1 : 0xF00AF
            font.pixelSize: root.glyphSize
            color: root.connected > 0 ? Theme.primary : Theme.fgMuted
        }
    }

    IslandDropdown {
        id: menu
        name: "bluetooth"
        fixedWidth: 260
        pad: 6
        anchorItem: root
        bar: root.bar

        Text {
            visible: root.paired.length === 0
            Layout.margins: 8
            text: "No paired devices"
            font.family: Theme.font
            font.pixelSize: Theme.fontSize
            color: Theme.fgMuted
        }

        Repeater {
            // ScriptModel diffs by object: a device that connects moves up instead of the rows being rebuilt
            model: ScriptModel {
                values: root.paired.slice(0, root.maxRows)
            }

            MenuItem {
                required property var modelData
                objectName: "btMenuDevice"
                icon: BtGlyph.of(modelData)
                // a connected device keeps the chosen colour, so the state shows before the label is read
                selected: modelData.connected
                label: root.stateText(modelData)
                onClicked: {
                    menu.open = false;
                    if (modelData.connected)
                        modelData.disconnect();
                    else
                        modelData.connect();
                }
            }
        }

        Text {
            visible: root.paired.length > root.maxRows
            Layout.margins: 8
            text: "+" + (root.paired.length - root.maxRows) + " more in Bluetooth settings"
            font.family: Theme.font
            font.pixelSize: Theme.fontSize
            color: Theme.fgMuted
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.margins: 4
            implicitHeight: 1
            color: Theme.containerHighest
        }

        MenuItem {
            objectName: "btMenuSettings"
            icon: 0xF00B3
            label: "Bluetooth settings"
            requires: ["bluetui"]
            onClicked: {
                menu.open = false;
                root.openManager();
            }
        }

        MenuItem {
            objectName: "btMenuOff"
            icon: 0xF00B2
            label: "Turn Bluetooth off"
            onClicked: {
                menu.open = false;
                if (root.adapter)
                    root.adapter.enabled = false;
            }
        }
    }
}
