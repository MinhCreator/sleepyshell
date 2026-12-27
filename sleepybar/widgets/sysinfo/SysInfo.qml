import QtQuick
import QtQuick.Layouts
import qs
import qs.components
import qs.services
import qs.sleepybar.components

// CPU and memory percentages (services/SysUsage.qml reads them; ironbar sys_info replacement).
// With hoverPanel on, hovering them opens a detail panel (SysInfoPanel) under the island. Off:
// the readout sits beside the clock and the opened centre island shows that panel
// (no hover action); `qs -c sleepyshell ipc call sleepybar toggle sysinfo` still opens it.
RowLayout {
    id: root
    required property var bar
    property bool hoverPanel: false
    spacing: Theme.gap
    // fill the island row's height, so the hover area is the whole button band and not just the text
    Layout.fillHeight: true

    // read only while these figures show (centreSysinfo)
    SysUsageWatch {
        active: root.visible
    }

    // each figure keeps the width of "100%", so the island does not jitter when a digit comes or goes
    // (the glyph has its own fixed cell, so only the figure is measured)
    TextMetrics {
        id: widest
        font.family: Theme.font
        font.pixelSize: Theme.barFontSize
        text: "100%"
    }

    // figure first, then the glyph
    Row {
        spacing: 4
        Layout.preferredWidth: Math.ceil(widest.width) + spacing + Math.max(Theme.iconCell, Theme.barIconSize + 4)

        Text {
            width: Math.ceil(widest.width)
            anchors.verticalCenter: parent.verticalCenter
            horizontalAlignment: Text.AlignRight
            text: SysUsage.cpu + "%" // qmllint disable unqualified
            font.family: Theme.font
            font.pixelSize: Theme.barFontSize
            color: Theme.fg
        }

        Glyph {
            cp: 0xF035B // nf-md-memory (draws a processor chip)
            anchors.verticalCenter: parent.verticalCenter
            anchors.verticalCenterOffset: Theme.iconNudge
            font.pixelSize: Theme.barIconSize
        }
    }

    Row {
        spacing: 4
        Layout.preferredWidth: Math.ceil(widest.width) + spacing + Math.max(Theme.iconCell, Theme.barIconSize + 4)

        Text {
            width: Math.ceil(widest.width)
            anchors.verticalCenter: parent.verticalCenter
            horizontalAlignment: Text.AlignRight
            text: SysUsage.mem + "%" // qmllint disable unqualified
            font.family: Theme.font
            font.pixelSize: Theme.barFontSize
            color: Theme.fg
        }

        Glyph {
            cp: 0xF061A // nf-md-chip (draws a memory stick)
            anchors.verticalCenter: parent.verticalCenter
            anchors.verticalCenterOffset: Theme.iconNudge
            font.pixelSize: Theme.barIconSize
        }
    }

    // Hover opens the panel; leaving both the figures and the panel closes it after a moment, so
    // the pointer can cross the gap between the island and the panel. (The panel sits below the
    // bar, so it never opens under the pointer.)
    HoverHandler {
        id: figuresHover
        onHoveredChanged: {
            if (hovered) {
                leaveTimer.stop();
                if (root.hoverPanel)
                    pop.open = true;
            } else {
                leaveTimer.restart();
            }
        }
    }

    Timer {
        id: leaveTimer
        interval: 350
        onTriggered: {
            if (!figuresHover.hovered && !pop.hovered)
                pop.open = false;
        }
    }

    Connections {
        target: pop

        function onHoveredChanged() {
            if (pop.hovered)
                leaveTimer.stop();
            else
                leaveTimer.restart();
        }
    }

    IslandDropdown {
        id: pop
        // without the hover panel it is opened by name only, and then closes on a click outside
        // or when the pointer leaves it
        hover: root.hoverPanel
        name: "sysinfo"
        fixedWidth: 300
        anchorItem: root
        bar: root.bar

        SysInfoPanel {
            active: pop.open
        }
    }
}
