#!/usr/bin/env python3
"""A wallpaper reaches ImageMagick only as the first raster picture of the kind its first bytes show, whatever its name says,
and an animated WebP reaches neither ImageMagick nor awww.

Runs `scripts/theme.py FILE` in a throwaway copy with its own HOME; awww, magick and matugen are fakes first on PATH,
and the magick fake records its arguments and what it got on stdin. Needs python and sh. Exits 0 when every case
passes.

    python3 tests/theme_wallpaper.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PNG = b"\x89PNG\r\n\x1a\n" + b"data"
# (file name, content, the decoder ImageMagick must be given, or None when it must not run)
CASES = [
    ("a.png", PNG, "png"),
    ("b [0] *%d@.jpg", b"\xff\xd8\xffdata", "jpeg"),
    ("c.webp", b"RIFF\0\0\0\0WEBPdata", "webp"),
    ("still.webp", b"RIFF\0\0\0\0WEBPVP8X\x0a\0\0\0\x10data", "webp"),
    ("moving.webp", b"RIFF\0\0\0\0WEBPVP8X\x0a\0\0\0\x12data", None),
    ("d.png", b"GIF89adata", "gif"),
    ("e.png", b'<svg xmlns="http://www.w3.org/2000/svg"/>', None),
    ("f.jpg", b"push graphic-context\n", None),
    ("g.webp", b'<?xml version="1.0"?><image/>', None),
]


def main():
    tmp = Path(tempfile.mkdtemp(prefix="themewall-"))
    failures = []
    try:
        shutil.copytree(ROOT / "scripts", tmp / "shell" / "scripts")
        (tmp / "bin").mkdir()
        fakes = {"awww": 'echo "$*" >>"$OUT/awww"', "swww": "exit 0", "notify-send": "exit 0", "matugen": "exit 0",
                 "magick": 'printf "%s\\n" "$@" >"$OUT/args"; cat >"$OUT/stdin"; echo "  1: (1,2,3) #010203 x"'}
        for name, body in fakes.items():
            (tmp / "bin" / name).write_text("#!/bin/sh\n" + body + "\n")
            (tmp / "bin" / name).chmod(0o755)
        env = {"PATH": f"{tmp / 'bin'}:{os.environ['PATH']}", "HOME": str(tmp), "OUT": str(tmp),
               "THEME_SETTINGS": str(tmp / "settings.toml"), "XDG_CACHE_HOME": str(tmp / "cache")}
        for name, content, decoder in CASES:
            for f in ("args", "stdin"):
                (tmp / f).unlink(missing_ok=True)
            (tmp / name).write_bytes(content)
            done = subprocess.run([sys.executable, "-I", "-B", str(tmp / "shell" / "scripts" / "theme.py"), str(tmp / name)],
                                  env=env, cwd=tmp, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                  timeout=60)
            args = (tmp / "args").read_text().splitlines() if (tmp / "args").exists() else None
            if decoder is None:
                if args is not None or done.returncode == 0:
                    failures.append(f"{name}: ImageMagick was given {args!r}, exit {done.returncode}")
                continue
            if args is None or done.returncode != 0:
                failures.append(f"{name}: not read, exit {done.returncode}: {done.stderr[-500:]}")
                continue
            # [0]: of an animated file only the first picture
            source = f"{decoder}:-[0]"
            if source not in args or any(name in a for a in args) or (tmp / "stdin").read_bytes() != content:
                failures.append(f"{name}: wanted {source} with the file on stdin, got {args!r}")
            elif "-limit" not in args[:args.index(source)]:
                failures.append(f"{name}: no resource limit before the picture: {args!r}")
        if "moving.webp" in (tmp / "awww").read_text():
            failures.append("an animated WebP was given to awww")
        # the changer goes by name: it must pass the animated one, not stop at it for ever
        walls = tmp / "walls"
        walls.mkdir()
        (walls / "a.webp").write_bytes(dict((n, c) for n, c, _ in CASES)["moving.webp"])
        (walls / "b.png").write_bytes(PNG)
        (tmp / "settings.toml").write_text(f'[theme]\nwallpaperDir = "{walls}"\nwallpaperOrder = "name"\n')
        done = subprocess.run([sys.executable, "-I", "-B", str(tmp / "shell" / "scripts" / "theme.py"), "--auto"],
                              env={**env, "THEME_PROC": str(walls)}, cwd=tmp, capture_output=True, text=True, timeout=60)
        if done.returncode != 0 or "b.png" not in (tmp / "awww").read_text().splitlines()[-1]:
            failures.append(f"the changer did not pass the animated WebP: exit {done.returncode}: {done.stderr[-500:]}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for f in failures:
        print("FAIL:", f)
    print("theme_wallpaper:", "failed" if failures else "ok")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
