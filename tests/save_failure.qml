import QtQuick
import Quickshell
import Quickshell.Io
import qs.services

// The harness of tests/save_failure.py, which copies it as shell.qml into a throwaway shell folder: what
// Settings and SettingsServer answer when sleepysettings.toml cannot be written (the folder is read-only).
// Each step starts from the signal that ends the one before (see both() where its command may still run); the
// runner holds the only timeout.
ShellRoot {
    id: t

    property string step: "start"
    property int fails: 0
    property var waiting: null     // { kind, then }: the one answer the step is waiting for
    property var keys: []          // the keys of the last answer
    property var told: []          // Settings.unsaved since the step began: { keys, why }
    property var sent: []          // what SettingsServer wrote to the window since the step began
    property var steps: []
    property var after: null

    function check(ok, what) {
        if (!ok)
            fails++;
        console.log("SAVETEST " + (ok ? "ok   " : "FAIL ") + step + ": " + what);
    }
    function answer(kind, k) {
        if (waiting === null) {
            check(false, "an answer nobody asked for: " + kind + " " + JSON.stringify(k));
            return;
        }
        const w = waiting;
        waiting = null;
        keys = k;
        check(kind === w.kind, "answered " + kind + " " + JSON.stringify(k) + ", wanted " + w.kind);
        Qt.callLater(w.then);
    }
    function expect(kind, action, then) {
        told = [];
        sent = [];
        waiting = { kind: kind, then: then };
        action();
    }
    function sh(command, then) {
        after = then;
        proc.command = ["sh", "-c", command, "sh", Quickshell.shellDir, Settings.path];
        proc.running = true;
    }
    // for a step that goes on from a signal while its command may still run: call the result once when the command
    // has ended and once when the signal has come; `then` follows the second call
    function both(then) {
        let left = 2;
        return () => {
            if (--left === 0)
                Qt.callLater(then);
        };
    }
    function lock(then) { sh("chmod 555 \"$1\"", then); }
    function unlock(then) { sh("chmod 755 \"$1\"", then); }
    function disk(key, value, then) {
        sh("cat \"$2\"", text => {
            const line = text.split("\n").find(l => l.startsWith(key + " ")) ?? "(no line)";
            check(line.replace(/\s/g, "") === (key + "=" + JSON.stringify(value)), "on disk: " + line + ", wanted " + JSON.stringify(value));
            then();
        });
    }
    function next() {
        const s = steps.shift();
        if (!s) {
            console.log("SAVETEST " + (fails === 0 ? "PASS" : "FAILED " + fails));
            Qt.quit();
            return;
        }
        step = s[0];
        s[1]();
    }

    Process {
        id: proc
        stdout: StdioCollector {
            onStreamFinished: {
                const f = t.after, out = text;
                Qt.callLater(() => f(out));
            }
        }
    }

    Connections {
        target: Settings
        ignoreUnknownSignals: true
        function onCommitted(keys) { t.answer("committed", keys); }
        function onWriteFailed(keys) { t.answer("failed", keys); }
        function onUnsaved(keys, why) { t.told = t.told.concat([{ keys: keys, why: why }]); }
        // for code without writeFailed: the first failure still shows here
        function onSaveErrorChanged() {
            if (Settings.saveError !== "")
                Qt.callLater(() => { if (t.waiting !== null && t.waiting.kind === "failed") t.answer("failed", []); });
        }
    }

    SettingsServer {
        id: server
    }
    QtObject {
        id: window_
        function write(s) { t.sent = t.sent.concat([JSON.parse(s)]); }
        function flush() {}
    }
    QtObject {
        id: fakeLink
        readonly property bool connected: true
        property var commits: []
        function commit(values) { commits = commits.concat([values]); }
        function toggle(name) {}
    }

    function apply(v) { Settings.commitValues({ barHeight: v }); }

    Component.onCompleted: {
        steps = [
            ["1 writable save", () => expect("committed", () => apply(39), () => disk("barHeight", 39, next))],
            ["2 read-only save", () => lock(() => expect("failed", () => apply(30), () => {
                    check(Settings.saveError !== "", "saveError is set");
                    disk("barHeight", 39, next);
                }))],
            ["3 same values again, still read-only", () => expect("failed", () => apply(30), () => disk("barHeight", 39, next))],
            ["4 same values once writable", () => unlock(() => expect("committed", () => apply(30), () => {
                    check(Settings.saveError === "", "saveError is cleared");
                    disk("barHeight", 30, next);
                }))],
            ["5 window alone, Apply fails", () => lock(() => {
                    Settings.stage("barHeight", 35);
                    expect("failed", () => Settings.commit(["barHeight"]), () => {
                        check(Settings.pending.barHeight === 35, "still unapplied: " + JSON.stringify(Settings.pending));
                        check(Settings.stored("barHeight") === 30, "stored value is the one on disk: " + Settings.stored("barHeight"));
                        check(told.length === 1 && told[0].why !== "", "unsaved told once with a reason: " + JSON.stringify(told));
                        Settings.stage("barHeight", 35);
                        check(Settings.pending.barHeight === 35, "staging the same value keeps it unapplied");
                        next();
                    });
                })],
            ["6 window alone, Apply again, still read-only", () => expect("failed", () => Settings.commit(["barHeight"]), () => {
                    check(Settings.pending.barHeight === 35, "still unapplied");
                    disk("barHeight", 30, next);
                })],
            ["7 window alone, Apply once writable", () => unlock(() => expect("committed", () => Settings.commit(["barHeight"]), () => {
                    check(Settings.pending.barHeight === undefined, "nothing unapplied left");
                    disk("barHeight", 35, next);
                }))],
            ["8 value saved at once fails", () => lock(() => expect("failed", () => Settings.setNow("advancedOpen", "bar"), next))],
            ["9 the same value once writable", () => unlock(() => expect("committed", () => Settings.setNow("advancedOpen", "bar"), () => disk("advancedOpen", "bar", next)))],
            ["10 a later save carries an earlier failed value", () => lock(() => expect("failed", () => Settings.setNow("advancedOpen", "idle"), () => unlock(() => expect("committed", () => apply(34), () => disk("advancedOpen", "idle", next)))))],
            ["11 two saves in flight, writable", () => {
                    let got = [];
                    const more = () => {
                        got = got.concat(keys);
                        if (got.length < 2)
                            expect("committed", () => {}, more);
                        else
                            disk("barHeight", 33, next);
                    };
                    expect("committed", () => { apply(33); apply(33); }, more);
                }],
            ["12 two saves in flight, read-only", () => lock(() => expect("failed", () => { apply(32); apply(32); }, () => {
                    check(keys.length === 2, "one key for each save: " + JSON.stringify(keys));
                    unlock(next);
                }))],
            ["13 bar answers a window's commit that fails", () => lock(() => {
                    server.client = window_;
                    server.receive(JSON.stringify({ type: "preview", previewing: true, pending: { barHeight: 31 } }));
                    expect("failed", () => server.receive(JSON.stringify({ type: "commit", values: { barHeight: 31 } })), () => {
                        const m = sent.filter(x => x.type === "refused" || x.type === "committed");
                        check(m.length === 1 && m[0].type === "refused" && m[0].why === "write" && m[0].keys.join() === "barHeight", "one refused/write sent: " + JSON.stringify(m));
                        check(Settings.stored("barHeight") === 33, "the bar's stored value is the one on disk: " + Settings.stored("barHeight"));
                        check(Settings.live("barHeight") === 31, "the preview still shows the unapplied value");
                        next();
                    });
                })],
            ["14 bar answers the same commit once writable", () => unlock(() => expect("committed", () => server.receive(JSON.stringify({ type: "commit", values: { barHeight: 31 } })), () => {
                    check(sent.some(x => x.type === "committed" && x.keys.join() === "barHeight"), "committed sent: " + JSON.stringify(sent));
                    server.client = null;
                    Settings.previewing = false;
                    Settings.pending = {};
                    disk("barHeight", 31, next);
                }))],
            ["15 linked window gets refused write", () => {
                    told = [];
                    Settings.link = fakeLink;
                    Settings.stage("barHeight", 36);
                    Settings.commit(["barHeight"]);
                    Settings.commit(["barHeight"]);
                    Settings.refused(["barHeight"], "", "write");
                    check(Settings.inflight.barHeight?.n === 1, "one answer still to come: " + JSON.stringify(Settings.inflight));
                    Settings.refused(["barHeight"], "", "write");
                    check(Object.keys(Settings.inflight).length === 0, "nothing in flight: " + JSON.stringify(Settings.inflight));
                    check(Settings.pending.barHeight === 36, "still unapplied");
                    check(told.length === 1 && told[0].why.includes("write"), "told why: " + JSON.stringify(told));
                    Settings.drop(["barHeight"]);
                    Settings.setNow("advancedOpen", "power");
                    Settings.refused(["advancedOpen"], "", "write");
                    check(Object.keys(Settings.inflight).length === 0, "nothing in flight after setNow");
                    Settings.link = null;
                    expect("committed", () => Settings.setNow("advancedOpen", "power"), () => disk("advancedOpen", "power", next));
                }],
            ["16 link drops with a value saved at once", () => {
                    Settings.link = fakeLink;
                    Settings.setNow("advancedOpen", "theme");
                    expect("committed", () => Settings.linkLost(), () => {
                        Settings.link = null;
                        disk("advancedOpen", "theme", next);
                    });
                }],
            ["17 an outside edit replaces a failed value", () => lock(() => expect("failed", () => Settings.setNow("advancedOpen", "files"), () => {
                    const done = both(() => {
                        // nothing left to write: answered before the call returns
                        let at = false;
                        expect("committed", () => { apply(Settings.stored("barHeight")); at = waiting === null; }, next);
                        check(at, "answered at once, nothing to write");
                    });
                    const f = () => {
                        if (Settings.advancedOpen !== "outside")
                            return;
                        Settings.advancedOpenChanged.disconnect(f);
                        done();
                    };
                    Settings.advancedOpenChanged.connect(f);
                    sh("chmod 755 \"$1\" && sed -i 's/^advancedOpen .*/advancedOpen = \"outside\"/' \"$2\"", done);
                }))],
            ["18 a damaged file: Apply is not saved and stays unapplied", () => {
                    const done = both(() => {
                        Settings.stage("barHeight", 37);
                        let at = false;
                        expect("failed", () => { Settings.commit(["barHeight"]); at = waiting === null; }, () => sh("cat \"$2\"", text => {
                            check(text === "[bar\n", "the damaged file is left alone");
                            check(Settings.pending.barHeight === 37, "still unapplied: " + JSON.stringify(Settings.pending));
                            check(Settings.stored("barHeight") !== 37, "the stored value did not change");
                            check(told.length === 1 && told[0].why.includes("mistake on line 1"), "unsaved told once, with the line: " + JSON.stringify(told));
                            next();
                        }));
                        check(at, "answered at once");
                    });
                    const f = () => {
                        if (!Settings.broken)
                            return;
                        Settings.brokenChanged.disconnect(f);
                        done();
                    };
                    Settings.brokenChanged.connect(f);
                    sh("printf '[bar\\n' > \"$2\"", done);
                }],
            ["19 a damaged file: the bar tells the window why", () => {
                    server.client = window_;
                    expect("failed", () => server.receive(JSON.stringify({ type: "commit", values: { barHeight: 37 } })), () => {
                        const m = sent.filter(x => x.type === "refused" || x.type === "committed");
                        check(m.length === 1 && m[0].type === "refused" && m[0].why === "damaged" && m[0].keys.join() === "barHeight", "one refused/damaged sent: " + JSON.stringify(m));
                        server.client = null;
                        next();
                    });
                }],
            ["20 a damaged file: the linked window keeps the change and says why", () => {
                    told = [];
                    Settings.link = fakeLink;
                    Settings.commit(["barHeight"]);
                    Settings.refused(["barHeight"], "", "damaged");
                    check(Settings.pending.barHeight === 37, "still unapplied");
                    check(told.length === 1 && told[0].why.includes("mistake on line 1"), "told why: " + JSON.stringify(told));
                    // a reason from a newer bar
                    Settings.commit(["barHeight"]);
                    Settings.refused(["barHeight"], "", "not-known-here");
                    check(Settings.pending.barHeight === 37 && told.length === 2 && told[1].why.includes("refused"), "an unknown reason is still a refusal: " + JSON.stringify(told));
                    Settings.link = null;
                    next();
                }],
            ["21 a damaged file: a value saved at once is used until the file is fixed", () => expect("failed", () => Settings.commitValues({ dnd: true }), () => {
                    check(Settings.dnd, "it is in use");
                    check(told.length === 0, "no Apply is reported");
                    const done = both(() => {
                        check(!Settings.dnd, "the fixed file's value counts again");
                        check(Settings.pending.barHeight === 37, "the unapplied change is still there");
                        expect("committed", () => Settings.commit(["barHeight"]), () => {
                            check(Settings.pending.barHeight === undefined, "nothing unapplied left");
                            disk("barHeight", 37, next);
                        });
                    });
                    const f = () => {
                        if (Settings.broken)
                            return;
                        Settings.brokenChanged.disconnect(f);
                        // after the file's values are in
                        Qt.callLater(done);
                    };
                    Settings.brokenChanged.connect(f);
                    sh("printf '[bar]\\nbarHeight = 30\\n' > \"$2\"", done);
                })]
        ];
        Qt.callLater(next);
    }
}
