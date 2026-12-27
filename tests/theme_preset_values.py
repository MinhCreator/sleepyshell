#!/usr/bin/env python3
"""A theme file from someone else gives colours only: its values go into the files matugen's templates name, some
of which are code (Hyprland's Lua), so anything but a colour must stop the run with nothing written.

Runs `scripts/theme.py --preset` in a throwaway copy with its own HOME; the outside programs are stubs. Needs only
python.

    python3 tests/theme_preset_values.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run(tmp, value):
    """One run of a preset whose surface colour is `value` (TOML text). Returns (the template's output, the process)."""
    home, shell, bin_dir = tmp / "home", tmp / "shell", tmp / "bin"
    shutil.copytree(ROOT / "scripts", shell / "scripts")
    (shell / "themes").mkdir()
    (shell / "themes" / "other.toml").write_text(f'name = "Other"\n[variants.dark]\nmode = "dark"\nsurface = {value}\n')
    (tmp / "template").write_text('col = "{{colors.surface.default.hex}}"\n')
    out = home / "colors.lua"
    config = home / ".config" / "matugen" / "config.toml"
    config.parent.mkdir(parents=True)
    config.write_text(f'[templates.t]\ninput_path = "{tmp / "template"}"\noutput_path = "{out}"\n')
    bin_dir.mkdir()
    for name in ("awww", "swww", "magick", "matugen", "notify-send"):
        (bin_dir / name).write_text("#!/bin/sh\nexit 0\n")
        (bin_dir / name).chmod(0o755)
    env = {"PATH": f"{bin_dir}:{os.environ['PATH']}", "HOME": str(home), "LANG": "C.UTF-8"}
    done = subprocess.run([str(shell / "scripts" / "theme.py"), "--preset", "other"], env=env, cwd=tmp,
                          capture_output=True, text=True, timeout=30)
    return out, done


def main():
    fails = 0
    cases = (("a colour", '"#1a2b3c"', True), ("a colour with alpha", '"#1a2b3cff"', True),
             ("text that closes the string", """'#000" os.exit() --'""", False), ("a second line", '"#000000\\nx()"', False),
             ("a number", "7", False))
    for what, value, good in cases:
        with tempfile.TemporaryDirectory() as folder:
            out, done = run(Path(folder), value)
            ok = (done.returncode == 0 and out.exists()) if good else (done.returncode != 0 and not out.exists())
            fails += not ok
            print(("ok   " if ok else "FAIL ") + what + (": written" if good else ": nothing written"))
    print("FAILED %d" % fails if fails else "PASS")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
