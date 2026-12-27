pragma Singleton
import QtQuick
import Quickshell

// Every command the laptop power features run, in one place, so a test can
// replace them all with log lines and then starts nothing outside the
// shell. Argument arrays only, never a shell string (except `custom`: the user's own command line).
Singleton {
    id: root

    // the lid-switch inhibitor PowerPolicy holds for as long as the shell runs: logind then leaves the
    // lid to the shell. `property`, not readonly: a test can swap it for a command that fails.
    property var inhibitCommand: ["systemd-inhibit", "--what=handle-lid-switch", "--mode=block", "--who=sleepyshell", "--why=sleepyshell handles the lid itself", "sleep", "infinity"]

    // urgency: "low" | "normal" | "critical"
    function notify(urgency, title, body) {
        Quickshell.execDetached(["notify-send", "-a", "Battery", "-u", urgency, "-i", urgency === "critical" ? "battery-empty" : "battery-low", title, body]);
    }

    // verb: "suspend" | "hibernate"
    function systemctl(verb) {
        Quickshell.execDetached(["systemctl", verb]);
    }

    // ---- BEGIN toml custom ----: the "Custom…" command of the lid and critical-battery pickers, run only when that event
    // happens. A shell string on purpose (the user wrote a command line); it comes from the user's own settings file and is never
    // run while it is typed or staged. SECURITY.md lists it.
    function custom(cmd) {
        Quickshell.execDetached(["sh", "-c", cmd]);
    }
    // ---- END toml custom ----

    // `lock-session` ends in hypridle's lock_cmd (the lock screen), see scripts/idle.py
    function lockSession() {
        Quickshell.execDetached(["loginctl", "lock-session"]);
    }

    // rewrite hypridle.conf for a power source: "battery" | "ac". In the background, so only the shell's own file
    // (idle.py --background): nothing until it is set up, and a file the user wrote is left for the Idle tab's Apply.
    // "" (no battery) writes nothing: a notification when the shell's own file has the lock command of an older version
    function runIdle(source) {
        if (source !== "" && !Settings.okToRun("The idle timers weren't switched to the new power source"))
            return;
        Quickshell.execDetached([Quickshell.shellPath("scripts/idle.py"), ...(source === "" ? ["--remind"] : ["--background", source === "battery" ? "--battery" : "--ac"])]);
    }
}
