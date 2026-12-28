import QtQuick
import Quickshell
import Quickshell.Io
import qs.services

// The harness of tests/settings_two_windows.py, which copies it as shell.qml into a throwaway shell folder: the
// bar's end of the settings socket (SettingsServer) with two windows connected, each a plain socket here.
// Each step waits until something is true and looks again at every signal; the runner holds the only timeout.
ShellRoot {
    id: t

    property int fails: 0
    property var wanted: null      // { what, test, then }: what the step is waiting for
    property var end1: null        // the bar's end of each window's connection
    property var end2: null

    function check(ok, what) {
        if (!ok)
            fails++;
        console.log("TWOWIN " + (ok ? "ok   " : "FAIL ") + what);
    }
    function until(what, test, then) {
        wanted = { what: what, test: test, then: then };
        Qt.callLater(look);
    }
    function look() {
        if (wanted === null || !wanted.test())
            return;
        const w = wanted;
        wanted = null;
        console.log("TWOWIN ok   " + w.what);
        w.then();
    }
    function commit(values) { return JSON.stringify({ type: "commit", values: values }); }
    function preview(values) { return JSON.stringify({ type: "preview", previewing: true, pending: values }); }
    // both windows have as many answers as listed: they are the listed ones
    function answers(what, a, b, then) {
        until(what + ": answered", () => one.got.length >= a.length && two.got.length >= b.length, () => {
            check(one.got.join() === a.join(), what + ": the first window got " + one.got.join());
            check(two.got.join() === b.join(), what + ": the second window got " + two.got.join());
            one.got = [];
            two.got = [];
            then();
        });
    }
    function connect2(then) {
        end2 = null;
        two.connected = true;
        until("the second window is connected", () => server.client !== null && server.client !== end1, () => {
            end2 = server.client;
            then();
        });
    }

    component Client: Socket {
        id: c
        property var got: []       // the answers to commits, as "type:keys"
        function say(line) {
            write(line + "\n");
            flush();
        }
        parser: SplitParser {
            onRead: data => {
                const m = JSON.parse(data);
                if (m.type === "committed" || m.type === "refused")
                    c.got = c.got.concat([m.type + ":" + m.keys.join("+")]);
            }
        }
    }
    Client {
        id: one
        path: server.server.path
        onGotChanged: Qt.callLater(t.look)
    }
    Client {
        id: two
        path: server.server.path
        onGotChanged: Qt.callLater(t.look)
    }

    SettingsServer {
        id: server
        onClientChanged: Qt.callLater(t.look)
        // the server can listen only once the shell has loaded, which is before its own start delay ends
        onWaitedChanged: t.start()
    }
    Connections {
        target: Settings // qmllint disable unqualified
        function onPendingChanged() { Qt.callLater(t.look); }
        function onPreviewingChanged() { Qt.callLater(t.look); }
        // a save for a window that has closed is answered to nobody: only this tells that it is done
        function onSaved() { Qt.callLater(t.look); }
    }

    function start() {
        // its own path: the real one is refused in a throwaway folder under /tmp (tests/socket_folder.py tests that)
        server.server.path = Quickshell.shellDir + "/s.sock";
        server.server.active = true;
        one.connected = true;
        until("the first window is connected", () => server.client !== null, () => {
            end1 = server.client;
            connect2(secondLeaves);
        });
    }
    function secondLeaves() {
        two.connected = false;
        until("the second window is gone", () => server.client === null, () => {
            one.say(commit({ barHeight: 39 }));
            answers("alone again", ["committed:barHeight"], [], () => connect2(together));
        });
    }
    // The commits go straight to the bar's end, so that all come before the first save is done
    function together() {
        server.receive(commit({ barHeight: 31 }), end1);
        server.receive(commit({ barHeight: 31 }), end2);
        answers("the same value", ["committed:barHeight"], ["committed:barHeight"], () => {
            server.receive(commit({ barHeight: 32 }), end1);
            server.receive(commit({ barFontSize: 15, barHeight: 33 }), end2);
            answers("other values", ["committed:barHeight"], ["committed:barFontSize+barHeight"], () => {
                server.receive(commit({ notASetting: 1 }), end1);
                server.receive(commit({ barHeight: 34 }), end2);
                answers("one refused", ["refused:notASetting"], ["committed:barHeight"], bell);
            });
        });
    }
    function bell() {
        Settings.commitValues({ dnd: true }); // qmllint disable unqualified
        server.receive(commit({ dnd: false }), end1);
        answers("the bell and a window", ["committed:dnd"], ["committed:dnd"], closesFirst);
    }
    function closesFirst() {
        server.receive(commit({ barHeight: 35 }), end1);
        server.receive(commit({ barFontSize: 16 }), end2);
        check(Settings.saving.length === 1, "the save of the second window is not done yet"); // qmllint disable unqualified
        end2.connected = false;
        check(server.client === null, "and the window has closed");
        // a second answer to the first window would come before this one
        until("saved without the window", () => Settings.saving.length === 0 && one.got.length > 0, () => { // qmllint disable unqualified
            one.say(commit({ barHeight: 36 }));
            answers("closed before its save was done", ["committed:barHeight", "committed:barHeight"], [], () => connect2(previews));
        });
    }
    function previews() {
        one.say(preview({ barHeight: 40 }));
        until("the first window's preview shows", () => Settings.live("barHeight") === 40, () => { // qmllint disable unqualified
            one.connected = false;
            until("it ends with that window, the second one is still there", () => !Settings.previewing && Settings.live("barHeight") === 36, () => { // qmllint disable unqualified
                check(server.client === end2, "the second window is still connected");
                two.say(preview({ barHeight: 24 }));
                until("the second window's preview shows", () => Settings.live("barHeight") === 24, () => { // qmllint disable unqualified
                    two.connected = false;
                    until("it ends with that window", () => !Settings.previewing && server.client === null, () => { // qmllint disable unqualified
                        check(Settings.live("barHeight") === 36, "the bar shows the stored value"); // qmllint disable unqualified
                        console.log("TWOWIN " + (fails === 0 ? "PASS" : "FAILED " + fails));
                        Qt.quit();
                    });
                });
            });
        });
    }
}
