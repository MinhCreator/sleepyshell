import QtQuick
import Quickshell
import Quickshell.Io
import qs.services
import qs.sleepybar.widgets.sysinfo

// The harness of tests/sys_usage.py, which copies it as shell.qml into a throwaway shell folder: who makes
// SysUsage read, with the real Widget and panel as viewers, and that the Widget starts no process. Every step
// waits for a sample; the runner holds the only timeout and judges the line.
// The linter cannot find the "qs" modules, so it takes every use of them for an unknown name:
// qmllint disable
ShellRoot {
    id: t

    property int samples: 0
    property real sampledAt: 0
    property var failures: []

    function check(ok, what) {
        if (!ok)
            failures.push(what + " (watchers " + SysUsage.watchers + ", cpu " + SysUsage.cpu + ", mem " + SysUsage.mem + ")");
    }

    // what the stand-ins for sh, head and grep were started with
    function started() {
        log.reload();
        return log.text();
    }

    function finish() {
        console.log("USAGETEST " + (failures.length ? "FAIL " + failures.join("; ") : "PASS"));
        Qt.quit();
    }

    FileView {
        id: log
        path: Quickshell.env("USAGETEST_LOG")
        blockAllReads: true
    }

    // an item outside a window is never visible
    FloatingWindow {
        Item {
            id: slot
            // hidden, as the Centre island's slot is with centreSysinfo off
            visible: false

            Loader {
                id: widget
                sourceComponent: SysInfo {
                    bar: null
                }
            }
        }
    }

    SysUsageWatch {
        id: second
    }

    Loader {
        id: panel
        active: false
        sourceComponent: SysInfoPanel {
            active: true
        }
    }

    Component.onCompleted: {
        check(widget.item !== null, "the widget did not load");
        check(SysUsage.watchers === 0 && !SysUsage.watching, "a hidden widget reads");
        slot.visible = true;
        check(SysUsage.watchers === 1, "a shown widget does not count");
    }

    Connections {
        target: SysUsage
        function onSampled() {
            Qt.callLater(t.step);
        }
    }

    function step() {
        samples++;
        const now = Date.now();
        if (samples === 1) {
            check(SysUsage.cpu === 0, "the first sample showed a figure");
            second.active = true;
            check(SysUsage.watchers === 2, "a second viewer does not count");
        } else if (samples === 2) {
            // one poll for both: a second one would sample sooner
            check(now - sampledAt > SysUsage.interval / 2, "two viewers poll twice");
            check(SysUsage.cpu >= 0 && SysUsage.cpu <= 100, "cpu out of range");
            check(SysUsage.mem > 0 && SysUsage.mem <= 100, "no memory figure");
            check(!started().includes("/proc/"), "the widget started a process: " + started());
            panel.active = true;
            check(SysUsage.watchers === 3, "the open panel does not count");
            second.active = false;
            panel.active = false;
        } else if (samples === 3) {
            // the panel is destroyed by now
            check(SysUsage.watchers === 1, "a destroyed panel still counts");
            slot.visible = false;
            check(SysUsage.watchers === 0 && !SysUsage.watching && SysUsage.last === null, "no viewer, still reading");
            SysUsage.cpu = 77;    // to see whether the first sample after the pause replaces it
            slot.visible = true;
        } else if (samples === 4) {
            check(SysUsage.cpu === 77, "the first sample after a pause showed a figure");
        } else if (samples === 5) {
            check(SysUsage.cpu >= 0 && SysUsage.cpu <= 100, "cpu out of range after the pause");
            // as when a monitor is unplugged
            widget.active = false;
            Qt.callLater(() => {
                check(SysUsage.watchers === 0 && !SysUsage.watching, "a destroyed widget still counts");
                finish();
            });
        }
        sampledAt = now;
    }
}
