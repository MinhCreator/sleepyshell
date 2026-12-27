pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "SysUsage.js" as Parse

// CPU and memory use in percent, for every place that shows them. One reader for all Bars (there is one per
// monitor), which reads /proc itself and starts no process, and only while something shows the figures: a viewer
// declares a SysUsageWatch.
//
// The files under /proc report size 0 and send no change events, so each is read again every `interval`
// (FileView reads a size 0 file to its end, off the UI thread).
//
// The CPU figure is the use between two samples. The first sample after a pause only starts the count, so `cpu`
// keeps its last value (0 at the start) until the second one, and never shows an average over the pause.
Singleton {
    id: root

    property int cpu: 0
    property int mem: 0
    // SysUsageWatch counts itself in and out; 0 stops the reading
    property int watchers: 0
    readonly property bool watching: watchers > 0
    readonly property int interval: 2000
    // the CPU times of the sample before; null until the first one after a pause
    property var last: null

    // a sample of /proc/stat was taken in
    signal sampled

    onWatchingChanged: {
        if (!watching)
            last = null;
    }

    // setting a path reads the file at once; no path, no read
    FileView {
        id: stat
        path: root.watching ? "/proc/stat" : ""
        onLoaded: {
            // a read can end after the last viewer left
            if (!root.watching)
                return;
            const now = Parse.cpuTimes(text());
            if (!now)
                return;
            const percent = Parse.cpuPercent(root.last, now);
            if (percent !== null)
                root.cpu = percent;
            root.last = now;
            root.sampled();
        }
    }

    FileView {
        id: meminfo
        path: root.watching ? "/proc/meminfo" : ""
        onLoaded: {
            const percent = Parse.memPercent(text());
            if (percent !== null)
                root.mem = percent;
        }
    }

    Timer {
        interval: root.interval
        repeat: true
        running: root.watching
        onTriggered: {
            stat.reload();
            meminfo.reload();
        }
    }
}
