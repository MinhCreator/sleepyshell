#!/usr/bin/env python3
"""theme.py ends with a code of its own for each failure it knows, so the Bar and the Theme tab can say the cause.

Runs scripts/theme.py in a throwaway copy with its own HOME; awww, magick and matugen are fakes that fail on demand.
Needs python and sh. Exits 0 when every case passes.

    python3 tests/theme_exit_codes.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PNG = b"\x89PNG\r\n\x1a\ndata"
# what happens, the arguments, the fake that fails, the exit code
CASES = [
    ("a good run", ["wall.png"], "", 0),
    ("no pictures", [], "", 3),
    ("no pictures for the changer", ["--auto"], "", 3),
    ("the changer while the screen is locked", ["--auto"], "locked", 12),
    ("no wallpaper on screen", ["--palette"], "", 4),
    ("no such picture", ["gone.png"], "", 5),
    ("not a picture", ["text.png"], "", 5),
    ("an animated WebP", ["moving.webp"], "", 6),
    ("matugen fails", ["wall.png"], "matugen", 7),
    ("the settings file is damaged", ["wall.png"], "settings", 9),
    ("a file of the matugen settings is missing", ["--preset", "one"], "template", 10),
    ("the wallpaper is not set", ["wall.png"], "awww", 11),
    ("neither the wallpaper nor the colours", ["wall.png"], "awww matugen", 7),
]


def main():
    bad = 0
    with tempfile.TemporaryDirectory(prefix="themecodes-") as tmp:
        tmp = Path(tmp)
        shutil.copytree(ROOT / "scripts", tmp / "shell" / "scripts")
        for name in ("bin", "run", "walls", "proc", "shell/themes"):
            (tmp / name).mkdir(mode=0o700)
        # Hyprland's own wallpapers stand in for an empty folder: none here
        script = tmp / "shell" / "scripts" / "theme.py"
        text = script.read_text()
        assert '"/usr/share/hypr"' in text, "the fallback folder is named differently now"
        script.write_text(text.replace('"/usr/share/hypr"', f'"{tmp}/none"'))
        (tmp / "shell" / "themes" / "one.toml").write_text('[variants.one]\nmode = "dark"\nsurface = "#111111"\n')
        (tmp / "matugen.toml").write_text(f'[templates.a]\ninput_path = "{tmp}/gone"\noutput_path = "{tmp}/out"\n')
        (tmp / "wall.png").write_bytes(PNG)
        (tmp / "text.png").write_bytes(b"text")
        (tmp / "moving.webp").write_bytes(b"RIFF\0\0\0\0WEBPVP8X\x0a\0\0\0\x12data")
        fails = 'case " $FAILS " in *" ${0##*/} "*) exit 1 ;; esac\n'
        for name, body in {"awww": '[ "$1" != img ] || {\n' + fails + "}\n", "matugen": fails, "notify-send": "",
                           "magick": 'cat >/dev/null; echo "1: (1,2,3) #010203 x"\n'}.items():
            (tmp / "bin" / name).write_text("#!/bin/sh\n" + body + "exit 0\n")
            (tmp / "bin" / name).chmod(0o755)
        for what, args, fails, want in CASES:
            (tmp / "settings.toml").write_text("[theme\n" if fails == "settings" else
                                               f'[theme]\nwallpaperDir = "{tmp}/walls"\n')
            # a lock screen in the process list
            shutil.rmtree(tmp / "proc" / "77", ignore_errors=True)
            if fails == "locked":
                (tmp / "proc" / "77").mkdir()
                (tmp / "proc" / "77" / "cmdline").write_bytes(b"qs\0-p\0/x/sleepylock.qml\0")
            env = {"PATH": f"{tmp / 'bin'}:{os.environ['PATH']}", "HOME": str(tmp), "LANG": "C.UTF-8", "FAILS": fails,
                   "XDG_RUNTIME_DIR": str(tmp / "run"), "XDG_CACHE_HOME": str(tmp / "cache"),
                   "THEME_PROC": str(tmp / "proc"), "THEME_SETTINGS": str(tmp / "settings.toml"),
                   "THEME_MATUGEN_CONFIG": str(tmp / "matugen.toml")}
            done = subprocess.run([sys.executable, "-I", "-B", str(script), *args], env=env, cwd=tmp, timeout=60,
                                  stdin=subprocess.DEVNULL, capture_output=True, text=True)
            ok = done.returncode == want
            print(f"theme_exit_codes: {what}: " + ("PASS" if ok else f"FAIL {done.returncode}, not {want}: {done.stderr}"))
            bad |= not ok
    return bad


if __name__ == "__main__":
    sys.exit(main())
