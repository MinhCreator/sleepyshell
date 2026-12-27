pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

// Pending package updates (repo + AUR) from scripts/checkupdates.sh, checked 20 s after the first Updates Widget
// appears and every Settings.updateMinutes minutes (default 30). update() opens a terminal with scripts/update.sh
// (a big "UPDATER" banner so the sudo password prompt does not sit in a bare window, then paru -Syu) and checks
// again when it closes.
// It is here and not in the Widget because every monitor has a Bar with its own Widget, and all checks share one
// copy of the pacman database: two at once can make one fail. One check runs at a time, and all Widgets show it.
// Nothing is checked while `users` is 0 (the Widget is off on every Bar).
// It needs pacman, paru and fakeroot (scripts/checkupdates.sh); without them (services/Deps.qml) it never checks.
// The script gives up on a hung mirror or AUR (exit 124): `timedOut`, and the last good counts stay.
// A failed check prints nothing; a failed AUR query alone prints the repository lines without an "AUR" line.
// The linter does not see the members of a singleton of this folder (there is no qmldir), so the lines that read one
// are marked; they are not missing
Singleton {
    id: root

    // Widgets that exist now; each counts itself in and out
    property int users: 0
    // the timers follow this and not `users`: a second Bar must not start the first check's wait again
    readonly property bool watched: users > 0

    property int repo: 0
    property int aur: 0
    property var packages: []
    property bool checking: false
    property bool failed: false
    property bool timedOut: false
    readonly property int total: repo + aur
    readonly property var requires: ["pacman", "paru", "fakeroot"]
    readonly property string needsText: Deps.needs(root.requires) // qmllint disable missing-property

    function check() {
        // also asked by the updater's end, which can come after the last Widget went
        if (!root.watched || root.needsText !== "")
            return;
        if (!checker.running) {
            checking = true;
            checker.running = true;
        }
    }

    function update() {
        upgrade.running = true;
    }

    function parse(out) {
        // a failed run (offline, database lock) prints nothing; keep the last good counts
        if (!out.includes("REPO "))
            return;
        const pkgs = [];
        let r = 0, a = -1;
        for (const line of out.split("\n")) {
            if (line.startsWith("REPO "))
                r = parseInt(line.slice(5)) || 0;
            else if (line.startsWith("AUR "))
                a = parseInt(line.slice(4)) || 0;
            else if (line.startsWith("PKG ")) {
                // "PKG <where> <name> <old> -> <new>"
                const f = line.slice(4).split(" ");
                if (f.length >= 3)
                    pkgs.push({
                        where: f[0],
                        name: f[1],
                        text: f.slice(1).join(" ")
                    });
            }
        }
        repo = r;
        // no "AUR" line: the AUR query failed, so what it last found stays
        packages = a < 0 ? pkgs.concat(root.packages.filter(p => p.where === "@aur")) : pkgs;
        if (a >= 0)
            aur = a;
    }

    Process {
        id: checker
        command: [Quickshell.shellPath("scripts/checkupdates.sh")]
        stdout: StdioCollector {
            onStreamFinished: root.parse(text)
        }
        onExited: (code, status) => {
            root.checking = false;
            root.failed = code !== 0;
            root.timedOut = code === 124;
        }
    }

    Process {
        id: upgrade
        command: DefaultApps.terminalCommand([Quickshell.shellPath("scripts/update.sh")], { // qmllint disable missing-property
            cls: "bar-update",
            title: "System update"
        })
        onExited: root.check()
    }

    Timer {
        interval: Settings.updateMinutes * 60 * 1000 // qmllint disable missing-property
        repeat: true
        running: root.watched
        onTriggered: root.check()
    }

    Timer {
        interval: 20000
        running: root.watched
        onTriggered: root.check()
    }
}
