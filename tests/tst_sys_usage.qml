import QtTest
import "../services/SysUsage.js" as Parse

// The /proc parsing of services/SysUsage.qml, on fixed text. Run:
// QT_QPA_PLATFORM=offscreen /usr/lib/qt6/bin/qmltestrunner -input tests
TestCase {
    name: "SysUsage"

    function test_cpuTimes() {
        // user nice system idle iowait irq softirq steal guest guest_nice
        const t = Parse.cpuTimes("cpu  10 1 5 70 4 3 2 5 0 0\ncpu0 1 1 1 1 1 1 1 1 1 1\n");
        compare(t.idle, 74);
        compare(t.total, 100);
    }

    function test_cpuTimesBad_data() {
        return [
            { tag: "empty", text: "" },
            { tag: "none", text: undefined },
            { tag: "cut short", text: "cpu  10 1 5" },
            { tag: "not a number", text: "cpu  10 1 5 x 4 3 2" },
            { tag: "another line", text: "cpu0 10 1 5 70 4 3 2" }
        ];
    }
    function test_cpuTimesBad(row) {
        compare(Parse.cpuTimes(row.text), null);
    }

    function test_cpuPercent() {
        const a = { idle: 100, total: 200 };
        compare(Parse.cpuPercent(a, { idle: 175, total: 300 }), 25);
        compare(Parse.cpuPercent(null, a), null);
        compare(Parse.cpuPercent(a, null), null);
        compare(Parse.cpuPercent(a, a), null);
        // iowait stepped back
        compare(Parse.cpuPercent(a, { idle: 99, total: 300 }), 100);
        compare(Parse.cpuPercent(a, { idle: 300, total: 300 }), 0);
    }

    function test_memPercent() {
        compare(Parse.memPercent("MemTotal:       1000 kB\nMemFree:  10 kB\nMemAvailable:    250 kB\n"), 75);
    }

    function test_memPercentBad_data() {
        return [
            { tag: "empty", text: "" },
            { tag: "none", text: undefined },
            { tag: "no MemAvailable", text: "MemTotal: 1000 kB\n" },
            { tag: "no MemTotal", text: "MemAvailable: 250 kB\n" },
            { tag: "zero total", text: "MemTotal: 0 kB\nMemAvailable: 0 kB\n" }
        ];
    }
    function test_memPercentBad(row) {
        compare(Parse.memPercent(row.text), null);
    }
}
