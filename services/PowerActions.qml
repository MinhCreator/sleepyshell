pragma Singleton
import QtQuick
import Quickshell

// Every command the laptop power features run, in one place, so a test can
// replace them all with log lines and then starts nothing outside the
// shell. Argument arrays only, never a shell string (except `custom`: the user's own command line).
Singleton {
    id: root

    // the lid-switch inhibitor PowerPolicy holds for as long as the shell runs: logind then leaves the
    // lid to the shell. `cat` ends when the shell does, also when it crashed: its input closes then. `property`, not readonly: a test can swap it for a command that fails.
    property var inhibitCommand: ["systemd-inhibit", "--what=handle-lid-switch", "--mode=block", "--who=sleepyshell", "--why=sleepyshell handles the lid itself", "cat"]

    // does Hyprland tell the shell that the lid closes? (exit 0: yes)
    readonly property var lidBoundCommand: ["timeout", "20", "python3", "-I", Quickshell.shellPath("scripts/hyprconf.py"), "has-switch", "switch:on:Lid Switch", "sleepyshell:lid:closed"]

    // urgency: "low" | "normal" | "critical"
    function notify(urgency, title, body) {
        Quickshell.execDetached(["notify-send", "-a", "Battery", "-u", urgency, "-i", urgency === "critical" ? "battery-empty" : "battery-low", title, body]);
    }

    // Runs a session command and, when it fails, says so with the command's own reason. thenLock: ask for the lock as
    // well then, so a machine that was to sleep with nobody there is not left open.
    function runOrTell(command, title, thenLock) {
        Quickshell.execDetached(["sh", "-c", 'title=$1; lock=$2; shift 2; why=$("$@" 2>&1) && exit; if [ "$lock" = yes ]; then loginctl lock-session || why="$why The screen could not be locked either."; fi; notify-send -u critical -a "Sleepy Shell" "$title" "$*: $why"', "sh", title, thenLock ? "yes" : "no", ...command]);
    }

    // verb: "suspend" | "hibernate", for a closed lid or a critical battery: nobody may be there to type a password, so a
    // sleep that would ask for one (another program or user holds it back) fails at once
    function systemctl(verb) {
        root.runOrTell(["systemctl", "--no-ask-password", verb], verb === "hibernate" ? "The machine did not hibernate" : "The machine did not go to sleep", true);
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
        root.runOrTell(["loginctl", "lock-session"], "The screen was not locked", false);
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
