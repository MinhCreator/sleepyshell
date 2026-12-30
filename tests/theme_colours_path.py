#!/usr/bin/env python3
"""A preset must change the palette file the shell reads, also when the settings name another one (pathColors).

Runs `scripts/theme.py --preset nord` as the shell does, in a throwaway copy with its own HOME and settings file, so no
real file is read or written; the outside programs are stubs. Needs only python. Exits 0 when every case passes.

    python3 tests/theme_colours_path.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Theme.qml's colorsPath when pathColors is empty, below HOME
DEFAULT = ".local/state/quickshell/colors.json"
OLD = '{"surface": "#000000", "on_surface": "#ffffff"}\n'
SURFACE = tomllib.loads((ROOT / "themes" / "nord.toml").read_text())["variants"]["dark"]["surface"]


def run(tmp, path_colors, template_output):
    """One preset run: pathColors in the settings (None: no settings file) and one matugen template writing to
    template_output (below HOME). Returns (home, the finished process)."""
    home = tmp / "home"
    shell = tmp / "shell"
    for name in ("scripts", "themes"):
        shutil.copytree(ROOT / name, shell / name)
    if path_colors is not None:
        (shell / "sleepysettings.toml").write_text(f"[files]\npathColors = {json.dumps(path_colors)}\n")
    (tmp / "template").write_text("template {{colors.surface.default.hex}}\n")
    config = home / ".config" / "matugen" / "config.toml"
    config.parent.mkdir(parents=True)
    config.write_text(f'[templates.t]\ninput_path = "{tmp / "template"}"\noutput_path = "{home / template_output}"\n')
    bin_dir = tmp / "bin"
    bin_dir.mkdir()
    for name in ("awww", "swww", "magick", "matugen", "notify-send"):
        (bin_dir / name).write_text("#!/bin/sh\nexit 0\n")
        (bin_dir / name).chmod(0o755)
    env = {"PATH": f"{bin_dir}:{os.environ['PATH']}", "HOME": str(home), "LANG": "C.UTF-8"}
    done = subprocess.run([str(shell / "scripts" / "theme.py"), "--preset", "nord"], env=env, cwd=tmp,
                          capture_output=True, text=True, timeout=30)
    return home, done


def put(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def surface(path):
    try:
        return json.loads(path.read_text())["surface"]
    except (OSError, ValueError, KeyError):
        return None


def case(label, path_colors, read_at, template_output="other.out", before=OLD):
    """The preset lands in read_at (below HOME), the file the shell reads with these settings."""
    with tempfile.TemporaryDirectory(prefix="colourstest-") as d:
        tmp = Path(d)
        if before is not None:
            put(tmp / "home" / read_at, before)
        home, done = run(tmp, path_colors, template_output)
        got = surface(home / read_at)
        return check(label, done.returncode == 0 and got == SURFACE, f"surface {got}, exit {done.returncode} {done.stderr}")


def own_template():
    """A template of the user's that writes the file the shell reads stays the only writer of it."""
    with tempfile.TemporaryDirectory(prefix="colourstest-") as d:
        home, done = run(Path(d), "~/mine/palette.json", "mine/palette.json")
        text = (home / "mine/palette.json").read_text() if done.returncode == 0 else ""
        return check("a template writes that file: its text is kept, no second palette file",
                     text == f"template {SURFACE}\n" and not (home / DEFAULT).exists(), done.stdout + done.stderr)


def refused(label, path_colors, target, before):
    """Nothing at all is written when the named path is not safe to write a palette to."""
    with tempfile.TemporaryDirectory(prefix="colourstest-") as d:
        tmp = Path(d)
        if before is not None:
            put(tmp / target, before)
        home, done = run(tmp, path_colors, "other.out")
        kept = (tmp / target).read_text() == before if before is not None else not (tmp / target).exists()
        return check(label, done.returncode == 10 and kept and not (home / "other.out").exists(),
                     f"exit {done.returncode}, kept {kept} {done.stdout}{done.stderr}")


def check(label, ok, detail):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + ("" if ok else f": {detail.strip()}"))
    return ok


def main():
    results = [
        case("default settings", None, DEFAULT),
        case("pathColors, no template for it", "~/mine/palette.json", "mine/palette.json"),
        case("pathColors, file not there yet", "~/mine/palette.json", "mine/palette.json", before=None),
        # the installer's template, and the path changed in the Config tab afterwards
        case("pathColors, the template still writes the default", "~/mine/palette.json", "mine/palette.json", DEFAULT),
        case("default settings, a template writes another quickshell/colors.json", None, DEFAULT,
             "other/quickshell/colors.json"),
        own_template(),
        refused("pathColors names a file that is no palette", "~/notes.txt", "home/notes.txt", "my notes\n"),
        refused("pathColors is not a full path", "palette.json", "palette.json", None),
    ]
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
