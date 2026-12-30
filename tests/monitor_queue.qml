import QtQuick
import Quickshell
import Quickshell.Io
import qs.services

// The harness of tests/monitor_queue.py, which copies it as shell.qml into a throwaway shell folder with a stand-in for
// ddc.py: two monitors, A on bus 7 and B on bus 8. A is moved as a user would; B gives no answer once it is read.
// The linter cannot find the "qs" modules, so it takes every use of them for an unknown name:
// qmllint disable
ShellRoot {
    id: t
    property bool moved: false
    property bool asked: false
    property bool movedB: false

    function check(ok, what) {
        if (!ok)
            console.log("QUEUETEST FAIL " + what);
    }

    // the first readings of A are on their way: what is set now is newer than all of them
    function moveEarly() {
        Brightness.setDdc("A", 30);
        MonitorCtl.setValue("A", 0x12, 77);
        t.moved = true;
        MonitorCtl.setValue("A", 0x60, 15);
    }

    function look() {
        if (!t.moved && MonitorCtl.mon("A")?.state === "ok") {
            t.moved = true;
            Qt.callLater(moveEarly);
        }
        if (t.moved && MonitorCtl.val("A", 0x12))
            check(MonitorCtl.val("A", 0x12).current >= 77, "an old reading replaced the contrast: " + MonitorCtl.val("A", 0x12).current);
        // waits behind B's readings, which all fail
        if (!t.movedB && MonitorCtl.mon("B")?.state === "ok") {
            t.movedB = true;
            Qt.callLater(() => MonitorCtl.setValue("B", 0x12, 40));
        }
        if (!t.asked && MonitorCtl.mon("B")?.state === "off") {
            t.asked = true;
            Qt.callLater(Brightness.readDdc);
        }
    }

    // while the monitor takes the contrast 77. The baselines are what the monitor had, the levels what the user set
    function drag() {
        check(Brightness.ddcLevel("A") === 30, "an old reading replaced the brightness: " + Brightness.ddcLevel("A"));
        check(MonitorCtl.base("A", 0x12)?.current === 50 && MonitorCtl.base("A", 0x10)?.current === 50, "the revert arrows go back to the first reading");
        // factory reset, colour reset, power: the monitor offers them, the shell never sends them
        for (const code of [0x04, 0x05, 0x08, 0xD6])
            check(MonitorCtl.setValue("A", code, 1) === false, "the control " + code + " was taken");
        check(MonitorCtl.setValue("A", 0x60, 99) === false, "an input that the monitor does not list was taken");
        if (typeof MonitorQueue !== "undefined")
            for (const code of [0x04, 0x05, 0x08, 0xD6])
                MonitorQueue.add({ kind: "set", bus: 7, code: code, value: 1 });
        for (let v = 78; v <= 90; v++) {
            MonitorCtl.setValue("A", 0x12, v);
            Brightness.setDdc("A", v);
        }
        // the last one: B is answered after it
        MonitorCtl.setValue("A", 0x60, 17);
    }

    function end() {
        if (t.asked && Brightness.ddc.find(m => m.output === "B")?.error === "The monitor does not answer") {
            console.log("QUEUETEST END");
            Qt.quit();
        }
    }

    Connections {
        target: MonitorCtl
        function onMonsChanged() {
            t.look();
        }
        function onValsChanged() {
            t.look();
        }
    }
    Connections {
        target: Brightness
        function onDdcChanged() {
            Qt.callLater(t.end);
        }
    }
    // the stand-in holds the contrast 77 until the drag is over
    Process {
        running: true
        command: ["sh", "-c", "until grep -qs 'start set 7 0x12 77' \"$QUEUETEST_LOG\"; do sleep 0.02; done"]
        onExited: {
            t.drag();
            Quickshell.execDetached(["sh", "-c", "echo dragged >> \"$QUEUETEST_LOG\""]);
        }
    }
    Component.onCompleted: MonitorCtl.active = true
}
