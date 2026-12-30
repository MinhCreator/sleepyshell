#!/usr/bin/env python3
"""A program that repeats a Notification must get one card with a count, not a screen full of them.

Runs tests/notif_repeats.qml headless in a throwaway copy of the Shell, the Notification server of a private bus, and
sends it Notifications with gdbus. Needs qs, gdbus and dbus-run-session.

    python3 tests/notif_repeats.py
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import PRIVATE_BUS, Shell, script_errors, tagged


def main():
    with Shell("notif_repeats.qml", "sleepybar") as shell:
        # the copy says how often a group key was built: once for each Notification, or a flood takes the square of it
        notifs = shell.root / "services" / "Notifs.qml"
        code = notifs.read_text()
        if "NotifGroups.key(" in code:
            code = code.replace("    id: root\n", "    id: root\n    readonly property var built: ({ keys: 0 })\n", 1)
            notifs.write_text(code.replace("NotifGroups.key(", "(++root.built.keys, NotifGroups.key)("))
        # the player of the chime: none is heard, and it need not be installed
        shell.stand_in("pw-play", "#!/bin/sh\n")
        # the timeout only fails the test: the harness waits for its sender
        out = shell.run(wrap=PRIVATE_BUS, timeout=60)
    said = tagged(out, "NOTIFTEST")
    print(out)
    passed = any("NOTIFTEST PASS" in line for line in said) and not script_errors(out, 'Binding loop detected for property "groups"')
    print("notif_repeats: " + ("ok" if passed else "FAIL\n" + out))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
