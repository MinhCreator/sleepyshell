#!/usr/bin/env python3
"""Theme runs that overlap end with the newest choice: a run waits for the one before it and then reads the settings.

Runs scripts/theme.py in a throwaway copy with its own HOME and two made-up themes; awww, magick and matugen are fakes.
The older run is held at a named pipe, so no step depends on time.

    python3 tests/theme_overlap.py
"""
import fcntl
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ROLES = ("surface", "surface_container", "on_surface", "primary", "on_primary", "secondary", "tertiary", "error")


def main():
    bad = 0

    def check(what, ok, detail=""):
        nonlocal bad
        print(f"theme_overlap: {what}: {'PASS' if ok else 'FAIL ' + str(detail)}")
        bad |= not ok

    with tempfile.TemporaryDirectory(prefix="themeoverlap-") as tmp:
        tmp = Path(tmp)
        shutil.copytree(ROOT / "scripts", tmp / "shell" / "scripts")
        for name in ("bin", "run", "shell/themes"):
            (tmp / name).mkdir(mode=0o700)
        for name, colour in (("old", "#111111"), ("new", "#222222")):
            (tmp / "shell" / "themes" / f"{name}.toml").write_text(
                "[variants.one]\nmode = \"dark\"\n" + "".join(f'{k} = "{colour}"\n' for k in ROLES))
        (tmp / "in").write_text("{{colors.surface.default.hex}}")
        (tmp / "matugen.toml").write_text(f'[templates.a]\ninput_path = "{tmp}/in"\noutput_path = "{tmp}/out"\n')
        os.mkfifo(tmp / "pipe")
        (tmp / "wall.png").write_bytes(b"\x89PNG\r\n\x1a\ndata")
        # matugen writes which mode it was given; the "light" one first waits until the test lets it go
        for name, body in {"awww": "exit 0", "swww": "exit 0", "notify-send": "exit 0",
                           "magick": 'cat >/dev/null; echo "1: (1,2,3) #010203 x"',
                           "matugen": 'case "$*" in *"--mode light"*) echo held; read -r _ <"$DIR/pipe" ;; esac\n'
                                      'echo "$4" >"$DIR/out"'}.items():
            (tmp / "bin" / name).write_text("#!/bin/sh\n" + body + "\n")
            (tmp / "bin" / name).chmod(0o755)
        env = {"PATH": f"{tmp / 'bin'}:{os.environ['PATH']}", "HOME": str(tmp), "DIR": str(tmp), "LANG": "C.UTF-8",
               "XDG_RUNTIME_DIR": str(tmp / "run"), "XDG_CACHE_HOME": str(tmp / "cache"),
               "THEME_SETTINGS": str(tmp / "settings.toml"), "THEME_MATUGEN_CONFIG": str(tmp / "matugen.toml")}

        def save(preset="", mode="dark"):
            (tmp / "settings.toml").write_text(f'[theme]\nthemePreset = "{preset}"\nthemeMode = "{mode}"\n'
                                               f'pathColors = "{tmp}/colors.json"\n')

        def start(*args):
            return subprocess.Popen([sys.executable, "-I", "-B", "-u", str(tmp / "shell" / "scripts" / "theme.py"), *args],
                                    env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True)

        def waits(run):
            """True when the run waits for the lock (the kernel lists it with an arrow), False when it ended first."""
            end = time.monotonic() + 60
            while run.poll() is None and time.monotonic() < end:
                if any("->" in x and f" {run.pid} " in x for x in Path("/proc/locks").read_text().splitlines()):
                    return True
            return False

        def written():
            return (tmp / "out").read_text().strip() if (tmp / "out").exists() else None

        # an older run is busy with its colours; a theme is chosen and its run started
        save(mode="light")
        older = start(str(tmp / "wall.png"))
        line = ""
        while line != "held\n":
            line = older.stdout.readline()
            if not line:
                break
        check("the older run is busy", line == "held\n")
        save("new")
        newer = start("--preset", "new")
        waited = waits(newer)
        with open(tmp / "pipe", "w") as pipe:
            pipe.write("go\n")
        said = older.communicate(timeout=60)[0] + newer.communicate(timeout=60)[0]
        check("the newer run waits for it", waited, said)
        check("the newer theme is the one that stays", written() == "#222222", (written(), said))

        # a run that waits writes what is saved by the time it starts to write
        for what, args, first, then, want in (
                ("a theme", ("--preset", "old"), "old", "new", "#222222"),
                ("a wallpaper", (str(tmp / "wall.png"),), "old", "new", "#222222"),
                ("a theme, then Sleepytheme", ("--preset", "old"), "old", "", None)):
            (tmp / "out").unlink(missing_ok=True)
            save(first)
            with open(tmp / "run" / "sleepyshell-theme.lock", "w") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                run = start(*args)
                waited = waits(run)
                save(then)
            said = run.communicate(timeout=60)[0]
            check(f"{what}: a newer choice during the wait counts",
                  waited and run.returncode == 0 and written() == want, (waited, run.returncode, written(), said))

        # a theme named by hand is not in the settings, and still counts
        save("old")
        run = start("--preset", "new")
        said = run.communicate(timeout=60)[0]
        check("a theme named by hand is written", run.returncode == 0 and written() == "#222222", said)
        check("the shell's palette has it too",
              json.loads((tmp / "colors.json").read_text())["surface"] == "#222222")
    return bad


if __name__ == "__main__":
    sys.exit(main())
