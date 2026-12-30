import QtQuick
import Quickshell
import qs.services
import qs.sleepybar.widgets.notifications
import qs.sleepybar.widgets.tray

// The harness of tests/image_gate.py, which copies it as shell.qml into a throwaway shell folder. One case a run
// (GATETEST_CASE): a card, a toast or the tray is given a file another program could name, and once it has
// settled the harness says what it shows. A load that blocks never gets there, and the runner times out.
// The linter cannot find the "qs" modules, so it takes every use of them for an unknown name:
// qmllint disable
ShellRoot {
    id: t

    readonly property string dir: Quickshell.env("GATETEST_DIR")
    readonly property string name: Quickshell.env("GATETEST_CASE")
    property Item subject: null
    property bool done: false
    // files that were ready without having been loading: decoded on the thread that draws
    property var blocking: []
    // files that are decoded as large as their sender likes
    property var unbounded: []

    FloatingWindow {
        implicitWidth: 500
        implicitHeight: 500

        Item {
            id: host
            anchors.fill: parent
        }
    }

    component Note: QtObject {
        property int id: 1
        property string appName: "test"
        property string desktopEntry: ""
        property string summary: "s"
        property string body: ""
        property string image: ""
        property string appIcon: ""
        property var hints: ({})
        property var actions: []
        property int urgency: 1
        property bool resident: false
        property bool lastGeneration: false
    }

    Component {
        id: card
        NotifCard {
            width: 400
        }
    }
    Component {
        id: toast
        CompactToast {
            width: 400
        }
    }
    Component {
        id: tray
        Tray {
            bar: null
            property string icon: ""
            readonly property var shownSource: shownIcon(icon)
            onShownSourceChanged: t.look()

            Image {
                objectName: "shown"
                source: parent.shownSource ?? ""
                sourceSize.width: 40
                onStatusChanged: t.look()
            }
        }
    }
    Component {
        id: note
        Note {}
    }

    function images(item, out) {
        if (item instanceof Image && String(item.source) !== "")
            out.push(item);
        for (const c of item.children)
            images(c, out);
        return out;
    }

    // from the start, before the answer of the gate is in
    function watch(item) {
        if (item instanceof Image) {
            let loading = "";
            const see = () => {
                const source = String(item.source);
                if (source.startsWith("file:") && !(item.sourceSize.width > 0 && item.sourceSize.height > 0))
                    t.unbounded.push(source);
                if (item.status === Image.Loading)
                    loading = source;
                else if (source.startsWith("file:") && item.status !== Image.Null && loading !== source)
                    t.blocking.push(source);
            };
            item.statusChanged.connect(see);
            see();
        }
        for (const c of item.children)
            watch(c);
    }

    // settled: no answer outstanding and no image still loading
    function look() {
        Qt.callLater(report);
    }
    function report() {
        const s = t.subject;
        if (t.done || !s)
            return;
        if (s.iconSources !== undefined && s.iconSources.indexOf(null) >= 0)
            return;
        if (s.shownSource === null || s.previewSource === null)
            return;
        const found = images(s, []);
        for (const i of found) {
            i.statusChanged.connect(look);
            if (i.status === Image.Loading)
                return;
        }
        t.done = true;
        const ready = found.filter(i => i.status === Image.Ready).map(i => String(i.source));
        console.log("GATETEST " + JSON.stringify(ready) + (t.unbounded.length ? "UNBOUNDED" : "") + (t.blocking.length ? "BLOCKED" : ""));
        Qt.quit();
    }

    Component.onCompleted: {
        const file = f => "file://" + t.dir + "/" + f;
        const make = (comp, props) => {
            const n = note.createObject(t, props);
            t.subject = comp.createObject(host, { notif: n });
            t.watch(t.subject);
            t.subject.iconSourcesChanged.connect(t.look);
        };
        const inTray = icon => {
            t.subject = tray.createObject(host, { icon: icon });
        };
        switch (t.name) {
        // a path too long to be one, then more paths than are remembered
        case "many":
            if (ImageGate.url(file("a".repeat(20000))) !== "")
                return;
            ImageGate.answersChanged.connect(() => {
                if (ImageGate.waiting.size === 0 && Object.keys(ImageGate.answers).length <= 500) {
                    console.log("GATETEST []");
                    Qt.quit();
                }
            });
            for (let i = 0; i < 600; i++)
                ImageGate.url(file("no-" + i));
            return;
        case "card-fifo": make(card, { image: file("fifo.png") }); break;
        case "toast-fifo": make(toast, { appIcon: t.dir + "/fifo.png" }); break;
        case "card-svg": make(card, { appIcon: t.dir + "/ref.svg" }); break;
        case "card-traversal": make(card, { appIcon: "../../../../../../../../../.." + t.dir + "/fifo" }); break;
        case "card-preview": make(card, { appName: "hyprshot", image: file("fifo.png") }); break;
        case "card-good": make(card, { appName: "hyprshot", image: file("good%20%23.png") }); break;
        // a drawing named like a screenshot: the icon, but no large preview
        case "card-drawing-good": make(card, { appName: "hyprshot", image: file("drawing.png") }); break;
        case "toast-good": make(toast, { appIcon: t.dir + "/good #.png" }); break;
        case "tray-fifo": inTray("image://icon/fifo.png?path=" + t.dir); break;
        case "tray-file": inTray(file("fifo.png")); break;
        case "tray-good": inTray("image://icon/good #.png?path=" + t.dir); break;
        }
        look();
    }
}
