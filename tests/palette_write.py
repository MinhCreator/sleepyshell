#!/usr/bin/env python3
"""The theme script's [palette] writer changes that section of a settings file and no other byte.

Runs `scripts/theme.py --write-palette FILE` on throwaway files, the palette as JSON on stdin. Needs only python.
Exits 0 when every case passes.

    python3 tests/palette_write.py
"""
import json
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NEW = {"surface": "#101010", "primary": "#ABCDEF"}
KEYS = 'surface = "#101010"\nprimary = "#ABCDEF"\n'
NOTE = "# The theme's colours, written by sleepyshell: the next theme run replaces edits made by hand\n"
results = []


def write(path, palette=NEW):
    """One run of the writer on this file, with its own empty HOME."""
    with tempfile.TemporaryDirectory(prefix="palettewrite-home-") as home:
        env = {"PATH": os.environ["PATH"], "HOME": home, "LANG": "C.UTF-8"}
        return subprocess.run([str(ROOT / "scripts" / "theme.py"), "--write-palette", str(path)], env=env, cwd=home,
                              input=palette if isinstance(palette, str) else json.dumps(palette), capture_output=True,
                              text=True, timeout=30)


def check(label, ok, detail):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + ("" if ok else f": {detail}"))
    results.append(ok)


def becomes(label, before, after, palette=NEW):
    """The file with these bytes has exactly these bytes afterwards."""
    with tempfile.TemporaryDirectory(prefix="palettewrite-") as tmp:
        path = Path(tmp) / "sleepysettings.toml"
        path.write_bytes(before.encode())
        done = write(path, palette)
        got = path.read_bytes()
        check(label, done.returncode == 0 and got == after.encode(), f"exit {done.returncode} {done.stderr!r} {got!r}")


def refused(label, before, palette=NEW, says=""):
    """Nothing is written, and one plain line says why."""
    with tempfile.TemporaryDirectory(prefix="palettewrite-") as tmp:
        path = Path(tmp) / "sleepysettings.toml"
        if before is not None:
            path.write_bytes(before)
        done = write(path, palette)
        kept = path.read_bytes() == before if before is not None else not path.exists()
        said = done.stderr.startswith("theme: palette not written: ") and done.stderr.count("\n") == 1
        check(label, done.returncode == 1 and kept and said and says in done.stderr,
              f"exit {done.returncode}, kept {kept} {done.stderr!r}")


def linked():
    """A settings file kept as a link stays one, the file it points to gets the text and is not opened up."""
    with tempfile.TemporaryDirectory(prefix="palettewrite-") as tmp:
        target = Path(tmp) / "dotfiles" / "settings.toml"
        target.parent.mkdir()
        target.write_text("")
        target.chmod(0o600)
        link = Path(tmp) / "sleepysettings.toml"
        link.symlink_to(target)
        done = write(link)
        mode = stat.S_IMODE(target.stat().st_mode)
        check("a link stays a link and its target keeps its mode",
              done.returncode == 0 and link.is_symlink() and target.read_text() == NOTE + "[palette]\n" + KEYS
              and mode == 0o600, f"exit {done.returncode} {done.stderr!r} link {link.is_symlink()} mode {mode:o}")


def main():
    becomes("appended when the file has none",
            '# mine\n[bar]\nbarHeight  =  30   # kept\n',
            '# mine\n[bar]\nbarHeight  =  30   # kept\n\n' + NOTE + '[palette]\n' + KEYS)
    becomes("replaced in place, the rest and the note line as they were",
            '# top\n[bar]\n# height\nbarHeight = 30\n\n# my colours\n[palette]   # theme\nsurface = "#000000"\n'
            'outline = "#222222"\n\n\n# about the clock\n[clock]\nx=1\n',
            '# top\n[bar]\n# height\nbarHeight = 30\n\n# my colours\n[palette]   # theme\n' + KEYS +
            '\n\n# about the clock\n[clock]\nx=1\n')
    becomes("replaced at the end of the file, a header without a line end",
            '[bar]\nbarHeight = 30\n\n[palette]', '[bar]\nbarHeight = 30\n\n[palette]\n' + KEYS)
    becomes("replaced at the end of the file, a comment below the colours stays",
            '[palette]\nsurface = "#000000"\n\n# my own note\n', '[palette]\n' + KEYS + '\n# my own note\n')
    becomes("a BOM and Windows line ends stay, and the new lines end the same way",
            '\ufeff[palette]\r\nsurface = "#000000"\r\n\r\n[bar]\r\nbarHeight = 30\r\n',
            '\ufeff[palette]\r\n' + KEYS.replace("\n", "\r\n") + '\r\n[bar]\r\nbarHeight = 30\r\n')
    becomes("appended with Windows line ends", '[bar]\r\nbarHeight = 30',
            '[bar]\r\nbarHeight = 30\r\n\r\n' + (NOTE + '[palette]\n' + KEYS).replace("\n", "\r\n"))
    becomes("appended to an empty file, without a blank line first", '', NOTE + '[palette]\n' + KEYS)
    plain = b'[bar]\nbarHeight = 30\n'
    refused("refused: a file that does not parse", b'[bar]\nbarHeight = \n', says="does not parse")
    refused("refused: a file that is not UTF-8", b'# \xff\n' + plain, says="does not parse")
    refused("refused: no file", None, says="cannot be read")
    refused("refused: a colour name", plain, {"surface": "#101010", "primary": "red"}, says="'primary'")
    refused("refused: a colour with an alpha", plain, {"surface": "#10101010"}, says="'surface'")
    refused("refused: a line end after the colour", plain, {"surface": "#101010\n"}, says="'surface'")
    refused("refused: a number", plain, {"surface": 101010}, says="'surface'")
    refused("refused: a role name that is no bare key", plain, {"a]\n[bar": "#101010"}, says="role")
    refused("refused: no roles", plain, {}, says="roles")
    refused("refused: a list", plain, "[]", says="roles")
    refused("refused: no JSON", plain, "surface = 1", says="JSON")
    # the header is a line of a text value here: writing below it would change [bar]
    refused("refused: it would change something outside the section",
            b'[bar]\nnote = """\n[palette]\n[end]"""\n', says="outside [palette]")
    # the section has a table of its own, which would stay beside the new colours
    refused("refused: the result would not be this palette", b'[palette]\n[palette.more]\nx = 1\n',
            says="[palette]")
    linked()
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
