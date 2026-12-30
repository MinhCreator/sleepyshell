#!/usr/bin/env python3
"""A wallpaper or theme run that fails in the Bar gives one Notification, and the timer does not repeat it at every step.

Runs tests/theme_run_bar.qml headless in a throwaway copy of the shell: the real control centre, wallpaper picker,
wallpaper timer and on-screen keyboard, with a stand-in theme.py that ends with the next code of a list. Needs qs.
Exits 0 when every step passes.

    python3 tests/theme_run_bar.py
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
THEME = """#!/bin/sh
read -r code rest <"$TEST/codes"
echo "$rest" >"$TEST/codes"
echo "[$*]" >>"$TEST/ran"
[ "$code" != killed ] || kill -9 $$
exit "$code"
"""
# what the harness starts, the code it ends with, and a word of the Notification, "" for none
STEPS = [
    ("[]", "3", "no pictures"),                 # the control centre
    ("[--palette]", "4", "no wallpaper on screen"),
    ("[/tmp/a b.png]", "5", "can't be read"),   # the picker
    ("[]", "0", ""),
    ("[--palette]", "7", "matugen ended"),      # the on-screen keyboard
    ("[--auto]", "3", "no pictures"),           # the timer
    ("[--auto]", "3", ""),                      # the same failure again
    ("[--auto]", "124", "didn't answer"),       # another one
    ("[--auto]", "0", ""),
    ("[--auto]", "124", "didn't answer"),       # it worked in between
    ("[--auto]", "12", ""),                     # a step while locked tries nothing
    ("[--auto]", "124", ""),                    # so this is still the same failure
    ("[/tmp/moving.webp]", "6", ""),            # the script said it itself
    ("[/tmp/a.png]", "killed", "theme ended with an error"),
    ("[/tmp/a.png]", "5", "can't be read"),     # two started at once: one after the other
    ("[]", "11", "the wallpaper program"),
]


def main():
    with tempfile.TemporaryDirectory(prefix="themerunbar-") as tmp:
        tmp = Path(tmp)
        shell = tmp / "shell"
        for name in ("services", "components", "themes", "scripts", "sleepybar"):
            shutil.copytree(ROOT / name, shell / name)
        shutil.copy(ROOT / "Theme.qml", shell / "Theme.qml")
        shutil.copy(ROOT / "tests" / "theme_run_bar.qml", shell / "shell.qml")
        (shell / "scripts" / "theme.py").write_text(THEME)
        # a plain window: a layer surface needs the real session
        for name in ("wallpaper/WallpaperPicker", "keyboard/OskPanel"):
            window = shell / "sleepybar" / "popups" / f"{name}.qml"
            text = window.read_text()
            assert "\nPanelWindow {" in text, f"the stand-in no longer fits {name}.qml"
            text = text.replace("\nPanelWindow {", "\nFloatingWindow {", 1)
            window.write_text(re.sub(r"(?m)^    (anchors \{[^}]*\}|(anchors\.|margins\.|exclusi|WlrLayershell\.).*)\n", "", text))
        (tmp / "codes").write_text(" ".join(code for _, code, _ in STEPS) + "\n")
        for name in ("ran", "said"):
            (tmp / name).touch()
        (tmp / "bin").mkdir()
        for name in ("awww", "swww", "magick", "matugen"):
            (tmp / "bin" / name).write_text("#!/bin/sh\nexit 0\n")
            (tmp / "bin" / name).chmod(0o755)
        (tmp / "bin" / "notify-send").write_text('#!/bin/sh\necho "$*" >>"$TEST/said"\n')
        (tmp / "bin" / "notify-send").chmod(0o755)

        # nothing of the running session: no display, no bus, its own home and runtime folder
        env = {"PATH": f"{tmp / 'bin'}:{os.environ['PATH']}", "LANG": "C.UTF-8", "QT_QPA_PLATFORM": "offscreen",
               "DBUS_SYSTEM_BUS_ADDRESS": f"unix:path={tmp}/no-bus", "TEST": str(tmp)}
        for var, name in (("HOME", "home"), ("XDG_RUNTIME_DIR", "run"), ("XDG_CONFIG_HOME", "home/config"),
                          ("XDG_CACHE_HOME", "home/cache"), ("XDG_STATE_HOME", "home/state"),
                          ("XDG_DATA_HOME", "home/data")):
            (tmp / name).mkdir(mode=0o700, parents=True, exist_ok=True)
            env[var] = str(tmp / name)
        try:
            # the timeout only fails the test
            out = subprocess.run(["qs", "--no-color", "-p", str(shell / "shell.qml")], env={**env, "SAID": str(sum(bool(word) for *_, word in STEPS))}, timeout=60,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout
        except subprocess.TimeoutExpired as e:
            out = (e.stdout or b"").decode(errors="replace") + "\nBARRUN FAIL timed out\n"

        ran, said = ((tmp / name).read_text().splitlines() for name in ("ran", "said"))

    failures = [line for line in out.splitlines() if "BARRUN FAIL" in line or "TypeError" in line or "ReferenceError" in line]
    if ran != [args for args, _, _ in STEPS]:
        failures.append(f"started: {ran}")
    want = [word for _, _, word in STEPS if word] + ["settings file has a mistake"]
    # each is sent by a program of its own, so two can arrive in the other order
    if sorted(word for line in said for word in set(want) if word in line) != sorted(want) or len(said) != len(want):
        failures.append(f"wanted Notifications with {want}, got {said}")
    print("\n".join(failures) or "theme_run_bar: ok")
    if failures:
        print("--- full output ---\n" + out)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
