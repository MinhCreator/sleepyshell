pragma Singleton
pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io

// The one way to a monitor's controls (scripts/ddc.py). Each bus has its own line of jobs, so a slow monitor does not hold
// up another one: one command at a time, in the order asked for, with a pause between them (DDC is slow and a bus handles one
// request at a time). A write that still waits is replaced by a newer one of the same control, so a slider drag makes one
// write per pause and the last value always arrives. The other process that talks to monitors is kept apart by ddc.py's lock.
//
// Only the controls in `allowed` can ever be written. Factory reset (0x04, 0x05, 0x08) and power mode (0xD6) are not in it,
// so no caller can send them (never expose them).
Singleton {
    id: root

    // by VCP code: brightness, contrast, colour preset, input source
    // (the red, green and blue gains 0x16, 0x18 and 0x1A are not offered: the Custom colour preset uses the values saved in the monitor)
    readonly property var allowed: [0x10, 0x12, 0x14, 0x60]
    readonly property var command: ["python3", "-I", Quickshell.shellPath("scripts/ddc.py")]
    // by bus. Not watched
    readonly property var lines: ({})

    // job: { kind: "caps" | "get" | "set", bus, code, value, done }; done(answer) gets what ddc.py said, null for nothing
    function add(job) {
        const line = root.lines[job.bus] ?? (root.lines[job.bus] = lineComp.createObject(root));
        if (job.kind === "set")
            line.jobs = line.jobs.filter(j => j.kind !== "set" || j.code !== job.code);
        line.jobs.push(job);
        line.next();
    }

    // such a job waits or runs
    function has(kind, bus, code) {
        const line = root.lines[bus];
        return !!line && [line.current, ...line.jobs].some(j => j?.kind === kind && j.code === code);
    }

    // forget the readings that still wait for a monitor that does not answer; what the user set is still sent
    function clear(bus) {
        if (root.lines[bus])
            root.lines[bus].jobs = root.lines[bus].jobs.filter(j => j.kind === "set");
    }

    function argsOf(j) {
        const hex = "0x" + (j.code ?? 0).toString(16).toUpperCase().padStart(2, "0");
        if (j.kind === "caps")
            return ["caps", String(j.bus)];
        return j.kind === "get" ? ["get", String(j.bus), hex] : ["set", String(j.bus), hex, String(j.value)];
    }

    Component {
        id: lineComp

        QtObject {
            id: line
            property var jobs: []
            property var current: null

            function next() {
                if (line.current || line.runner.running || line.gap.running)
                    return;
                // the last guard: a write of a control that is not allowed never leaves
                while (line.jobs[0]?.kind === "set" && !root.allowed.includes(line.jobs[0].code))
                    line.jobs.shift();
                if (line.jobs.length === 0)
                    return;
                line.current = line.jobs.shift();
                line.runner.command = root.command.concat(root.argsOf(line.current));
                line.runner.running = true;
                line.watchdog.restart();
            }

            function finished(text) {
                const j = line.current;
                if (!j)
                    return;
                line.watchdog.stop();
                line.current = null;
                line.gap.restart();
                let answer = null;
                try {
                    answer = JSON.parse(text);
                } catch (e) {
                    // a write that worked says nothing
                }
                j.done?.(answer);
            }

            readonly property Process runner: Process {
                stdout: StdioCollector {
                    onStreamFinished: line.finished(text)
                }
                // the pause can be over before the process is gone
                onRunningChanged: if (!running)
                    line.next()
            }
            readonly property Timer gap: Timer {
                interval: 150
                onTriggered: line.next()
            }
            // a monitor that never answers must not hold its line
            readonly property Timer watchdog: Timer {
                interval: 20000
                onTriggered: {
                    line.runner.running = false;
                    line.finished("");
                }
            }
        }
    }
}
