import QtQuick
import Quickshell
import Quickshell.Io
import qs.services

// The bar's end of the settings window's socket (Settings.socketPath), instantiated once in
// shell.qml. The window is its own Quickshell instance (sleepysettings.qml, run as
// `qs -p ~/.config/quickshell/sleepyshell/sleepysettings.qml`), so the bar never loads the settings files and a
// change to them reloads the window alone. Registered with Popouts as "settings", so the control centre's
// Settings entry and the launcher's entry (the main ways in) flip `open`, as does `qs -c sleepyshell ipc call
// bar toggle settings` (one route among them, for scripts); `open` launches the window or asks it to close.
// Lines of JSON over the socket, one message each:
//   window to bar   {type: "preview", previewing: bool, pending: {key: value}}   the staged values
//                   {type: "commit", values: {key: value}}   Apply: the bar writes sleepysettings.toml
//                   {type: "toggle", name: "..."}   open or close a dropdown (the wallpaper picker)
//                   {type: "chime"}   the Play button of the urgent sound: the bar plays it with the staged
//                                     values, through its own connection to the audio server
//   bar to window   Each commit gets one answer, `committed` or `refused`, on the connection it came from. The newest
//                   window also hears of the bar's own commits (the bell's do-not-disturb switch).
//                   {type: "committed", keys: [...]}   the written keys are on disk
//                   {type: "refused", keys: [...], key: "...", why: "unknown"|"kind"|"write"|"damaged"}   none of these
//                                     keys was written: a commit with a key the bar does not know or a value of the
//                                     wrong kind, or (key "") a file the bar could not write ("write") or left alone
//                                     because it does not parse ("damaged"). A window that does not know one of these
//                                     reasons says the bar refused the settings sent; one that predates the message
//                                     ignores it (no answer).
//                   {type: "close"}   toggle while the window is up: it closes (asking about unapplied changes first)
//                   {type: "show"}    toggle while it is up but hidden: it shows again
//                   {type: "tab", name: "power"}   open this tab (the battery widget); sent after "show"
//                   {type: "power", lidControl: "shell"|"logind"|"unbound"|""}   who handles the lid switch (sent on connect and on change)
QtObject {
    id: root
    readonly property string name: "settings"
    readonly property var bar: null   // no anchor bar; Popouts.toggle falls back to this one
    // what Popouts.toggle flips: true while the window shows or is starting. It follows what the
    // window reports (its preview messages say whether it is visible), so a close request the
    // user cancels at the unapplied-changes dialog leaves it true and the next toggle asks again.
    property bool open: false
    // the connected window's socket, null without one; the newest when there are more
    property var client: null
    // the socket the values on show came from (its last preview message): they go when that window goes
    property var previewer: null
    readonly property bool connected: client !== null
    property bool settling: false
    // closed again while the window was still starting: it is sent a close when it connects
    property bool cancelled: false

    Component.onCompleted: {
        Popouts.register(name, root);
        sayRefused();
    }
    Component.onDestruction: Popouts.unregister(name, root)

    // the socket stays closed (Settings.socketRefused): say so once, so a window that never links is explained.
    // A refusal by name is known at start, one by the folder itself only when its check ends
    function sayRefused() {
        if (Settings.socketRefused)
            console.warn("settings: no live link to the settings window: XDG_RUNTIME_DIR is unset, relative, under /tmp, /var/tmp or /dev/shm, or not a folder of this user alone (mode 0700), so other users could reach the socket");
    }

    onOpenChanged: {
        if (settling)
            return;
        if (open) {
            cancelled = false;
            if (client)
                send({ type: "show" });
            else
                launch();
        } else if (client) {
            // asked to close; open again until the window says it is hidden
            send({ type: "close" });
            settle(true);
        } else if (launchWait.running) {
            // toggled off before the window connected: the launch cannot be recalled, so close
            // it once it is up, and forget the tab it was to open on
            cancelled = true;
            wantTab = "";
        }
    }

    // open the window on a tab: asks a running window to switch (after showing it), or launches it
    // and sends the tab once it has connected
    property string wantTab: ""

    function openTab(name) {
        if (client) {
            send({ type: "show" });
            send({ type: "tab", name: name });
            settle(true);
        } else {
            wantTab = name;
            open = true;
        }
    }

    // set `open` as a fact, not a request
    function settle(v) {
        settling = true;
        open = v;
        settling = false;
    }

    // -n: a second launch while the window is starting does nothing; its connection tells the
    // bar when it is up
    function launch() {
        Quickshell.execDetached(["qs", "-n", "-p", Quickshell.shellDir + "/sleepysettings.qml"]);
        launchWait.restart();
    }

    function send(msg, to = client) {
        if (!to)
            return;
        to.write(JSON.stringify(msg) + "\n");
        to.flush();
    }

    // `from`: the socket the line came from
    function receive(line, from = client) {
        let m;
        try {
            m = JSON.parse(line);
        } catch (e) {
            console.warn("settings: unreadable message from the window:", line);
            return;
        }
        if (m === null || typeof m !== "object") {
            console.warn("settings: unreadable message from the window:", line);
            return;
        }
        switch (m.type) {
        case "preview":
            {
                // a value of the wrong kind would reach the bar's sizes as NaN and collapse it
                const v = Settings.validate(m.pending ?? ({}));
                if (!v.ok) {
                    console.warn("settings: preview refused, bad key:", v.key || "(not an object)");
                    return;
                }
                previewer = from;
                Settings.pending = v.values;
                Settings.previewing = !!m.previewing;
                // the window previews exactly while it shows
                settle(!!m.previewing);
                break;
            }
        case "commit":
            {
                const v = Settings.validate(m.values ?? ({}));
                if (!v.ok) {
                    console.warn("settings: commit refused, bad key:", v.key || "(not an object)");
                    // answered, so the window stops waiting for a save that will not come
                    const keys = m.values !== null && typeof m.values === "object" && !Array.isArray(m.values) ? Object.keys(m.values) : [];
                    send({ type: "refused", keys: keys, key: v.key, why: v.why }, from);
                    return;
                }
                Settings.commitValues(v.values, { socket: from });
                break;
            }
        case "toggle":
            Popouts.toggle(m.name);
            break;
        case "chime":
            Chime.play();
            break;
        default:
            console.warn("settings: unknown message from the window:", line);
        }
    }

    // a window went away: when its values were on show, the bar shows the stored ones again
    function left(from) {
        if (previewer === from) {
            previewer = null;
            Settings.previewing = false;
            Settings.pending = {};
        }
        if (client === from) {
            client = null;
            wantTab = "";
            settle(false);
        }
    }

    // a launched window that never connects (it failed to start) is not open
    readonly property Timer launchWait: Timer {
        interval: 8000
        onTriggered: if (!root.client) {
            root.wantTab = "";
            root.cancelled = false;
            root.settle(false);
        }
    }

    // Opened a moment after start, not at once: on a hot reload the new server replaced the socket
    // file, then the old generation's server was destroyed and removed that same path, leaving the
    // new one listening on a deleted file, so the settings window could not connect after any reload
    // By the time this fires the old server is gone. The path itself is known once Settings has resolved the
    // shell folder and checked the runtime folder.
    property bool waited: false
    readonly property Timer openLater: Timer {
        interval: 600
        running: true
        onTriggered: root.waited = true
    }

    readonly property SocketServer server: SocketServer {
        active: root.waited && Settings.socketPath !== ""
        path: Settings.socketPath
        handler: Socket {
            id: sock
            parser: SplitParser {
                onRead: data => root.receive(data, sock)
            }
            onConnectionStateChanged: {
                if (connected) {
                    root.client = sock;
                    root.send({ type: "power", lidControl: Battery.lidControl });
                    if (root.cancelled) {
                        root.cancelled = false;
                        root.wantTab = "";
                        root.send({ type: "close" });
                        root.settle(false);
                        return;
                    }
                    root.settle(true);
                    if (root.wantTab !== "") {
                        root.send({ type: "tab", name: root.wantTab });
                        root.wantTab = "";
                    }
                } else {
                    root.left(sock);
                }
            }
        }
    }

    readonly property Connections lid: Connections {
        target: Battery
        function onLidControlChanged() {
            root.send({ type: "power", lidControl: Battery.lidControl });
        }
    }

    // a commit is on disk or was not written (also the bell's do-not-disturb switch, which the window may ignore),
    // or the check of the runtime folder refused the socket
    readonly property Connections ack: Connections {
        target: Settings
        function onAnswered(keys, why, by) {
            // a window that has closed gets nothing, and neither does another one in its place
            const to = by ? by.socket : root.client;
            root.send(why === "" ? { type: "committed", keys: keys } : { type: "refused", keys: keys, key: "", why: why }, to);
        }
        function onSocketRefusedChanged() {
            root.sayRefused();
        }
    }
}
