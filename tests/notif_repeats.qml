import QtQuick
import Quickshell
import Quickshell.Io
import qs.services
import qs.sleepybar.widgets.notifications

// The harness of tests/notif_repeats.py, which copies it as shell.qml into a throwaway shell folder: the real
// Notifs and card, sent to over the runner's own bus. Every step waits for the sender to have its answer; the
// runner holds the only timeout and judges the line.
// The linter cannot find the "qs" modules, so it takes every use of them for an unknown name:
// qmllint disable
ShellRoot {
    id: t

    property var failures: []
    property var run: null
    property int restarts: 0
    property string lastId: ""
    property bool sweeping: false

    function check(ok, what) {
        if (!ok)
            failures.push(what);
    }
    function finish() {
        console.log("NOTIFTEST " + (failures.length ? "FAIL " + failures.join("; ") : "PASS"));
        Qt.quit();
    }
    // one step: a command, whose end resumes the steps
    function call(command) {
        caller.command = command;
        caller.running = true;
        return true;
    }
    function send(app, summary, body, o) {
        o = o ?? {};
        const hints = [];
        if (o.entry)
            hints.push("'desktop-entry': <'" + o.entry + "'>");
        if (o.critical)
            hints.push("'urgency': <byte 2>");
        if (o.pixel !== undefined)
            hints.push("'image-data': <(1, 1, 3, false, 8, 3, @ay [" + o.pixel + ", 0, 0])>");
        return call(["gdbus", "call", "--session", "--dest", "org.freedesktop.Notifications", "--object-path",
            "/org/freedesktop/Notifications", "--method", "org.freedesktop.Notifications.Notify", app,
            String(o.replaces ?? 0), "", summary, body, o.actions ?? "@as []", "@a{sv} {" + hints.join(", ") + "}", "0"]);
    }
    function next() {
        try {
            if (run.next().done)
                finish();
        } catch (e) {
            failures.push("error: " + e);
            finish();
        }
    }
    // the first item under `item` with this objectName
    function find(item, name) {
        if (item.objectName === name)
            return item;
        for (const c of item.children) {
            const hit = find(c, name);
            if (hit)
                return hit;
        }
        return null;
    }

    // a Clear all ends by itself, on the bell's beat
    Connections {
        target: Notifs
        enabled: t.sweeping
        function onClearingChanged() {
            if (!Notifs.clearing) {
                t.sweeping = false;
                Qt.callLater(t.next);
            }
        }
    }

    Process {
        id: caller
        stdout: StdioCollector {
            onStreamFinished: t.lastId = (/uint32 (\d+)/.exec(text) ?? ["", ""])[1]
        }
        onExited: code => {
            t.check(code === 0, "a command failed: " + caller.command.join(" "));
            Qt.callLater(t.next);
        }
    }

    Connections {
        target: Notifs
        function onReplaced(n) {
            t.restarts++;
        }
    }

    FloatingWindow {
        // the bell, whose Dropdown holds the list. Made only for its own steps: its Clear all runs by itself
        Loader {
            id: bell
            active: false
            sourceComponent: Notifications {
                bar: ({ dropHidden: () => {} })
            }
        }

        Loader {
            id: card
            property var notif: null
            active: false
            sourceComponent: NotifCard {
                width: 420
                notif: card.notif
            }
        }
    }

    function* steps() {
        yield call(["gdbus", "wait", "--session", "--timeout", "30", "org.freedesktop.Notifications"]);

        // ---- the same three times over ----
        yield send("KeePassXC", "Secret read", "Entry A was used");
        yield send("KeePassXC", "Secret read", "Entry A was used");
        check(Notifs.popups.length === 1, "two of the same: " + Notifs.popups.length + " toasts");
        check(restarts === 1, "the first repeat did not start the toast's time again: " + restarts);
        yield send("KeePassXC", "Secret read", "Entry A was used");
        check(Notifs.popups.length === 1, "three of the same: " + Notifs.popups.length + " toasts");
        check(restarts === 1, "a later repeat started the time again: " + restarts);
        check(Notifs.count === 3 && Notifs.groupedList.length === 1, "list: " + Notifs.count + "/" + Notifs.groupedList.length);
        check(Notifs.countOf(Notifs.popups[0]) === 3, "count on the toast");
        check(Notifs.newestOf(Notifs.popups[0]) === Notifs.list[0], "the card does not show the newest");

        // ---- another text, and another program with the same text ----
        yield send("KeePassXC", "Secret read", "Entry B was used");
        check(Notifs.popups.length === 2 && Notifs.groupedList.length === 2, "different texts merged");
        yield send("Other", "Secret read", "Entry A was used");
        check(Notifs.popups.length === 3 && Notifs.groupedList.length === 3, "two programs merged");
        // the name of one, but another desktop entry: not the same program
        yield send("KeePassXC", "Secret read", "Entry A was used", { entry: "faker" });
        check(Notifs.groupedList.length === 4, "a faked name joined a group");

        // ---- the card, and its close button ----
        card.notif = Notifs.groupedList[3];
        card.active = true;
        const sender = find(card.item, "sender").text;
        check(sender.startsWith("KeePassXC ×3"), "no count next to the name: " + sender);
        find(card.item, "close").clicked(null);
        card.active = false;
        check(Notifs.count === 3 && Notifs.groupedList.length === 3, "close left repeats: " + Notifs.count);
        check(Notifs.popups.length === 3, "close left the toast: " + Notifs.popups.length);

        // ---- replaces_id ----
        yield send("Copy", "Copying", "10 %");
        const id = lastId;
        const before = Notifs.count;
        yield send("Copy", "Copying", "20 %", { replaces: id });
        check(Notifs.count === before && Notifs.countOf(Notifs.list[0]) === 1, "a replaced one counts as a repeat");
        check(Notifs.popups.filter(p => p.appName === "Copy").length === 1, "a replaced one got a second toast");
        // replaced into the text of another one: they are repeats now
        yield send("Copy", "Copying", "30 %");
        yield send("Copy", "Copying", "30 %", { replaces: id });
        check(Notifs.popups.filter(p => p.appName === "Copy").length === 1, "replaced into a repeat: two toasts");
        check(Notifs.countOf(Notifs.list[0]) === 2, "replaced into a repeat: no count");
        Notifs.dismiss(Notifs.list[0]);

        // ---- the notification of a toast goes, its repeats stay: the toast passes on ----
        Notifs.clearAll();
        yield send("Chat", "Ann", "hello");
        yield send("Chat", "Ann", "hello");
        Notifs.popups[0].dismiss();
        check(Notifs.popups.length === 1 && Notifs.count === 1, "the toast went with its first notification");

        // ---- a click takes the newest, and the repeats go with it ----
        yield send("Chat", "Ann", "hello", { actions: "['default', 'Open']" });
        yield send("Chat", "Ann", "hello", { actions: "['default', 'Open']" });
        const newest = Notifs.newestOf(Notifs.popups[0]);
        check(newest.actions.length === 1, "the click does not get the newest one's action");
        Notifs.activate(newest);
        check(Notifs.count === 0 && Notifs.popups.length === 0, "after a click " + Notifs.count + " left");

        // ---- Clear all takes a card's repeats, not one that came after the click ----
        yield send("Chat", "Ann", "hello");
        yield send("Chat", "Ann", "hello");
        Notifs.startClear();
        yield send("Chat", "Ann", "hello");
        Notifs.dismissSwiped(Notifs.groupedList[0]);
        check(Notifs.count === 1 && !Notifs.clearing, "Clear all left " + Notifs.count);

        // ---- mute, on a clock of the test's own ----
        Notifs.clearAll();
        let now = 1000000;
        Notifs.clock = () => now;
        yield send("Spam", "Ping", "again");
        card.notif = Notifs.groupedList[0];
        card.active = true;
        check(find(card.item, "mute") === null, "one Notification alone offers a mute");
        yield send("Spam", "Ping", "again");
        card.notif = Notifs.groupedList[0];
        check(find(card.item, "mute")?.text === "Mute Spam for 10 min", "no mute button on repeats");
        find(card.item, "mute").clicked(null);
        card.active = false;
        check(Notifs.mutedList.length === 1 && Notifs.mutedList[0].until === now + 600000, "not muted for 10 min");
        check(Notifs.popups.length === 0, "the muted program's toast stayed");
        yield send("Spam", "Ping", "again");
        yield send("Spam", "News", "another text");
        check(Notifs.popups.length === 0, "a muted program made a toast");
        check(Notifs.count === 4, "a muted program's are not listed: " + Notifs.count);
        yield send("Calm", "Ping", "again");
        check(Notifs.popups.length === 1, "another program is muted too");
        yield send("Spam", "Fire", "critical", { critical: true });
        yield send("Spam", "Fire", "critical", { critical: true });
        check(Notifs.popups.length === 2, "a critical one of a muted program made no toast");
        check(!Notifs.canMute(Notifs.list[0]), "a critical one offers a mute");

        now += 599999;
        yield send("Spam", "Late", "still muted");
        check(Notifs.popups.length === 2, "the mute ended early");
        now += 1;
        yield send("Spam", "Later", "not muted");
        check(Notifs.popups.length === 3, "the mute did not end after 10 minutes");
        Notifs.pruneMutes();
        check(Notifs.mutedList.length === 0, "an ended mute is still listed");

        // ended early by hand
        Notifs.mute(Notifs.list[0]);
        Notifs.unmute(Notifs.mutedList[0].program);
        yield send("Spam", "Back", "unmuted");
        check(Notifs.popups.some(p => p.summary === "Back"), "unmute did not end the mute");

        // ---- two requests that each wait for an answer are two cards ----
        Notifs.clearAll();
        const approve = "['default', 'Open', 'approve', 'Approve', 'deny', 'Deny']";
        yield send("Agent", "Approve?", "Run the command", { actions: approve });
        yield send("Agent", "Approve?", "Run the command", { actions: approve });
        check(Notifs.groupedList.length === 2 && Notifs.popups.length === 2, "two requests are one card: " + Notifs.popups.length + " toasts");
        Notifs.list[0].actions[1].invoke();
        check(Notifs.count === 1, "answering one dismissed the other");

        // ---- pictures sent as data differ, though the text is the same ----
        Notifs.clearAll();
        yield send("Cam", "Motion", "Front door", { pixel: 10 });
        yield send("Cam", "Motion", "Front door", { pixel: 200 });
        check(Notifs.groupedList.length === 2 && Notifs.popups.length === 2, "two pictures are one card: " + Notifs.popups.length + " toasts");

        // ---- a long name leaves the count on the card ----
        Notifs.clearAll();
        yield send("A".repeat(300), "long", "x");
        yield send("A".repeat(300), "long", "x");
        card.notif = Notifs.groupedList[0];
        card.active = true;
        const long = find(card.item, "sender").text;
        check(long.startsWith("A".repeat(40) + " ×2"), "a long name pushes the count away: " + long);
        card.active = false;

        // ---- a flood: each key is built once, and again only when its notification changes ----
        Notifs.clearAll();
        const built = Notifs.built.keys;
        yield send("Flood", "f", "one", { critical: true });
        yield send("Flood", "f", "one", { critical: true });
        yield send("Flood", "f", "one", { critical: true });
        const again = lastId;
        for (let i = 0; i < 20; i++) {
            Notifs.countOf(Notifs.list[0]);
            Notifs.sameGroup(Notifs.list[1], Notifs.list[2]);
        }
        check(Notifs.countOf(Notifs.list[0]) === 3, "the flood is not one card");
        check(Notifs.built.keys - built === 3, "keys built for 3: " + (Notifs.built.keys - built));
        yield send("Flood", "f", "two", { critical: true, replaces: again });
        check(Notifs.groupedList.length === 2 && Notifs.countOf(Notifs.list[0]) + Notifs.countOf(Notifs.list[2]) === 3,
              "an update kept its old key: " + Notifs.groupedList.length);

        // ---- a name of spaces is no name ----
        Notifs.clearAll();
        yield send("   ", "blank", "x");
        check(!Notifs.canMute(Notifs.list[0]), "a sender of spaces can be muted: '" + Notifs.programName(Notifs.list[0]) + "'");
        yield send(" \u200b ", "blank", "y", { entry: "org.example.quiet" });
        check(Notifs.programName(Notifs.list[0]) === "org.example.quiet", "muted as '" + Notifs.programName(Notifs.list[0]) + "'");

        // ---- the Dropdown's list groups the same way ----
        Notifs.clearAll();
        yield send("Chat", "Ann", "hello");
        yield send("Chat", "Ann", "hello");
        bell.active = true;
        check(bell.item.listOrder.length === 1, "the list shows " + bell.item.listOrder.length + " cards for one group");
        // its Clear all takes the whole group at once (the list is closed)
        Notifs.startClear();
        check(Notifs.count === 0, "Clear all left " + Notifs.count);
        bell.active = false;
        // a repeat that comes after the click, before the group's turn: it stays, the older ones go
        yield send("Chat", "Ann", "hello");
        yield send("Chat", "Ann", "hello");
        Notifs.startClear();
        yield send("Chat", "Ann", "hello");
        bell.active = true;
        while (Notifs.clearing) {
            sweeping = true;
            yield true;
        }
        check(Notifs.count === 1 && bell.item.listOrder.length === 1, "Clear all left " + Notifs.count + " of 1");
    }

    Component.onCompleted: {
        // made here, so that the server is on the bus before the first step waits for it
        check(Notifs.count === 0, "not empty at the start");
        run = steps();
        next();
    }
}
