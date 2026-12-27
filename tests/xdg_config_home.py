#!/usr/bin/env python3
"""matugen's config is found where matugen finds it: in XDG_CONFIG_HOME when that is a full path, else in ~/.config.

Checks `scripts/theme.py --preset nord`, `tools/install.py plan` and install.sh's config folder line (that line alone,
install.sh is not run) with XDG_CONFIG_HOME set, unset, empty and relative. All in a throwaway copy with its own HOME,
so no real file is read or written; the outside programs are stubs. Needs python and bash. Exits 0 when every case
passes.

    python3 tests/xdg_config_home.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SURFACE = tomllib.loads((ROOT / "themes" / "nord.toml").read_text())["variants"]["dark"]["surface"]


def environment(tmp, value):
    """A clean environment with the stubs first on PATH; value None leaves XDG_CONFIG_HOME unset."""
    env = {"PATH": f"{tmp / 'bin'}:{os.environ['PATH']}", "HOME": str(tmp / "home"), "LANG": "C.UTF-8"}
    if value is not None:
        env["XDG_CONFIG_HOME"] = value
    return env


def setup(tmp):
    """The copy, the stubs, and three matugen configs: in ~/.config, in another config folder, and in a folder that a
    relative value would reach from the working folder. Each has one template with its own output file."""
    for name in ("scripts", "themes", "tools"):
        shutil.copytree(ROOT / name, tmp / "shell" / name)
    (tmp / "bin").mkdir()
    for name in ("awww", "swww", "magick", "matugen", "notify-send", "hyprctl", "systemctl"):
        (tmp / "bin" / name).write_text("#!/bin/sh\nexit 0\n")
        (tmp / "bin" / name).chmod(0o755)
    (tmp / "template").write_text("template {{colors.surface.default.hex}}\n")
    for folder, out in (("home/.config", "home.out"), ("xdg", "xdg.out"), ("relative", "relative.out")):
        config = tmp / folder / "matugen" / "config.toml"
        config.parent.mkdir(parents=True)
        config.write_text(f'[templates.t]\ninput_path = "{tmp / "template"}"\noutput_path = "{tmp / out}"\n')


def theme(tmp, env, folder):
    """A preset run renders the templates of the config in folder, and of no other."""
    done = subprocess.run([sys.executable, "-I", "-B", str(tmp / "shell" / "scripts" / "theme.py"), "--preset", "nord"],
                          env=env, cwd=tmp, capture_output=True, text=True, timeout=60)
    written = sorted(p.name for p in tmp.glob("*.out"))
    want = "xdg.out" if folder == "xdg" else "home.out"
    ok = done.returncode == 0 and written == [want] and (tmp / want).read_text() == f"template {SURFACE}\n"
    return ok, f"wrote {written}, exit {done.returncode} {done.stderr}"


def installer_plan(tmp, env, folder):
    """The installer's plan names that config, and the Hyprland folder and shell link beside it."""
    done = subprocess.run([sys.executable, "-I", "-B", str(tmp / "shell" / "tools" / "install.py"), "plan", "--theming"],
                          env=env, cwd=tmp, capture_output=True, text=True, timeout=60)
    if done.returncode != 0:
        return False, done.stderr
    plan = json.loads(done.stdout)
    base = tmp / folder
    got = [plan["matugen"]["path"], plan["link"], plan["matugen"]["outputs"][0]["path"]]
    want = [str(base / "matugen" / "config.toml"), str(base / "quickshell" / "sleepyshell"),
            str(tmp / ("xdg.out" if folder == "xdg" else "home.out"))]
    return got == want, f"got {got}"


def installer_shell(tmp, env, folder):
    """install.sh's own config folder, from the line that sets CFG."""
    lines = [l for l in (ROOT / "install.sh").read_text().splitlines() if re.search(r"(^|\s)CFG=", l)]
    done = subprocess.run(["bash", "-c", "set -u\n" + "\n".join(lines) + '\nprintf %s "$CFG"'],
                          env=env, cwd=tmp, capture_output=True, text=True, timeout=60)
    return done.returncode == 0 and done.stdout == str(tmp / folder), f"got {done.stdout!r} {done.stderr}"


def main():
    ok_all = True
    # label, XDG_CONFIG_HOME (a callable of the temp folder), the config folder that must be used
    values = [("set", lambda tmp: str(tmp / "xdg"), "xdg"),
              ("unset", lambda tmp: None, "home/.config"),
              ("empty", lambda tmp: "", "home/.config"),
              ("relative", lambda tmp: "relative", "home/.config")]
    for what, test in (("theme.py", theme), ("tools/install.py", installer_plan), ("install.sh", installer_shell)):
        for label, value, folder in values:
            with tempfile.TemporaryDirectory(prefix="xdgtest-") as d:
                tmp = Path(d).resolve()
                setup(tmp)
                ok, detail = test(tmp, environment(tmp, value(tmp)), folder)
            print(f"{'PASS' if ok else 'FAIL'}  {what}, XDG_CONFIG_HOME {label}" + ("" if ok else f": {detail.strip()}"))
            ok_all = ok_all and ok
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
