import QtQuick
import Quickshell
import qs.services
import qs.sleepybar.components
import qs.sleepybar.widgets.notifications

// The harness of tests/notif_limits.py, which copies it as shell.qml into a throwaway shell folder: a card and a
// one-line toast for a notification of 200 lines and 100 actions must stay the size of a card and a toast. The same name in the row of a device and in the list of recording programs is
// one short line.
// The linter cannot find the "qs" modules, so it takes every use of them for an unknown name:
// qmllint disable
ShellRoot {
    id: t

    readonly property string lines: "line\n".repeat(200)
    readonly property var notif: ({
            id: 1, urgency: 2, appName: lines, desktopEntry: "", summary: lines, body: lines, image: "", appIcon: "",
            hints: ({}), resident: false,
            actions: Array.from({ length: 100 }, (_, i) => ({ identifier: "a" + i, text: lines }))
        })

    FloatingWindow {
        implicitWidth: 500
        implicitHeight: 800

        NotifCard {
            id: card
            width: 400
            notif: t.notif
        }
        CompactToast {
            id: toast
            y: 500
            width: 400
            notif: t.notif
        }
        DeviceRow {
            id: row
            y: 700
            width: 400
            title: t.lines
            sub: "level: \u202e" + t.lines
        }
    }

    function longest(item) {
        let n = item instanceof Text ? item.text.length : 0;
        for (const c of item.children)
            n = Math.max(n, longest(c));
        return n;
    }

    function tallest(item) {
        let h = item instanceof Text ? item.height : 0;
        for (const c of item.children)
            h = Math.max(h, tallest(c));
        return h;
    }

    Component.onCompleted: Qt.callLater(() => Qt.callLater(() => {
        const app = Privacy.appLabel({ name: "x", properties: { "application.name": "\u202e" + lines } });
        const names = longest(row) <= 100 && tallest(row) < 30 && app.length <= 100 && !/[\n\u202e]/.test(app);
        const ok = card.implicitHeight < 420 && tallest(toast) <= toast.implicitHeight && names;
        console.log("LIMITTEST " + (ok ? "PASS" : "FAIL") + " card " + card.implicitHeight + ", toast text " + tallest(toast) + ", names " + names);
        Qt.quit();
    }))
}
