#!/usr/bin/env python3
"""The Theme tab's preview of the matched folder icons is drawn in the palette's primary and on_primary colours.

Runs tests/folder_preview.qml headless in a throwaway copy of the shell. Needs qs. Exits 0 when the step passes.

    python3 tests/folder_preview.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    with tempfile.TemporaryDirectory(prefix="folderpreview-") as tmp:
        tmp = Path(tmp)
        shell = tmp / "shell"
        shell.mkdir()
        for name in ("services", "components", "themes", "scripts", "sleepysettings", "assets", "data", "templates"):
            shutil.copytree(ROOT / name, shell / name)
        shutil.copy(ROOT / "Theme.qml", shell / "Theme.qml")
        shutil.copy(ROOT / "tests" / "folder_preview.qml", shell / "shell.qml")
        (shell / "sleepysettings.toml").write_text('[palette]\nsurface = "#a00001"\nprimary = "#a10001"\non_primary = "#a20002"\n')

        # nothing of the running session: no display, no bus, its own home and runtime folder
        env = {"PATH": os.environ["PATH"], "LANG": "C.UTF-8", "QT_QPA_PLATFORM": "offscreen",
               "DBUS_SYSTEM_BUS_ADDRESS": f"unix:path={tmp}/no-bus"}
        for var, name in (("HOME", "home"), ("XDG_RUNTIME_DIR", "run"), ("XDG_CONFIG_HOME", "home/config"),
                          ("XDG_CACHE_HOME", "home/cache"), ("XDG_STATE_HOME", "home/state"),
                          ("XDG_DATA_HOME", "home/data")):
            (tmp / name).mkdir(mode=0o700, parents=True, exist_ok=True)
            env[var] = str(tmp / name)

        try:
            # the timeout only fails the test
            out = subprocess.run(["qs", "--no-color", "-p", str(shell / "shell.qml")], env=env, timeout=30,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout
        except subprocess.TimeoutExpired as e:
            out = (e.stdout or b"").decode(errors="replace") + "\ntimed out: the preview never showed\n"

        shown = [url.removeprefix("file://") for line in out.splitlines() if "PREVIEW " in line
                 for url in line.split("PREVIEW ", 1)[1].split()]
        texts = [Path(p).read_text() for p in shown]
        # the first is the plain folder, whose template has no second colour
        passed = len(texts) == 5 and all("#a10001" in s for s in texts) and all("#a20002" in s for s in texts[1:])
        print(f"{'PASS' if passed else 'FAIL'}  the preview's five folder icons carry primary and on_primary")
        if not passed:
            print(f"shown: {shown}\n{texts[:1]}\n--- full output ---\n{out}")
        return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
