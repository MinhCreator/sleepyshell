import QtQuick
import Quickshell
import qs.services
import qs.sleepybar
import qs.sleepybar.popups.session

// The harness of tests/power_actions.py, which copies it as shell.qml into a throwaway shell folder. $POWERTEST is
// "lid <action>" or "menu <entry>": runs that once, with stand-ins for the programs, and ends. "battery": the charge
// moves while the countdown to the critical action runs; PowerActions is a stand-in that prints. The runner holds the
// only timeout.
ShellRoot {
    id: t

    readonly property var what: Quickshell.env("POWERTEST").split(" ")
    property int step: -1
    property bool started: false
    property bool ended: false
    // during: the reading while the countdown runs; then: the next one, once a tick has found that it has to wait, or
    // after the end; appears: no battery is known until the first reading, as when the Bar starts
    readonly property var steps: [
        { name: "appears just above the limit", appears: { percent: 6 } },
        { name: "appears at the limit", appears: { percent: 5 } },
        { name: "appears empty", appears: { percent: 0 } },
        { name: "falls to empty", appears: { percent: 50 }, during: { percent: 0 } },
        { name: "just above the limit", during: { percent: 6 } },
        { name: "no state, on battery", during: { percent: 5, status: "unknown", ac: false } },
        { name: "no reading, then discharging", during: { percent: 5, status: "unknown" }, then: { percent: 5 } },
        { name: "no reading, then charging", during: { percent: 5, status: "unknown" }, then: { percent: 5, status: "charging" } },
        { name: "charging", during: { percent: 5, status: "charging" } },
        { name: "limit lowered", during: { percent: 5 }, limit: 3 },
        { name: "much higher, then low again", during: { percent: 50 }, again: { percent: 5 } }
    ]

    function reading(r) {
        Battery.simulate = Object.assign({ present: true, status: "discharging" }, r); // qmllint disable unqualified
    }

    function next() {
        t.step += 1;
        if (t.step === t.steps.length) {
            console.log("POWERTEST end");
            Qt.quit();
            return;
        }
        const s = t.steps[t.step];
        t.started = false;
        t.ended = false;
        // plugged in: the warning is armed again
        t.reading({ percent: 80, status: "charging" });
        Settings.commitValues({ criticalPct: 5 }); // qmllint disable unqualified
        console.log("POWERTEST case " + s.name);
        if (s.appears)
            t.reading({ present: false });
        t.reading(s.appears ?? { percent: 5 });
        if (s.limit)
            Settings.commitValues({ criticalPct: s.limit }); // qmllint disable unqualified
        if (s.during)
            t.reading(s.during);
        // no countdown started, so its end cannot start the next case
        if (s.appears && low.item.countdown === 0) // qmllint disable missing-property
            Qt.callLater(t.next);
    }

    // after each start, tick or end of the countdown, once all it does is done
    function settled() {
        const s = t.steps[t.step];
        if (low.item.countdown > 0) { // qmllint disable missing-property
            if (t.started && s.then)
                t.reading(s.then);
            t.started = true;
            return;
        }
        if (s.again && !t.ended) {
            t.ended = true;
            t.reading(s.again);
        }
        // the countdown of `again` needs no end: its warning is printed
        t.next();
    }

    Loader {
        id: low
        active: t.what[0] === "battery"
        sourceComponent: LowBattery {
            graceSeconds: 1
            onCountdownChanged: Qt.callLater(t.settled)
        }
        onLoaded: t.next()
    }
    Loader {
        active: t.what[0] === "lid"
        sourceComponent: PowerPolicy {}
        onLoaded: {
            item.lidAction(t.what[1]); // qmllint disable missing-property
            Qt.callLater(Qt.quit);
        }
    }
    Loader {
        active: t.what[0] === "menu"
        sourceComponent: SessionMenu {}
        onLoaded: {
            item.run(Number(t.what[1])); // qmllint disable missing-property
            Qt.callLater(Qt.quit);
        }
    }
}
