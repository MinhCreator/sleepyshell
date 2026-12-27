import QtQuick
import QtQuick.Layouts
import qs
import qs.components
import qs.services
import qs.sleepybar.components

// The Updates Widget: what services/Updates.qml found, on the Bar only while there is something to update.
// Click: dropdown with the list; "Update now" starts the updater. Right click: re-check. A package row has a
// "changes" link to its Arch (official repository) or AUR page. Without the programs the check needs, the
// dropdown says what is missing.
BarButton {
    id: root
    required property var bar
    // the singleton of qs.services, which wins over this file's own name. A var, as the linter takes `Updates` for this file
    readonly property var service: Updates
    // only on the bar while there is something to update; the right island's
    // Loader follows `shown`, and the checks keep running while it is hidden
    readonly property bool shown: root.service.total > 0
    inset: true

    glyph: root.service.checking ? 0xF0453 : 0xF03D6
    text: root.service.total > 0 ? String(root.service.total) : ""
    // a lone glyph (nothing pending) would be a narrow sliver
    minWidth: Theme.buttonHeight
    // urgent tint when the last check failed, muted when nothing is pending
    fg: root.service.failed ? Theme.urgentFg : root.service.total > 0 ? Theme.fg : Theme.fgMuted
    bg: pop.open ? Theme.hoverBg : "transparent"
    onClicked: button => {
        if (button === Qt.RightButton)
            root.service.check();
        else
            pop.toggle();
    }

    // the service checks only while a Widget is there
    Component.onCompleted: root.service.users++
    Component.onDestruction: root.service.users--

    // The page of a package: the Arch package page for one from an official repository (core, extra, multilib),
    // the AUR page for an AUR one. A package from another repository (cachyos, chaotic-aur, ...) gets no link:
    // the Arch site does not know it. The name comes from outside, so a name pacman would not accept gives no link.
    function changesUrl(pkg) {
        if (!/^[A-Za-z0-9@_+][A-Za-z0-9@._+-]*$/.test(pkg.name))
            return "";
        if (pkg.where === "@aur")
            return "https://aur.archlinux.org/packages/" + pkg.name;
        const m = /^(core|extra|multilib)\/(x86_64|any)$/.exec(pkg.where);
        return m ? "https://archlinux.org/packages/" + m[1] + "/" + m[2] + "/" + pkg.name + "/" : "";
    }

    IslandDropdown {
        id: pop
        name: "updates"
        fixedWidth: 380
        anchorItem: root
        bar: root.bar

        RowLayout {
            Layout.fillWidth: true
            Layout.leftMargin: 8
            Layout.rightMargin: 4
            spacing: 8

            Text {
                Layout.fillWidth: true
                textFormat: Text.PlainText
                text: root.service.needsText !== "" ? root.service.needsText : root.service.checking ? "Checking…" : root.service.timedOut ? "Check timed out, try again later" : root.service.failed ? "Check failed" : root.service.total === 0 ? "System is up to date" : root.service.total + " updates  (" + root.service.repo + " repo, " + root.service.aur + " AUR)"
                font.family: Theme.font
                font.pixelSize: Theme.fontSize
                font.bold: true
                color: Theme.fg
            }

            BarButton {
                glyph: 0xF0453
                hpad: 6
                glued: false
                opacity: root.service.needsText === "" ? 1 : 0.5
                onClicked: root.service.check()
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.margins: 4
            implicitHeight: 1
            color: Theme.containerHighest
        }

        Repeater {
            model: root.service.packages.slice(0, 30)

            RowLayout {
                id: pkgRow
                required property var modelData
                readonly property string url: root.changesUrl(modelData)
                Layout.fillWidth: true
                Layout.leftMargin: 10
                Layout.rightMargin: 8
                spacing: 8

                Text {
                    textFormat: Text.PlainText   // a package name from pacman or paru, never markup
                    text: pkgRow.modelData.text
                    font.family: Theme.font
                    font.pixelSize: Theme.fontSize - 1
                    color: Theme.fg
                    elide: Text.ElideMiddle
                    Layout.fillWidth: true
                }

                Text {
                    objectName: "changesLink"
                    visible: pkgRow.url !== ""
                    textFormat: Text.PlainText
                    text: "changes"
                    font.family: Theme.font
                    font.pixelSize: Theme.fontSize - 2
                    font.underline: linkArea.containsMouse
                    color: linkArea.containsMouse ? Theme.fg : Theme.fgMuted

                    MouseArea {
                        id: linkArea
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: DefaultApps.openUrl(pkgRow.url)
                    }
                }
            }
        }

        Text {
            visible: root.service.packages.length > 30
            Layout.leftMargin: 10
            text: "… and " + (root.service.packages.length - 30) + " more"
            font.family: Theme.font
            font.pixelSize: Theme.fontSize - 1
            color: Theme.fgMuted
        }

        Rectangle {
            visible: root.service.total > 0
            Layout.fillWidth: true
            Layout.margins: 4
            implicitHeight: 1
            color: Theme.containerHighest
        }

        MenuItem {
            visible: root.service.total > 0
            icon: 0xF06B0
            label: "Update now"
            requires: root.service.requires
            onClicked: {
                pop.open = false;
                root.service.update();
            }
        }
    }
}
