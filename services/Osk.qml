pragma Singleton
import Quickshell
import Quickshell.Io

// Sends the on-screen keyboard's key presses (sleepybar/popups/keyboard/OskPanel.qml) to the focused window through
// wtype, over the compositor's virtual keyboard: the panel never takes keyboard focus, so the window typed into keeps
// it. One wtype call per press, queued so fast presses arrive in order. The arguments are an array, never a shell line.
Singleton {
    id: root

    property var queue: []
    // the keyboard is open or closed for the whole desktop; the focused monitor's panel shows it
    property bool shown: false

    // text: one printable character typed as is; key: an XKB key name (Return, BackSpace, Left, …).
    // mods: held for this one press, from ctrl, alt, logo, shift.
    function text(ch, mods) {
        // wtype reads an argument that starts with "-" as an option, and a lone space as nothing to type
        if (ch === "-")
            return root.key("minus", mods);
        if (ch === " ")
            return root.key("space", mods);
        root.send([ch], mods);
    }
    function key(name, mods) {
        root.send(["-k", name], mods);
    }
    // a key held and let go as two presses (push-to-talk on Menu): -P presses it, -p lets it go
    function hold(name, down) {
        root.send([down ? "-P" : "-p", name], []);
    }

    function send(args, mods) {
        const m = mods ?? [];
        const down = m.reduce((a, x) => a.concat(["-M", x]), []);
        const up = m.reduce((a, x) => a.concat(["-m", x]), []);
        // a wtype that hangs holds the queue; past this many waiting presses new ones are dropped, not stored forever
        if (root.queue.length >= 64)
            return;
        root.queue.push(["wtype"].concat(down, args, up));
        if (!proc.running)
            root.next();
    }

    function next() {
        if (root.queue.length === 0)
            return;
        proc.command = root.queue.shift();
        proc.running = true;
    }

    Process {
        id: proc
        // on running, not exited: a wtype that fails to start may send no exit, and the queue must still move on
        onRunningChanged: if (!running)
            root.next()
    }
}
