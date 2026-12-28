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
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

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


def first_answer(shell, env):
    """(the running shell, what it says about the lid first, or "" after 20 s)"""
    qs = subprocess.Popen(["qs", "--no-color", "-p", str(shell / "shell.qml")], env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT)
    seen = b""
    while select.select([qs.stdout], [], [], 20)[0]:
        chunk = os.read(qs.stdout.fileno(), 65536)
        seen += chunk
        lines = [line for line in seen.split(b"\n")[:-1] if b"LIDTEST " in line]
        if lines or not chunk:
            return qs, lines[0].split(b"LIDTEST ")[1].decode().strip() if lines else ""
    print(seen.decode(errors="replace"))
    return qs, ""


def bar(tmp):
    shell = tmp / "shell"
    shell.mkdir()
    for name in ("services", "components", "themes", "scripts", "sleepybar"):
        shutil.copytree(ROOT / name, shell / name)
    shutil.copy(ROOT / "Theme.qml", shell / "Theme.qml")
    shutil.copy(ROOT / "tests" / "lid_switch.qml", shell / "shell.qml")
    (tmp / "bin").mkdir()
    (tmp / "bin" / "systemd-inhibit").write_text(INHIBIT)
    (tmp / "bin" / "systemd-inhibit").chmod(0o755)
    (tmp / "bin" / "hyprctl").write_text(HYPRCTL)
    (tmp / "bin" / "hyprctl").chmod(0o755)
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
        home = tmp / case
        # nothing of the running session: no display, no bus, its own home and runtime folder
        env = {"PATH": f"{tmp / 'bin'}:{os.environ['PATH']}", "LANG": "C.UTF-8", "QT_QPA_PLATFORM": "offscreen",
               "HELD": str(home / "held"), "BINDS": str(home / "binds"), "HOME": str(home)}
        for var, name in (("XDG_RUNTIME_DIR", "run"), ("XDG_CONFIG_HOME", "config"), ("XDG_CACHE_HOME", "cache"),
                          ("XDG_STATE_HOME", "state"), ("XDG_DATA_HOME", "data")):
            (home / name).mkdir(mode=0o700, parents=True)
            env[var] = str(home / name)
        if config is not None:
            (home / "config" / "hypr").mkdir()
            (home / "config" / "hypr" / ("hyprland.conf" if "bindl = " in config else "hyprland.lua")).write_text(config)
        if binds is not None:
            (home / "binds").write_text(json.dumps(binds))
        qs, answer = first_answer(shell, env)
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


def installer(tmp):
    home = tmp / "installer"
    (home / ".config" / "hypr" / "modules").mkdir(parents=True)
    (home / ".config" / "hypr" / "hyprland.lua").write_text('require("modules.sleepyshell")\n')
    (home / "bin").mkdir()
    (home / "bin" / "hyprctl").write_text(HYPRCTL)
    (home / "bin" / "hyprctl").chmod(0o755)
    opens = "switch:off:Lid Switch"
    (home / "binds").write_text(json.dumps([live(), live(opens)]))
    env = {"PATH": f"{home / 'bin'}:{os.environ['PATH']}", "LANG": "C.UTF-8", "HOME": str(home), "BINDS": str(home / "binds")}
    code = f"import sys; sys.path.insert(0, {str(ROOT / 'tools')!r}); import install; print(install.plan(False)['module']['text'])"
    text = subprocess.run([sys.executable, "-I", "-B", "-c", code], env=env, capture_output=True, text=True, timeout=60).stdout
    (home / ".config" / "hypr" / "modules" / "sleepyshell.lua").write_text(text)
    for key, event in ((KEY, EVENT), (opens, "sleepyshell:lid:open")):
        found = subprocess.run([sys.executable, "-I", "-B", str(ROOT / "scripts" / "hyprconf.py"), "has-switch", key, event],
                               env=env, capture_output=True, timeout=60).returncode
        check(found == 0, f"the Installer's module sends {event}")


def main():
    tmp = Path(tempfile.mkdtemp(prefix="lidtest-"))
    try:
        installer(tmp)
        bar(tmp)
        print(f"lid_switch: {len(failures)} failures")
        return 1 if failures else 0
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    sys.exit(main())
