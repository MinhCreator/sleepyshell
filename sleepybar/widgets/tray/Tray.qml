import QtQuick
import QtQuick.Effects
import QtQuick.Layouts
import Quickshell
import Quickshell.Widgets
import Quickshell.Services.SystemTray
import qs
import qs.components
import qs.services
import "../../../services/LocalImage.js" as LocalImage

// StatusNotifier tray. Quickshell registers org.kde.StatusNotifierWatcher itself,
// so the gdbus wait in autostart.lua keeps working. Left: activate, middle: secondary,
// right: the item's menu, drawn themed by TrayMenu. An icon that cannot be shown locally (a URL, a
// theme icon that does not exist, a file that fails to load) draws the generic app glyph instead of
// Quickshell's checkerboard; nothing is ever fetched (iconSource).
RowLayout {
    id: root
    required property var bar
    spacing: 4
    // `shown` is what the right island's Loader follows (Sleepybar.qml), so an empty tray takes no slot
    readonly property var items: SystemTray.items.values
    readonly property bool shown: items.length > 0
    visible: shown

    Repeater {
        // one program can register any number, and a thousand made the Bar 28,000 px wide
        model: ScriptModel {
            values: root.items.slice(0, 30)
        }

        MouseArea {
            id: item
            required property SystemTrayItem modelData
            // matched by id: Voxtype's item is registered again when its language is changed (it restarts), so the
            // delegate is rebuilt with a new item and only the id stays the same
            readonly property bool isVoxtype: modelData.id === "voxtype"
            // no local icon, or one that failed to load: the glyph shows in its place
            // null while a file icon is checked (ImageGate): neither icon nor glyph for that moment
            readonly property var iconChecked: root.shownIcon(modelData.icon)
            readonly property string iconSrc: iconChecked ?? ""
            readonly property bool iconMissing: iconChecked === "" || trayImg.status === Image.Error
            // the language badge sits on the icon's bottom right corner: the item is wider by what the badge adds, and
            // the icon moves left by half of that, so the two are centred together
            readonly property bool badged: isVoxtype && Settings.trayVoxtypeLang && VoxtypeLang.language !== ""
            readonly property int badgeRoom: badged ? 8 : 0
            implicitWidth: 24 + badgeRoom
            implicitHeight: Theme.buttonHeight
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton

            onClicked: m => {
                if (m.button === Qt.LeftButton && !modelData.onlyMenu)
                    modelData.activate();
                else if (m.button === Qt.MiddleButton)
                    modelData.secondaryActivate();
                else if (modelData.hasMenu || menu.extra.length > 0)
                    menu.toggle();
            }
            onWheel: w => {
                if (w.angleDelta.y !== 0)
                    modelData.scroll(w.angleDelta.y, false);
            }

            // above its neighbours while lifted, so the shadow is not covered
            z: surface.z

            // same inset geometry as the right island's BarButtons; only the highlight lifts, the
            // icon stays at scale 1 so it stays sharp; the holder keeps the
            // lifted highlight (z 1) under the icon
            Item {
                anchors.fill: parent

            Item {
                id: surface
                anchors.fill: parent

                Lift {
                    pointer: item
                    level: item.containsMouse ? 1 : 0
                    shape: trayHl
                    radius: trayHl.radius
                }

                Highlight {
                    id: trayHl
                    anchors.fill: parent
                    anchors.topMargin: Theme.insetPad
                    glued: false
                    radius: Theme.insetRadius
                    color: item.containsMouse ? Theme.hoverBg : "transparent"
                }
            }
            }

            IconImage {
                id: trayImg
                objectName: "trayIcon"
                anchors.centerIn: parent
                anchors.horizontalCenterOffset: -item.badgeRoom / 2
                anchors.verticalCenterOffset: Theme.insetPad / 2
                implicitSize: Theme.barIconSize
                asynchronous: true
                source: item.iconSrc
                // a plain tint, nothing about recording: the OSD already shows that. With the tint on, the icon is only
                // the shape (layer, hidden) for the flat colour below.
                layer.enabled: item.isVoxtype && Settings.trayVoxtypeTint
                visible: !layer.enabled && !item.iconMissing
            }

            // the generic app glyph (as in the settings window's app pickers) where no icon can show
            Glyph {
                objectName: "trayGlyph"
                anchors.centerIn: parent
                anchors.verticalCenterOffset: Theme.insetPad / 2
                visible: item.iconMissing
                cp: 0xF08C6
            }

            // Theme.fg through the icon's outline: a colorization keeps the icon's own brightness, which left a grey
            // icon grey; this is the exact colour of the other tray and bar icons
            MultiEffect {
                anchors.fill: trayImg
                visible: trayImg.layer.enabled && !item.iconMissing
                source: tintFill
                maskEnabled: true
                maskSource: trayImg
                // a mask is all or nothing by default, which fills the icon's soft edges and turns thin lines into a
                // blob; this spread keeps the icon's own transparency
                maskThresholdMin: 0.5
                maskSpreadAtMin: 1.0
            }
            Rectangle {
                id: tintFill
                visible: false
                layer.enabled: true
                width: trayImg.width
                height: trayImg.height
                color: Theme.fg
            }

            // the language, from Voxtype's config (VoxtypeLang): its tray item carries no overlay icon
            Rectangle {
                objectName: "voxtypeBadge"
                visible: item.badged
                // from the icon's middle outwards, so it covers one corner and the icon stays readable
                anchors.left: trayImg.horizontalCenter
                anchors.leftMargin: 2
                anchors.top: trayImg.verticalCenter
                anchors.topMargin: 1
                // sized to the letters' ink, not the text line (which adds room for descenders the capitals never
                // use): one pixel of fill between the letters and the outline
                width: badgeInk.tightBoundingRect.width + 2 * (border.width + 1)
                height: badgeInk.tightBoundingRect.height + 2 * (border.width + 1)
                radius: Theme.radiusXs
                color: Theme.fg
                // dark against the light icon behind the pill, so the pill reads as its own shape
                border.width: 1
                border.color: Theme.surface

                TextMetrics {
                    id: badgeInk
                    font: badgeText.font
                    text: badgeText.text
                }

                Text {
                    id: badgeText
                    objectName: "voxtypeBadgeText"
                    // the ink's top-left corner (relative to the baseline) goes to the inner corner of the pill
                    x: parent.border.width + 1 - badgeInk.tightBoundingRect.x
                    y: parent.border.width + 1 - badgeText.baselineOffset - badgeInk.tightBoundingRect.y
                    textFormat: Text.PlainText
                    text: VoxtypeLang.language.toUpperCase()
                    font.family: Theme.font
                    // the dropdown text size minus a step: it stays legible at the smallest setting, where half the icon would not
                    font.pixelSize: Theme.fontSize - 3
                    font.weight: Font.Medium
                    color: Theme.surface
                }
            }

            TrayMenu {
                id: menu
                objectName: "trayMenu"
                hideLabels: item.isVoxtype ? ["Language", "Cancel"] : []
                handle: item.modelData.menu
                anchorItem: item
                bar: root.bar
                // Voxtype's own menu has no language entries; these show the language and pick the other one, whether or
                // not the badge is on (the badge switch is only the pill). Without the switch script, or while the language
                // cannot be read, there are none: a row that does nothing must not look live.
                extra: item.isVoxtype && VoxtypeLang.hasScript && VoxtypeLang.language !== "" ? [
                    { text: "English (EN)", code: "en", checked: VoxtypeLang.language === "en", enabled: VoxtypeLang.canPick("en") },
                    { text: "Serbian (SR)", code: "sr", checked: VoxtypeLang.language === "sr", enabled: VoxtypeLang.canPick("sr") }
                ] : []
                onExtraPicked: i => VoxtypeLang.pick(extra[i].code)
            }
        }
    }

    // what the tray's image loads: a file only as its checked copy
    function shownIcon(icon) {
        return ImageGate.url(root.iconSource(icon)); // qmllint disable unqualified
    }

    // A tray icon as a local source only (LocalImage.js), else "" (the glyph shows). Quickshell gives
    // "image://icon/<name>", "image://icon/<name>?path=<dir>" (the app's own icon folder) or its pixmap
    // provider. A bare name is the theme icon only when the theme has it, a path or file: URL loads as a
    // file, and anything else (a web address) never loads: the same rules as Notifs.localIcon, kept here
    // so the tray does not start the notification server. For a folder the theme icon wins, else the
    // file in that folder when the folder is an absolute path.
    function iconSource(icon) {
        const s = String(icon ?? "");
        if (!s.includes("?path=")) {
            if (!s.startsWith("image://icon/"))
                return LocalImage.only(s);
            const name = s.slice("image://icon/".length);
            if (name.startsWith("/"))
                return LocalImage.fileUrl(name);
            if (name.startsWith("file:"))
                return LocalImage.fromFileUrl(name);
            // no slash: "../.." walks out of the icon theme (Notifs.localIcon)
            if (name === "" || name.includes(":") || name.includes("?") || name.includes("/"))
                return "";
            return Quickshell.iconPath(name, true);
        }
        const [name, path] = s.split("?path=");
        const file = name.slice(name.lastIndexOf("/") + 1);
        // no folder is longer than PATH_MAX, and the pattern takes the square of a long run of slashes
        return Quickshell.iconPath(file, true) || (path.length > 4096 ? "" : LocalImage.fileUrl(path.replace(/\/+$/, "") + "/" + file));
    }
}
