.pragma library

// The parsing for SysUsage.qml, with no QML in it, so tests/tst_sys_usage.qml can give it fixed text. Anything
// missing or unreadable is null, never NaN, so the caller keeps the value it has.

// /proc/stat: { idle, total } in clock ticks, summed over all CPUs (its first line)
function cpuTimes(text) {
    const f = String(text).split("\n")[0].trim().split(/\s+/);
    if (f[0] !== "cpu" || f.length < 6)
        return null;
    const n = f.slice(1).map(Number);
    if (!n.every(Number.isFinite))
        return null;
    // idle and iowait
    return { idle: n[3] + n[4], total: n.reduce((a, b) => a + b, 0) };
}

// CPU use in percent between two cpuTimes(); null without an earlier sample or with no time between them
function cpuPercent(before, now) {
    if (!before || !now || !(now.total > before.total))
        return null;
    // clamped: the kernel's iowait counter can step backwards
    return Math.max(0, Math.min(100, Math.round(100 * (1 - (now.idle - before.idle) / (now.total - before.total)))));
}

// /proc/meminfo: memory use in percent
function memPercent(text) {
    const total = String(text).match(/^MemTotal:\s+(\d+)/m);
    const avail = String(text).match(/^MemAvailable:\s+(\d+)/m);
    if (!total || !avail || !(Number(total[1]) > 0))
        return null;
    return Math.max(0, Math.min(100, Math.round(100 * (Number(total[1]) - Number(avail[1])) / Number(total[1]))));
}
