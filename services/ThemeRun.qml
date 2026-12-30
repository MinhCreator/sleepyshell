pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "ThemeFailure.js" as ThemeFailure

// Starts scripts/theme.py for the Shell: the control centre, the wallpaper picker, the wallpaper timer and the on-screen
// keyboard. A run that fails gives one Notification with the cause. Runs go one after the other here; the script has a
// lock of its own for the ones Sleepysettings or a keybind starts. (The Theme tab shows its failures itself.)
Singleton {
    id: root

    // what still has to run: { args, auto }
    property var queue: []
    property bool auto: false
    // the code of the last run when it failed, else 0: the timer does not tell the same failure at every step
    property int lastFailure: 0

    // false when the settings file is damaged: nothing runs then, and the user is told once.
    // `auto`: a step of the timer, not a click
    function start(args, auto) {
        if (!Settings.okToRun("The wallpaper wasn't changed")) // qmllint disable missing-property
            return false;
        root.queue = root.queue.concat([{ args: args, auto: auto }]);
        root.next();
        return true;
    }

    function next() {
        if (runner.running || root.queue.length === 0)
            return;
        const run = root.queue[0];
        root.queue = root.queue.slice(1);
        root.auto = run.auto;
        runner.command = [Quickshell.shellPath("scripts/theme.py")].concat(run.args);
        runner.running = true;
    }

    function ended(code) {
        // a step of the timer while locked: nothing was tried, so the last failure still counts
        if (code === 12)
            return;
        const repeated = root.auto && code === root.lastFailure;
        root.lastFailure = code;
        // 6 and 9: the script has told the user itself, as it does for a keybind
        if (code !== 0 && !repeated && code !== 6 && code !== 9)
            Quickshell.execDetached(["notify-send", "-a", "Sleepy Shell", "Wallpaper and theme", ThemeFailure.text(code)]);
    }

    Process {
        id: runner
        // a killed run has a signal number for a code, none of the script's own
        onExited: (code, status) => root.ended(status === 0 ? code : 1)
        onRunningChanged: root.next()
    }
}
