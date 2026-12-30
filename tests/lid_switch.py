#!/usr/bin/env python3
"""The Bar takes the lid over from logind only when Hyprland tells it about the lid, and gives it back when it dies.

Without a bind that sends sleepyshell:lid:closed nobody handled the lid: logind was told to leave it, and the Bar never
heard of it, so a closed laptop stayed unlocked. Runs tests/lid_switch.qml headless in a throwaway copy of the shell,
with stand-ins for systemd-inhibit and hyprctl first on PATH, and reads the module that tools/install.py writes. Needs qs.
Exits 0 when every step passes.

    python3 tests/lid_switch.py
"""
import json
import os
import select
import signal
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import Shell

ROOT = Path(__file__).resolve().parent.parent
EVENT = "sleepyshell:lid:closed"
KEY = "switch:on:Lid Switch"
BIND = f'hl.bind("{KEY}", hl.dsp.event("{EVENT}"), {{ locked = true }})\n'
# notes its process, drops its own options and becomes the command that holds the lid
INHIBIT = '#!/bin/sh\necho $$ >"$HELD"\nwhile case $1 in --*) true ;; *) false ;; esac; do shift; done\nexec "$@"\n'
# the running Hyprland: answers with the list of the case, or fails when there is none
HYPRCTL = '#!/bin/sh\n[ "$*" = "binds -j" ] && exec cat "$BINDS"\n'


def live(key=KEY, locked=True, modmask=0, submap=""):
    """a keybind as `hyprctl binds -j` lists it: what a Lua bind does is not in it"""
    return {"locked": locked, "modmask": modmask, "submap": submap, "key": key, "dispatcher": "function: 0x1", "arg": "1"}



failures = []


def check(ok, what):
    print(("PASS  " if ok else "FAIL  ") + what)
    if not ok:
        failures.append(what)


def first_answer(shell, env, home):
    """(the running shell, what it says about the lid first, or "" after 20 s)"""
    qs = shell.start(env, home)
    seen = b""
    while select.select([qs.stdout], [], [], 20)[0]:
        chunk = os.read(qs.stdout.fileno(), 65536)
        seen += chunk
        lines = [line for line in seen.split(b"\n")[:-1] if b"LIDTEST " in line]
        if lines or not chunk:
            return qs, lines[0].split(b"LIDTEST ")[1].decode().strip() if lines else ""
    print(seen.decode(errors="replace"))
    return qs, ""


def bar(shell):
    tablet = "switch:on:Tablet Mode Switch"
    # the config, the keybinds Hyprland has (None: it does not answer), who must handle the lid
    cases = {
        "bound": (BIND, [live("T", modmask=64), live()], "shell"),
        "bound-conf": ("bindl = , switch:on:Lid Switch, event, " + EVENT + "\n", [live()], "shell"),
        "not-bound": ('hl.bind("SUPER + T", hl.dsp.exec_cmd("kitty"))\n', [live("T", modmask=64)], "unbound"),
        "commented-out": ("-- " + BIND, [], "unbound"),
        "other-lid-bind": ('hl.bind("switch:on:Lid Switch", hl.dsp.exec_cmd("true"))\n', [live(locked=False)], "unbound"),
        "not-a-lid": (BIND.replace("switch:on:Lid Switch", "SUPER + L"), [live("L", modmask=64)], "unbound"),
        "no-config": (None, [], "unbound"),
        # in the file, but Hyprland never made the keybind or took it away again
        "never-reached": ("if false then\n" + BIND + "end\n", [], "unbound"),
        "never-reached-beside-another": ("if false then\n" + BIND + "end\n" + BIND.replace(f'event("{EVENT}")', 'exec_cmd("true")'),
                                         [live()], "unbound"),
        "hyprland-does-not-answer": (BIND, None, "unbound"),
        # keybinds that do not fire each time the lid closes, or not with the screen locked
        "lid-opens": (BIND.replace("switch:on", "switch:off"), [live("switch:off:Lid Switch")], "unbound"),
        "other-switch": (BIND.replace(KEY, tablet), [live(tablet)], "unbound"),
        "with-a-modifier": (BIND.replace(KEY, "SUPER + " + KEY), [live(modmask=64)], "unbound"),
        "not-when-locked": (BIND.replace("true", "false"), [live(locked=False)], "unbound"),
        "in-a-submap": ("submap = x\nbindl = , " + KEY + ", event, " + EVENT + "\nsubmap = reset\n", [live(submap="x")], "unbound"),
    }
    for case, (config, binds, wanted) in cases.items():
        home = shell.dir / case
        env = {"HELD": str(home / "held"), "BINDS": str(home / "binds")}
        hypr = Path(shell.env(home=case)["XDG_CONFIG_HOME"]) / "hypr"
        if config is not None:
            hypr.mkdir()
            (hypr / ("hyprland.conf" if "bindl = " in config else "hyprland.lua")).write_text(config)
        if binds is not None:
            (home / "binds").write_text(json.dumps(binds))
        qs, answer = first_answer(shell, env, case)
        holder = None
        try:
            check(answer == wanted, f"{case}: the lid is handled by {answer or 'nobody known'}, wanted {wanted}")
            held = home / "held"
            check(held.exists() == (wanted == "shell"), f"{case}: the lid is {'taken' if held.exists() else 'left to logind'}")
            if wanted == "shell" and held.exists():
                holder = os.pidfd_open(int(held.read_text()))
        finally:
            qs.send_signal(signal.SIGKILL)
            qs.wait()
        if holder is not None:
            gone = bool(select.select([holder], [], [], 5)[0])
            check(gone, "the Bar was killed: logind handles the lid again")
            if not gone:
                signal.pidfd_send_signal(holder, signal.SIGKILL)
            os.close(holder)


def installer(shell):
    folder = shell.dir / "installer"
    env = shell.env({"BINDS": str(folder / "binds")}, home="installer")
    modules = Path(env["XDG_CONFIG_HOME"]) / "hypr" / "modules"
    modules.mkdir(parents=True)
    (modules.parent / "hyprland.lua").write_text('require("modules.sleepyshell")\n')
    opens = "switch:off:Lid Switch"
    (folder / "binds").write_text(json.dumps([live(), live(opens)]))
    code = f"import sys; sys.path.insert(0, {str(ROOT / 'tools')!r}); import install; print(install.plan(False)['module']['text'])"
    text = subprocess.run([sys.executable, "-I", "-B", "-c", code], env=env, capture_output=True, text=True, timeout=60).stdout
    (modules / "sleepyshell.lua").write_text(text)
    for key, event in ((KEY, EVENT), (opens, "sleepyshell:lid:open")):
        found = subprocess.run([sys.executable, "-I", "-B", str(ROOT / "scripts" / "hyprconf.py"), "has-switch", key, event],
                               env=env, capture_output=True, timeout=60).returncode
        check(found == 0, f"the Installer's module sends {event}")


def main():
    with Shell("lid_switch.qml", "sleepybar") as shell:
        shell.stand_in("systemd-inhibit", INHIBIT)
        shell.stand_in("hyprctl", HYPRCTL)
        installer(shell)
        bar(shell)
    print(f"lid_switch: {len(failures)} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
