#!/usr/bin/env python3
"""One name that is not UTF-8 does not empty a list or stop a script: an icon theme's folder, a font, the default app,
the wallpaper on screen, a mounted disk.

Runs the scripts of a throwaway copy with their own HOME; every outside program is a fake first on PATH. Needs python
and sh. Exits 0 when every case passes.

    python3 tests/names_not_utf8.py
"""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BAD = b"bad\xff"
INDEX = "[Icon Theme]\nName=Good\nDirectories=places\n[places]\nSize=48\n"
# what each fake prints; \377 is the byte that no UTF-8 text has
FAKES = {
    "gsettings": r"printf 'bad\377\n'",
    "fc-list": r"printf 'Good Sans\nbad\377\n'",
    "xdg-mime": r"printf 'bad\377.desktop\n'",
    "awww": r"""[ "$1" != query ] || printf ': DP-1: 1x1, scale: 1, currently displaying: image: %s\n' "$WALL" """,
    "magick": r"cat >/dev/null; printf 'bad\377\n' >&2; echo '  1: (1,2,3) #010203 x'",
    "matugen": 'echo "$*" >"$HOME/matugen.log"',
}


def mounts(tmp):
    """The disks sysinfo.py finds when another user's disk has such a name, or one Python counts as a line's end."""
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT / "scripts"))
    import sysinfo
    odd = [os.fsencode(tmp) + b"/" + BAD, os.fsencode(tmp) + b"/line\x0cbreak"]
    for d in odd:
        os.mkdir(d)
    table = tmp / "mounts"
    table.write_bytes(b"".join(b"/dev/fake%d %s ext4 rw 0 0\n" % (i, d) for i, d in enumerate(odd)) + b"/dev/fake9 / ext4 rw 0 0\n")
    sysinfo.open = lambda path, *a, **k: io.open(table if path == "/proc/mounts" else path, *a, **k)
    found = [d["mount"] for d in sysinfo.disks()]
    return sorted(found) == sorted(["/"] + [os.fsdecode(d) for d in odd]), found


def main():
    tmp = Path(tempfile.mkdtemp(prefix="notutf8-"))
    failures = []
    try:
        shutil.copytree(ROOT / "scripts", tmp / "shell" / "scripts")
        (tmp / "bin").mkdir()
        for name, body in FAKES.items():
            (tmp / "bin" / name).write_text("#!/bin/sh\n" + body + "\n")
            (tmp / "bin" / name).chmod(0o755)
        for folder in (b"good", BAD):
            d = os.path.join(os.fsencode(tmp), b"icons", folder)
            os.makedirs(os.path.join(d, b"places"))
            Path(os.fsdecode(d), "index.theme").write_text(INDEX)
        wall = os.path.join(os.fsencode(tmp), BAD + b".png")
        Path(os.fsdecode(wall)).write_bytes(b"\x89PNG\r\n\x1a\n")
        env = {"PATH": f"{tmp / 'bin'}:{os.environ['PATH']}", "HOME": str(tmp), "LANG": "C.UTF-8", "WALL": wall,
               "APPEARANCE_ICON_DIRS": str(tmp / "icons"), "THEME_SETTINGS": str(tmp / "settings.toml")}

        def script(name, *args):
            return subprocess.run([sys.executable, "-I", "-B", str(tmp / "shell" / "scripts" / name), *args], env=env,
                                  cwd=tmp, stdin=subprocess.DEVNULL, capture_output=True, timeout=30)

        for name, arg, right in (
                ("appearance.py", "icons", lambda d: [i["id"] for i in d["icons"]] == ["good"]),
                ("appearance.py", "fonts", lambda d: "Good Sans" in d["fonts"]),
                ("appearance.py", "state", lambda d: d["available"]["gsettings"]),
                ("defaultapps.py", "scan", lambda d: len(d["categories"]) == 8)):
            done = script(name, arg)
            try:
                ok = right(json.loads(done.stdout))
            except ValueError:
                ok = False
            if not ok:
                failures.append(f"{name} {arg}: {done.stdout[-200:]!r} {done.stderr[-200:]!r}")
        done = script("theme.py", "--palette")
        if done.returncode != 0 or not (tmp / "matugen.log").exists():
            failures.append(f"theme.py --palette: exit {done.returncode}: {done.stderr[-300:]!r}")
        try:
            ok, said = mounts(tmp)
        except ValueError as exc:
            ok, said = False, exc
        if not ok:
            failures.append(f"sysinfo.py: the disks: {said!r}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for f in failures:
        print("FAIL:", f)
    print("names_not_utf8:", "failed" if failures else "ok")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
