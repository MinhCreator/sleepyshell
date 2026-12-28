#!/usr/bin/env python3
"""The Notification history is limited by what it holds, not only by its number.

A hundred Notifications with 50 MB of picture or text each filled the memory. Sends such a flood (small pictures; the
count is what matters) to the real server, headless on a private bus: the newest pictures and texts stay, small ones
are not touched, and a hint of the wrong type does not break the click. One that an update makes urgent rings, once.
The texts of each one are counted once, not again at every arrival, and again when an update changes them. Needs qs, dbus-run-session and gdbus.

    python3 tests/notif_memory.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEND = """
gdbus wait --session --timeout 30 org.freedesktop.Notifications || exit 1
send() {
    gdbus call --session --dest org.freedesktop.Notifications --object-path /org/freedesktop/Notifications \\
        --method org.freedesktop.Notifications.Notify "${7:-app}" "${6:-0}" "${4:-}" "$1" "$2" "${5:-[]}" "$3" 0 || exit 1
}
exec >/dev/null
long=$(head -c 70000 /dev/zero | tr '\\0' x)
send small "" '{}'
# (uint32 7,) is the answer
id_of() { tr -dc '0-9 ' | cut -d' ' -f2; }
id=$(send turns "" '{}' | id_of)
send turns "" "{'urgency': <byte 2>}" "" "[]" "$id"
send turns more "{'urgency': <byte 2>}" "" "[]" "$id"
send typed "" "{'image-path': <int32 5>}"
# three that are updated once the pictures after them have made the Bar count their texts
shrunk=$(send shrunk "$long" '{}' | id_of)
named=$(send grown "" '{}' | id_of)
button=$(send grown "" '{}' "" "['open', 'x']" | id_of)
i=0; while [ $i -lt 40 ]; do send picture "" "{'image-data': <(1, 1, 3, false, 8, 3, [byte 1, 2, 3])>}"; i=$((i + 1)); done
# one becomes short, and two become long in a way only the app name or the button tells
send shrunk "" '{}' "" "[]" "$shrunk"
send grown "" '{}' "" "[]" "$named" "$long"
send grown "" '{}' "" "['open', '$long']" "$button"
for i in 1 2; do
    send text "" "{'x-more': <b'$long'>}"
    send text "" "{'x-more': <['a', '$long']>}"
    send text "" "{'$long': <true>}"
    send text "" "{'x-more': <'$long'>}"
    send text "" '{}' "$long"
    send text "" '{}' "" "['open', '$long']"
done
i=0; while [ $i -lt 6 ]; do send text "$long" '{}'; i=$((i + 1)); done
send END "" '{}'
"""


def main():
    tmp = Path(tempfile.mkdtemp(prefix="memtest-"))
    try:
        shell = tmp / "shell"
        shell.mkdir()
        for name in ("services", "components", "themes", "scripts"):
            shutil.copytree(ROOT / name, shell / name)
        shutil.copy(ROOT / "Theme.qml", shell / "Theme.qml")
        shutil.copy(ROOT / "tests" / "notif_memory.qml", shell / "shell.qml")
        # the copy says how often the hints were read for the count of the texts
        notifs = shell / "services" / "Notifs.qml"
        code = notifs.read_text()
        for old, new in (("    id: root\n", "    id: root\n    property int reads: 0\n"),
                         ("(n.hints ?? {})", "((++root.reads, n.hints) ?? {})")):
            assert code.count(old) == 1, old
            code = code.replace(old, new)
        notifs.write_text(code)
        # the player of the chime: none is heard, and it need not be installed
        (tmp / "bin").mkdir()
        (tmp / "bin" / "pw-play").write_text("#!/bin/sh\n")
        (tmp / "bin" / "pw-play").chmod(0o755)
        # nothing of the running session: no display, its own bus, home and runtime folder
        env = {"PATH": f"{tmp / 'bin'}:{os.environ['PATH']}", "LANG": "C.UTF-8", "QT_QPA_PLATFORM": "offscreen", "SEND": SEND,
               "SHELL_QML": str(shell / "shell.qml")}
        for var, name in (("HOME", "home"), ("XDG_RUNTIME_DIR", "run"), ("XDG_CONFIG_HOME", "home/config"),
                          ("XDG_CACHE_HOME", "home/cache"), ("XDG_STATE_HOME", "home/state"),
                          ("XDG_DATA_HOME", "home/data")):
            (tmp / name).mkdir(mode=0o700, parents=True, exist_ok=True)
            env[var] = str(tmp / name)
        # the timeout only fails the test: the harness ends by itself
        out = subprocess.run(["dbus-run-session", "--", "sh", "-c",
                              'sh -c "$SEND" & timeout 60 qs --no-color -p "$SHELL_QML"; wait'],
                             env=env, timeout=90, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout
    finally:
        shutil.rmtree(tmp)
    said = [line.split("MEMTEST ", 1)[1] for line in out.splitlines() if "MEMTEST " in line]
    want = {"pictures": 30, "texts": 3, "small": 1, "shrunk": 1, "grown": 0, "once": True, "stored": True, "click": "ok", "chimes": 1}
    ok = bool(said) and json.loads(said[0]) == want
    print("notif_memory: " + ("ok" if ok else f"FAIL, wanted {want}\n{out}"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
