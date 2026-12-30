import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Widgets
import qs
import qs.components
import qs.services

// A toast without room for a full card (NotifPopups): one line, or a pill with only the icon and the title when the
// lines are full too. One that arrived while a toast was hovered starts like this, so the hovered card does not move.
// A click opens it like a full card.
Rectangle {
    id: row
    required property var notif
    property bool pill: false
    readonly property bool hovered: mouse.containsMouse
    readonly property bool urgent: Notifs.isUrgent(notif)
    // the local icons this notification can show, best first, like NotifCard: an image that fails to
    // load gives way to the app's icon, and with none left the bell shows
    readonly property var iconSources: Notifs.iconUrls(notif)
    property int iconTry: 0
    // by content: the list is rebuilt whenever any image is answered
    readonly property string iconList: JSON.stringify(iconSources)
    onIconListChanged: iconTry = 0
    readonly property string iconSource: iconSources[iconTry] ?? ""
    implicitHeight: pill ? 30 : 34
    radius: pill ? height / 2 : Theme.radiusMd
    // tinted like an urgent card when the Urgent look tints them (NotifCard)
    color: Qt.tint(Qt.tint(Theme.popupBg, urgent && Notifs.urgentStyle.tint > 0 ? Qt.alpha(Theme.urgent, Notifs.urgentStyle.tint / 100) : "transparent"), hovered ? Theme.hoverBg : "transparent")
    border.width: urgent ? 1 : 0
    border.color: Theme.urgent

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 10
        anchors.rightMargin: 10
        spacing: 8

        Item {
            Layout.preferredWidth: 18
            Layout.preferredHeight: 18

            IconImage {
                anchors.fill: parent
                visible: row.iconSource !== ""
                asynchronous: row.iconSource.startsWith("file:")
                // a file waits for asynchronous: when the gate's answer changed the source first, the file was
                // decoded on the thread that draws, and a slow one froze the Bar
                source: asynchronous === row.iconSource.startsWith("file:") ? row.iconSource : ""
                onStatusChanged: if (status === Image.Error) row.iconTry++
            }

            Glyph {
                anchors.centerIn: parent
                // null: the image is still being checked
                visible: row.iconSource === "" && row.iconSources[row.iconTry] !== null
                cp: 0xF009A
                color: Theme.fgMuted
            }
        }

        Text {
            Layout.fillWidth: true
            text: Notifs.titleOf(row.notif)
            textFormat: Text.PlainText   // app text, never markup (review 4)
            elide: Text.ElideRight
            maximumLineCount: 1
            font.family: Theme.font
            font.pixelSize: Theme.fontSize + (row.pill ? 0 : 1)
            font.weight: Font.Medium
            color: Theme.fg
        }

        Text {
            visible: !row.pill
            text: Notifs.countLabel(row.notif)
            textFormat: Text.PlainText
            // in the middle: the count at the end stays
            elide: Text.ElideMiddle
            maximumLineCount: 1
            Layout.maximumWidth: 120
            font.family: Theme.font
            font.pixelSize: Theme.fontSize - 1
            color: Theme.fgMuted
        }
    }

    MouseArea {
        id: mouse
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: {
            Notifs.activate(row.notif);
            Notifs.unpop(row.notif);
        }
    }
}
