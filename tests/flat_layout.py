#!/usr/bin/env python3
"""The shell writes the Hyprland files that hyprland.lua loads: in hypr/modules/ or beside hyprland.lua.

Asks the services for their paths, headless, with a made-up config folder for each layout. Needs qs.

    python3 tests/flat_layout.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PARTS = ("nightlight", "sleepybinds", "binds")
CASES = {
    "modules/": ("".join(f'require("modules.{p}")\n' for p in PARTS), "modules/"),
    "flat": ("".join(f'require("{p}") -- note\n' for p in PARTS), ""),
    "flat only in a comment": ("".join(f'-- require("{p}")\n' for p in PARTS), "modules/"),
    "no hyprland.lua": (None, "modules/"),
}


def main():
    failed = 0
    with tempfile.TemporaryDirectory(prefix="flat-") as tmp:
        tmp = Path(tmp)
        shell = tmp / "shell"
        shutil.copytree(ROOT, shell, ignore=shutil.ignore_patterns(".git", "assets", "gallery"))
        shutil.copy(ROOT / "tests" / "flat_layout.qml", shell / "flat_layout.qml")
        for name, (text, folder) in CASES.items():
            home = tmp / name.replace("/", "").replace(" ", "-")
            hypr = home / ".config" / "hypr"
            hypr.mkdir(parents=True)
            (home / "run").mkdir(mode=0o700)
            if text is not None:
                (hypr / "hyprland.lua").write_text(text)
            env = {"PATH": os.environ["PATH"], "HOME": str(home), "XDG_RUNTIME_DIR": str(home / "run"),
                   "QT_QPA_PLATFORM": "offscreen", "SLEEPYSHELL_SETTINGS": str(home / "settings.toml")}
            out = subprocess.run(["qs", "-p", str(shell / "flat_layout.qml")], env=env, capture_output=True, text=True,
                                 timeout=15)
            lines = [x.split("LAYOUT ", 1)[1] for x in (out.stdout + out.stderr).splitlines() if "LAYOUT " in x]
            got = json.loads(lines[0].replace("\x1b[0m", "")) if lines else out.stderr[-800:]
            ok = got == [f"{hypr}/{folder}{p}.lua" for p in PARTS]
            if name == "modules/" and ok:  # the user flattens the config while the shell runs
                env["FLAT_MOVE"] = 'require("nightlight")\n'
                out = subprocess.run(["qs", "-p", str(shell / "flat_layout.qml")], env=env, capture_output=True, text=True,
                                     timeout=15)
                ok = f"MOVED {hypr}/nightlight.lua" in out.stdout + out.stderr
            print(f"flat_layout: {name}: {'PASS' if ok else f'FAIL {got}'}")
            failed |= not ok
    return failed


if __name__ == "__main__":
    sys.exit(main())
