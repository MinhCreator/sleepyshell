// Sleepylock, sleepyshell's lock screen, as its own Quickshell instance:
//   qs -n -p ~/.config/quickshell/sleepyshell/sleepylock.qml
// It locks the session as soon as it starts and ends once the session is unlocked, so the bar
// never loads the lock files and a bar reload or crash cannot touch a locked session. Launched by
// the SUPER+L bind (binds.lua, directly, so it works without the bar and also while the session
// is locked, to replace a dead lock client), by `qs -c sleepyshell ipc call sleepybar sleepylock`, and by the bar's
// services/SleepylockLauncher.qml when logind's Session.Lock signal arrives (the session menu's Lock
// runs `loginctl lock-session`). `-n` keeps a second press from starting a second lock. The way
// out without the password: `loginctl unlock-session` from a TTY (Sleepylock.qml listens for
// Session.Unlock). `qs -p ~/.config/quickshell/sleepyshell/sleepylock.qml kill` ends the process but leaves
// the session locked (misc.lua: allow_session_lock_restore), so a new
// `qs -n -p ~/.config/quickshell/sleepyshell/sleepylock.qml` (SUPER+L) can take the lock over.
import QtQuick
import Quickshell
import qs.sleepylock
import qs.components

ShellRoot {
    id: root
    // no reload while locked: a file saved, pulled or switched in the shell folder would run unchecked code in the
    // locked process, which could unlock or leave a face that takes no password. A change applies at the next lock.
    Component.onCompleted: Quickshell.watchFiles = false
    // the compositor confirmed the running lock: an unlock after that is a normal end, never "did not take the lock"
    property bool taken: false

    Sleepylock {
        id: lock
        Component.onCompleted: lock.lock()
        onSecureChanged: if (secure) root.taken = true
        // unlocked: a moment for the compositor to take the unlock, then the process ends;
        // locked again inside that moment (logind's Session.Lock): it stays
        // (a lock the compositor refused or ended later also unlocks: Sleepylock.qml's watchdog)
        onLockedChanged: {
            root.hintWaits = 0;
            if (locked) {
                // a new lock has to be confirmed too, or its refusal would look like an unlock
                root.taken = lock.secure;
                confirm.restart();
                quit.stop();
            } else {
                quit.start();
            }
        }
    }

    // never acknowledged and never refused: end, so that -n does not keep the next launch out
    Timer {
        id: confirm
        // longer than the 5 s Hyprland waits at most for every monitor to draw the lock: it hides the session at once,
        // and ending before it confirms left a hidden screen without a password field
        interval: 8000
        running: true
        onTriggered: {
            if (!lock.secure && !root.taken) {
                console.warn("lock: the compositor did not take the lock within 8 s");
                Qt.exit(1);
            }
        }
    }

    // the lock hint's "false" must reach logind before the process ends, or programs following it stay locked;
    // waited for in 500 ms steps, at most 3 s more, so a silent logind cannot keep the process alive
    property int hintWaits: 0

    Timer {
        id: quit
        interval: 500
        onTriggered: {
            if (lock.locked && lock.secure)
                return;
            if (!lock.hintSettled && root.hintWaits < 6) {
                root.hintWaits += 1;
                quit.start();
                return;
            }
            // a lock that never held ends in failure: the launchers then say that it did not start
            Qt.exit(lock.refused && !root.taken ? 1 : 0);
        }
    }

    // keeps Quickshell's own reload popup away, as in the bar
    ReloadToast {}
}
