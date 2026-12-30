#!/usr/bin/env python3
"""The colours come from [palette] in sleepysettings.toml, and from the old colours file for what it does not give.

Runs tests/palette_read.qml headless in a throwaway copy of the shell. Needs qs. Exits 0 when every step passes.

    python3 tests/palette_read.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COLOURS = '{"surface": "#b00001", "primary": "#nothex", "on_surface": "#b00002"}\n'


def run(settings, start_only=False):
    """One run on this settings file: (what qs printed, whether the colours file is untouched)."""
    with tempfile.TemporaryDirectory(prefix="paletteread-") as tmp:
        tmp = Path(tmp)
        shell = tmp / "shell"
        shell.mkdir()
        for name in ("services", "components", "themes", "scripts"):
            shutil.copytree(ROOT / name, shell / name)
        shutil.copy(ROOT / "Theme.qml", shell / "Theme.qml")
        shutil.copy(ROOT / "tests" / "palette_read.qml", shell / "shell.qml")
        (shell / "sleepysettings.toml").write_text(settings)
        # nothing of the running session: no display, no bus, its own home and runtime folder
        env = {"PATH": os.environ["PATH"], "LANG": "C.UTF-8", "QT_QPA_PLATFORM": "offscreen",
               "DBUS_SYSTEM_BUS_ADDRESS": f"unix:path={tmp}/no-bus"}
        for var, name in (("HOME", "home"), ("XDG_RUNTIME_DIR", "run"), ("XDG_CONFIG_HOME", "home/config"),
                          ("XDG_CACHE_HOME", "home/cache"), ("XDG_STATE_HOME", "home/state"),
                          ("XDG_DATA_HOME", "home/data")):
            (tmp / name).mkdir(mode=0o700, parents=True, exist_ok=True)
            env[var] = str(tmp / name)
        if start_only:
            env["PALETTE_START_ONLY"] = "1"
        colours = tmp / "home/.local/state/quickshell/colors.json"
        colours.parent.mkdir(parents=True)
        colours.write_text(COLOURS)
        before = colours.stat()
        try:
            # the timeout only fails the test
            out = subprocess.run(["qs", "--no-color", "-p", str(shell / "shell.qml")], env=env, timeout=30,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout
        except subprocess.TimeoutExpired as e:
            out = (e.stdout or b"").decode(errors="replace") + "\ntimed out: the colours never came\n"
        now = colours.stat() if colours.exists() else None
        same = now is not None and (now.st_ino, now.st_mtime_ns) == (before.st_ino, before.st_mtime_ns)
        return out, same and colours.read_text() == COLOURS


def main():
    failed = 0

    def check(ok, what, out):
        nonlocal failed
        print(f"{'PASS' if ok else 'FAIL'}  {what}")
        if not ok:
            failed += 1
            print("--- full output ---\n" + out)

    out, untouched = run("[bar]\nbarHeight = 30\n")
    check("PALETTE DONE" in out and "PALETTE FAIL" not in out, "every step of the harness", out)
    told = [line for line in out.splitlines() if "Theme: [palette]" in line]
    check(len(told) == 1 and told[0].endswith(": surface, on_surface, primary"),
          "one log line names the roles it cannot use", out)
    check(untouched, "the old colours file is left alone", out)

    out, _ = run('[bar]\nbarHeight = 36\n[palette]\nsurface = "#a00001"\non_surface = "#a00002"\nprimary_container = "#a00003"\n'
                 'primary = "#a00004"\n', start_only=True)
    check("PALETTE DONE" in out, "a shell started with [palette] draws with it", out)

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
