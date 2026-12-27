import QtQuick
import Quickshell
import qs.services
import qs.sleepybar

// The harness of tests/lid_switch.py, which copies it as shell.qml into a throwaway shell folder: a laptop with a
// battery that is not there. Says who handles the lid each time that is known; the runner holds the only timeout.
ShellRoot {
    id: t

    readonly property string control: Battery.lidControl // qmllint disable unqualified
    onControlChanged: {
        if (t.control !== "")
            console.log("LIDTEST " + t.control);
    }

    PowerPolicy {}

    Component.onCompleted: Battery.simulate = { // qmllint disable unqualified
        present: true,
        percent: 80,
        status: "discharging"
    }
}
