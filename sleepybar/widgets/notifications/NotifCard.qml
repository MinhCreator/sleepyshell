import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Widgets
import qs
import qs.components
import qs.services

// One notification, used by the dropdown and by the toasts. The whole card activates it (the
// app's "default" action, then dismiss); other actions are buttons, the x dismisses.
Item {
    id: root
    required property var notif
    // critical, or from an app on the urgent list (Notifs.isUrgent): as the Urgent look setting says, a
    // red edge, a red-tinted card (reads apart at a glance) and an "Urgent" chip (says why in words)
    readonly property bool urgent: Notifs.isUrgent(notif)
    readonly property bool urgentTinted: urgent && Notifs.urgentStyle.tint > 0
    readonly property bool urgentChip: urgent && Notifs.urgentStyle.chip
    // the pointer anywhere on the card, its buttons included: over the close or an action button
    // the card's own MouseArea lost the hover and a toast timed out under the pointer
    property int buttonHovers: 0
    readonly property bool hovered: mouse.containsMouse || closeButton.hovered || buttonHovers > 0
    // notif can turn null a moment before the card goes (a dismissed notification is deleted first)
    // the local icons this notification can show, best first (Notifs.iconUrls): an image that fails
    // to load gives way to the app's icon, and with none left the bell shows
    readonly property var iconSources: Notifs.iconUrls(notif)
    property int iconTry: 0
    // by content: the list is rebuilt whenever any image is answered
    readonly property string iconList: JSON.stringify(iconSources)
    onIconListChanged: iconTry = 0
    readonly property string iconSource: iconSources[iconTry] ?? ""
    // a screenshot the notification names (Notifs.screenshotPath), shown large under the text;
    // a click copies it, the buttons open it or its folder
    readonly property string shotPath: Notifs.screenshotPath(notif)
    readonly property string previewPath: Settings.shotPreview ? shotPath : ""
    // the checked copy (ImageGate): null while checked, "" when there is none to show
    readonly property var previewCopy: previewPath !== "" ? ImageGate.url(Notifs.fileUrl(previewPath)) : "" // qmllint disable unqualified
    // a drawing is no screenshot: the check allows it as much work as an icon may take, and as large as a preview
    // that takes Qt half a minute. The copy is named by what the file is, not by what the sender called it
    readonly property var previewSource: /\.svgz?$/.test(previewCopy ?? "") ? "" : previewCopy
    // "Copied to clipboard" for a moment after a click on a screenshot, then the card goes
    property bool copied: false
    // a card with repeats offers to mute its program (Notifs.canMute: not for urgent or unnamed ones)
    readonly property bool offerMute: Notifs.countOf(notif) > 1 && Notifs.canMute(notif) // qmllint disable unqualified
    readonly property var extraActions: Notifs.buttonsOf(notif) // qmllint disable unqualified
    // the hover lean in degrees: 4 in the dropdown, less on the toasts (NotifPopups)
    property real tiltMax: 4
    signal activated()

    // Clear all: the dropdown names the next card (Notifs.swipeOne) and it slides out to the right,
    // then is dismissed, and the cards below slide up. -1 on the toasts, which do not take part.
    property int swipeIndex: -1
    // the list this card is a delegate of (null on the toasts); read here, on the card: inside the
    // Connections below `ListView.view` is the Connections object's own attached view, always null
    readonly property var listView: ListView.view

    Connections {
        target: Notifs
        enabled: root.swipeIndex >= 0
        function onSwipeOne(n) {
            if (n !== root.notif || swipe.running)
                return;
            // only once it is in view: a card still below the fold would slide out unseen; the
            // dropdown tries again on its next beat, after the cards above have moved it up
            const v = root.listView;
            if (!v || root.y - v.contentY > v.height - 10)
                return;
            Notifs.takeSwipe(n.id);
            // one scrolled out above the view (the list moved during the clear) goes at once, as the
            // dropdown drops those at the start: swiped there it slid out unseen
            if (root.y + root.height <= v.contentY + 4) {
                Notifs.dismissSwiped(n); // qmllint disable unqualified
                return;
            }
            swipe.start();
        }
    }

    SequentialAnimation {
        id: swipe
        ParallelAnimation {
            NumberAnimation {
                target: root
                property: "x"
                to: root.width + 40
                duration: 200
                easing.type: Easing.InCubic
            }
            NumberAnimation {
                target: root
                property: "opacity"
                to: 0
                duration: 200
            }
        }
        ScriptAction {
            script: Notifs.dismissSwiped(root.notif) // qmllint disable unqualified
        }
    }

    implicitHeight: col.implicitHeight + 20
    property real radius: Theme.radiusMd
    // the card's fill; the toasts override it (NotifPopups)
    property color color: hovered ? Theme.hoverBg : Theme.tileBg
    // above its neighbours while lifted, so the shadow is not covered
    z: surface.z

    // Only the background lifts (scaling the whole card left its
    // text and icons blurry on hover); the content leans with it (Lift's carry) at scale 1. The holder keeps the lifted
    // surface (z 1) from covering it. The urgent edge is a shape and goes with the background.
    Item {
        anchors.fill: parent

        Rectangle {
            id: surface
            anchors.fill: parent
            radius: root.radius
            color: root.urgentTinted ? Qt.tint(root.color, Qt.alpha(Theme.urgent, Notifs.urgentStyle.tint / 100)) : root.color

            // leans toward the pointer's edge like the other big cards; Settings' Card
            // hover picks tilt or a plain lift for all of them
            Lift {
                radius: root.radius
                tilt: true
                // 4 degrees, not 10: on a wide card the full lean read as too strong
                tiltMax: root.tiltMax
                carry: [colLean]
                pointer: mouse
                // the close and action buttons take the hover from `mouse`: the card keeps leaning over them,
                // toward where the pointer last was on the card
                level: root.hovered ? 1 : 0
            }

            // the urgent edge
            Rectangle {
                visible: root.urgent && Notifs.urgentStyle.edge > 0
                width: Notifs.urgentStyle.edge
                height: parent.height - 2 * root.radius
                y: root.radius
                radius: width / 2
                color: Theme.urgent
            }
        }
    }

    // the card's own click area sits below the buttons, so they take their clicks first
    MouseArea {
        id: mouse
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: {
            const shot = root.shotPath !== "" && Deps.has("wl-copy");
            Notifs.activate(root.notif);
            if (!shot) {
                root.activated();
                return;
            }
            root.copied = true;
            copiedTimer.restart();
        }
    }

    Timer {
        id: copiedTimer
        interval: 900
        onTriggered: {
            if (!root.notif?.resident)
                Notifs.dismiss(root.notif); // qmllint disable unqualified
            root.activated();
        }
    }

    LeanBox {
        id: colLean
        RowLayout {
            id: col
            x: 12
            y: 10
            width: root.width - 24
            spacing: 10

            Item {
                Layout.alignment: Qt.AlignTop
                Layout.preferredWidth: 40
                Layout.preferredHeight: 40

                IconImage {
                    anchors.fill: parent
                    visible: root.iconSource !== ""
                    asynchronous: root.iconSource.startsWith("file:")
                    // a file waits for asynchronous: when the gate's answer changed the source first, the file was
                    // decoded on the thread that draws, and a slow one froze the Bar
                    source: asynchronous === root.iconSource.startsWith("file:") ? root.iconSource : ""
                    onStatusChanged: if (status === Image.Error) root.iconTry++
                }

                Glyph {
                    anchors.centerIn: parent
                    // null: the image is still being checked
                    visible: root.iconSource === "" && root.iconSources[root.iconTry] !== null
                    cp: 0xF009A
                    color: Theme.fgMuted
                }
            }

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 6

                    Text {
                        Layout.fillWidth: true
                        text: Notifs.titleOf(root.notif)
                        // the summary is app text like the body: a web page's notification title
                        // with <img src=...> would otherwise render as rich text (review 4)
                        textFormat: Text.PlainText
                        font.family: Theme.font
                        // summary 17, app and age 14, body 16 at the default 13
                        font.pixelSize: Theme.fontSize + 4
                        font.bold: true
                        color: Theme.fg
                        elide: Text.ElideRight
                        maximumLineCount: 1
                    }

                    BarButton {
                        id: closeButton
                        objectName: "close"
                        glyph: 0xF0156
                        glued: false
                        hpad: 4
                        implicitHeight: 22
                        fg: Theme.fgMuted
                        hoverFg: Theme.fg
                        onClicked: Notifs.dismiss(root.notif) // qmllint disable unqualified
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8

                    Rectangle {
                        objectName: "urgentChip"
                        visible: root.urgentChip
                        implicitWidth: chipRow.implicitWidth + 12
                        implicitHeight: chipRow.implicitHeight + 2
                        radius: height / 2
                        color: Theme.urgent

                        Row {
                            id: chipRow
                            anchors.centerIn: parent
                            spacing: 4

                            Glyph {
                                cp: 0xF009E
                                color: Theme.urgentFg
                                font.pixelSize: Theme.fontSize + 1
                                width: implicitWidth
                            }

                            Text {
                                anchors.verticalCenter: parent.verticalCenter
                                text: "Urgent"
                                font.family: Theme.font
                                font.pixelSize: Theme.fontSize
                                font.weight: Font.Medium
                                color: Theme.urgentFg
                            }
                        }
                    }

                    Text {
                        objectName: "sender"
                        Layout.fillWidth: true
                        text: [Notifs.countLabel(root.notif), Notifs.ago(root.notif)].filter(t => t !== "").join("  ·  ")
                        textFormat: Text.PlainText
                        font.family: Theme.font
                        font.pixelSize: Theme.fontSize + 1
                        color: Theme.fgMuted
                        elide: Text.ElideRight
                        maximumLineCount: 1
                    }
                }

                Text {
                    Layout.fillWidth: true
                    visible: text !== ""
                    text: Notifs.bodyOf(root.notif) // qmllint disable unqualified
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap
                    maximumLineCount: 3
                    elide: Text.ElideRight
                    font.family: Theme.font
                    font.pixelSize: Theme.fontSize + 3
                    color: Theme.fg
                }

                // decoded once, at the widest a card's text column gets, so a 4K screenshot costs no more than a
                // thumbnail. Following the card's width it was decoded twice (at a guess before the card had
                // its width, then again), and while it reloaded the card lost the picture's height and grew
                // back, so a card placed below in that moment ended up under the picture.
                Image {
                    Layout.fillWidth: true
                    Layout.topMargin: 4
                    // the box is the full preview height from the start, the picture fitted inside when it is
                    // ready: a list places the cards below against a card's height when it is added, and a card
                    // that grew once its picture was decoded (a large screenshot takes a moment) had the next
                    // card under its picture
                    Layout.preferredHeight: root.previewSource !== "" && status !== Image.Error ? Settings.shotPreviewMax : 0
                    visible: root.previewSource !== "" && status !== Image.Error
                    source: root.previewSource ?? ""
                    sourceSize.width: 400
                    // a narrow picture would be decoded at any height: twice the tallest preview, for a screen at 200%
                    sourceSize.height: 720
                    // drawn smaller than decoded in the dropdown: averaged, not skipped
                    mipmap: true
                    // never paints past its own box onto the next card
                    clip: true
                    fillMode: Image.PreserveAspectFit
                    horizontalAlignment: Image.AlignLeft
                    // smooth edges under the card's hover tilt (Lift): without it they stair-stepped
                    antialiasing: true
                    asynchronous: true
                    cache: false
                }

                Text {
                    visible: root.copied
                    text: "Copied to clipboard"
                    font.family: Theme.font
                    font.pixelSize: Theme.fontSize + 1
                    color: Theme.primary
                }

                Flow {
                    Layout.fillWidth: true
                    Layout.topMargin: 4
                    visible: root.extraActions.length > 0 || root.shotPath !== "" || root.offerMute
                    spacing: 6

                    // a screenshot's own actions: the click copies, these open
                    Repeater {
                        model: root.shotPath !== "" ? [["Open", 0xF03CC], ["Show in folder", 0xF0770]] : []

                        BarButton {
                            onHoveredChanged: root.buttonHovers += hovered ? 1 : -1
                            Component.onDestruction: if (hovered)
                                root.buttonHovers -= 1
                            required property var modelData
                            text: modelData[0]
                            glyph: modelData[1]
                            glued: false
                            hpad: 10
                            bg: Theme.tileBg
                            onClicked: {
                                if (modelData[0] === "Open")
                                    Notifs.openImage(root.notif);
                                else
                                    Notifs.revealFile(root.shotPath);
                                if (!root.notif?.resident)
                                    Notifs.dismiss(root.notif); // qmllint disable unqualified
                            }
                        }
                    }

                    Repeater {
                        model: root.extraActions

                        BarButton {
                            onHoveredChanged: root.buttonHovers += hovered ? 1 : -1
                            // a hovered button destroyed by a rebuild must give its count back
                            Component.onDestruction: if (hovered)
                                root.buttonHovers -= 1
                            required property var modelData
                            text: Notifs.actionLabel(modelData) // qmllint disable unqualified
                            glued: false
                            hpad: 10
                            bg: Theme.tileBg
                            // invoking closes a non-resident notification by itself; a dismiss on top logged a warning
                            onClicked: modelData.invoke()
                        }
                    }

                    Repeater {
                        model: root.offerMute ? 1 : 0

                        BarButton {
                            objectName: "mute"
                            onHoveredChanged: root.buttonHovers += hovered ? 1 : -1 // qmllint disable unqualified
                            Component.onDestruction: if (hovered) // qmllint disable unqualified
                                root.buttonHovers -= 1
                            text: "Mute " + Notifs.programName(root.notif) + " for " + Notifs.muteMinutes + " min" // qmllint disable unqualified
                            glyph: 0xF009B
                            glued: false
                            hpad: 10
                            bg: Theme.tileBg // qmllint disable unqualified
                            onClicked: Notifs.mute(root.notif) // qmllint disable unqualified
                        }
                    }
                }
            }
        }
    }
}
