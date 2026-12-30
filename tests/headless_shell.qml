pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io

// The harness of tests/headless_shell.py, which copies it as shell.qml into a throwaway shell folder. $PROBE is
// "reach": asks both buses for their id and prints what the Shell has of the session it was started from. "hang":
// starts a program and never ends. The runner holds the only timeout.
ShellRoot {
    id: t

    readonly property bool hang: Quickshell.env("PROBE") === "hang"

    component Ask: Process {
        id: ask
        required property string bus
        command: ["busctl", "--" + ask.bus, "call", "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "GetId"]
        running: !t.hang
        onExited: code => {
            console.log("PROBETEST " + ask.bus + " bus " + (code === 0 ? "reached" : "refused"));
            t.answered += 1;
        }
    }

    property int answered: 0
    onAnsweredChanged: {
        if (t.answered < 2)
            return;
        for (const name of ["HOME", "WAYLAND_DISPLAY", "DBUS_SESSION_BUS_ADDRESS", "DBUS_SYSTEM_BUS_ADDRESS"])
            console.log("PROBETEST " + name + " " + (Quickshell.env(name) || "unset"));
        Qt.quit();
    }

    Ask {
        bus: "system"
    }
    Ask {
        bus: "user"
    }

    Process {
        command: ["forever"]
        running: t.hang
    }
}
