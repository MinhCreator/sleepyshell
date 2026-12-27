import QtQuick
import Quickshell
import qs.services
import qs.sleepysettings

// The harness of tests/socket_folder.py, which copies it as shell.qml into a throwaway shell folder and runs it
// once per XDG_RUNTIME_DIR: whether the bar's end (SettingsServer) and the window's end (BarLink) open the
// settings socket there. It reports once Settings has decided and the server's start delay is over, both told
// by signals; the runner holds the only timeout and judges the line.
// The linter cannot find the "qs" modules, so it takes every use of Settings for an unknown name:
// qmllint disable unqualified
ShellRoot {
    id: t

    // SOCKETTEST_LINK=1: the socket must open, so wait for the two ends to meet before reporting
    readonly property bool wantLink: Quickshell.env("SOCKETTEST_LINK") === "1"
    property bool reported: false
    property var paths: []         // every path the two ends were told to open
    property bool linked: false    // the window's end has met the bar's

    function step() {
        if (reported || !bar.waited || (Settings.socketPath === "" && !Settings.socketRefused))
            return;
        if (!link.active) {
            link.active = true;
            step();
            return;
        }
        const met = linked && bar.connected;
        if (wantLink && !met)
            return;
        reported = true;
        console.log("SOCKETTEST " + JSON.stringify({
            path: Settings.socketPath,
            paths: t.paths,
            refused: Settings.socketRefused,
            serving: bar.server.active,
            linked: met,
            unset: Settings.privateRuntimeDir(""),
            // the folder check without its folder, for the runner to try on folders qs cannot run in
            check: Settings.socketCheck ? Settings.socketCheck.command.slice(0, -1) : null
        }));
        Qt.quit();
    }
    // SOCKETTEST_GO: a pipe that the runner's stand-in for stat waits on, so the folder check ends after the shell
    // folder is known, never before
    readonly property string go: Quickshell.env("SOCKETTEST_GO") || ""
    property bool gone: false
    function release() {
        if (go === "" || gone || Settings.shellReal === "")
            return;
        gone = true;
        Quickshell.execDetached(["sh", "-c", "echo go > \"$1\"", "sh", go]);
    }
    Component.onCompleted: {
        release();
        Qt.callLater(step);
    }

    SettingsServer {
        id: bar
        onWaitedChanged: Qt.callLater(t.step)
        onConnectedChanged: Qt.callLater(t.step)
    }
    Connections {
        target: Settings
        function onShellRealChanged() { t.release(); }
        function onSocketPathChanged() {
            if (Settings.socketPath !== "")
                t.paths = t.paths.concat([Settings.socketPath]);
            Qt.callLater(t.step);
        }
        function onSocketRefusedChanged() { Qt.callLater(t.step); }
    }
    Loader {
        id: link
        active: false
        sourceComponent: BarLink {
            id: windowEnd
            window: QtObject {}
            onConnectedChanged: {
                t.linked = windowEnd.connected;
                Qt.callLater(t.step);
            }
        }
    }
}
