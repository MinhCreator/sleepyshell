#!/usr/bin/env python3
"""A file another program names is loaded only as a checked, private copy.

A FIFO, or an SVG that names one, froze the shell: Qt opens it on the thread that draws. Checks
scripts/imagegate.py, then runs tests/image_gate.qml headless in a throwaway copy of the shell, one case a run,
with the real card, toast and tray. Needs qs, dbus-run-session. Exits 0 when every step passes.

    python3 tests/image_gate.py
"""
import base64
import gzip
import json
import os
import select
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def png(side):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    rows = (b"\0" + b"\xff\0\0" * side) * side
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", side, side, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def svg(inner):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'width="8" height="8">{inner}</svg>').encode()


def inline(kind, data):
    return svg(f'<image href="data:image/{kind};base64,{base64.b64encode(data).decode()}"/>')


def bomb(ref, tag="g"):
    levels = "".join(f'<{tag} id="a{i}">{ref.format(i - 1) * 10}</{tag}>' for i in range(1, 10))
    return f'<{tag} id="a0"><rect/></{tag}>{levels}{ref.format(9)}'


def two_names(more):
    """The bomb again, with a second attribute of the same local name that points nowhere."""
    return svg(bomb('<use xlink:href="#a{}"' + more + "/>")).replace(b"<svg ", b'<svg xmlns:z="urn:z" ')


def entities(inner, use):
    """2 KB that a reader of the XML unfolds into gigabytes."""
    names = "".join(f'<!ENTITY e{i} "{f"&e{i - 1};" * 40}">' for i in range(1, 5))
    return (f"<!DOCTYPE svg [<!ENTITY e0 '{inner}'>{names}]>"
            f'<svg xmlns="http://www.w3.org/2000/svg">{use}</svg>').encode()


failures = []


def check(ok, what):
    print(("PASS  " if ok else "FAIL  ") + what)
    if not ok:
        failures.append(what)


def script(files, env):
    helper = ROOT / "scripts" / "imagegate.py"
    if not helper.exists():
        check(False, "scripts/imagegate.py is missing")
        return
    outside = f'<image width="8" height="8" xlink:href="{files}/fifo.png"/>'
    refused = {
        "fifo.png": None, "link-to-fifo.png": None, "folder.png": None, "missing.png": None, "text.png": b"[Desktop Entry]\n",
        "empty.png": b"", "big.png": None, "ref.svg": svg(outside), "ref.svgz": gzip.compress(svg(outside)),
        "plain-href.svg": svg(f'<image href="{files}/fifo.png"/>'), "relative.svg": svg('<image href="x.png"/>'),
        "use.svg": svg('<use xlink:href="other.svg#a"/>'),
        "file-entity.svg": b'<!DOCTYPE svg [<!ENTITY a SYSTEM "file:///etc/passwd">]><svg>&a;</svg>',
        "hidden.svg": f"<!DOCTYPE svg [<!ENTITY a '<image href=\"{files}/fifo.png\"/>'>]><svg>&a;</svg>".encode(),
        "nested.svg": svg('<image href="data:image/svg+xml;base64,PHN2Zy8+"/>'), "page.svg": b"<html><svg/></html>",
        # Qt would draw these for minutes: 10^9 squares in 2 KB, by <use>, by nested patterns and by markers
        "bomb.svg": svg(bomb('<use xlink:href="#a{}"/>')), "bomb.svgz": gzip.compress(svg(bomb('<use xlink:href="#a{}"/>'))),
        "patterns.svg": svg(bomb('<rect fill="url(#a{})"/>', "pattern")),
        "markers.svg": svg(bomb('<path style="marker-mid: url( \'#a{}\' )" d="M0 0L1 1L2 2L3 3"/>', "marker")),
        "filters.svg": svg('<filter id="f"/>' + '<rect filter="url(#f)"/>' * 2000),
        "circle.svg": svg('<g id="a"><use href="#a"/></g>'),
        "sheet.svg": svg('<style>rect{mask:url(#m)}</style><mask id="m"/><rect/>'),
        "escape.svg": svg('<g id="m"/><rect style="mask:u\\72l(#m)"/>'),
        # Qt looks at the bytes, not at the name: each of these is an SVG to it
        "comment.avif": b"<!--ftypavif-->" + svg(outside), "comment.avifs": b"<!--ftypavis-->" + svg(outside),
        "second-href.svg": two_names(' z:href="#none"'), "second-id.svg": svg(bomb('<use xlink:href="#a{}"/>')).replace(b'">', b'" z:id="none">').replace(b"<svg ", b'<svg xmlns:z="urn:z" '),
        "spaces.svgz": gzip.compress(svg(f'<rect fill="url({" " * 4_000_000}"/>')),
        "entity-elements.svgz": gzip.compress(entities("<g/>" * 100, "&e4;")),
        "entity-text.svgz": gzip.compress(entities("x" * 4000, "<text>&e4;</text>")),
        "entity-space.svgz": gzip.compress(entities(" " * 4000, "<g>&e4;</g>")),
        "entity-attribute.svgz": gzip.compress(entities("x" * 4000, '<rect class="&e4;"/>')),
        "encoding.svg": b'<?xml version="1.0" encoding="utf-7"?>' + svg("<rect/>"),
        # Qt opens the style sheet that a line above the drawing names
        "sheet-line.svg": f'<?xml-stylesheet type="text/css" href="{files}/fifo.png"?>'.encode() + svg("<rect/>"),
        "sheet-inside.svg": svg(f'<?xml-stylesheet type="text/css" href="{files}/fifo.png"?><rect/>'),
        # Qt looks at the bytes of a picture inside the file as well, not at the type it is given
        "inline-svg.svg": inline("png", svg(outside)), "inline-svgz.svg": inline("jpeg", gzip.compress(svg(outside))),
        "inline-comment.svg": inline("png", b"<!--\x89PNG-->" + svg(outside)),
        "inline-twice.svg": inline("png", png(8)).replace(b'"/></svg>', b"base64," + base64.b64encode(svg(outside)) + b'"/></svg>'),
        "inline-plain.svg": svg('<image href="data:image/png;,AAAA"/>'),
        "font.svg": svg('<font id="f"><font-face font-family="X"/></font>'),
    }
    passing = {
        "good #.png": png(8), "shape.svg": svg('<defs><rect id="r" width="8" height="8"/></defs><use href="#r"/>'),
        "packed.svgz": gzip.compress(svg("<rect width='8' height='8'/>")),
        "inline.svg": inline("png", png(8)).replace(b"</svg>", b'<a href="https://example.org"/></svg>'),
        "inline-lines.svg": inline("png", png(8)).replace(b"base64,", b"base64,\n  "),
        "inline-jpeg.svg": inline("jpeg", b"\xff\xd8\xff\xe0rest"),
        "drawn.svg": b'<!DOCTYPE svg [<!ENTITY st "fill:#000">]><svg><rect style="&st;"/></svg>',
        "sheet-gradient.svg": svg('<style>.a{fill:url(#g)}</style><linearGradient id="g"/><rect class="a"/>'),
        "used-often.svg": svg('<g id="r"><rect/></g>' + '<use href="#r"/>' * 500 + '<rect filter="url(#f)"/><filter id="f"/>'),
        "two-spaces.svg": svg('<g xml:space="preserve" space="x"><rect fill="url( \'#g\' )"/></g><linearGradient id="g"/>'),
        "still.avif": b"\0\0\0\x20ftypavif rest",
        "photo.jpg": b"\xff\xd8\xff\xe0rest", "moving.gif": b"GIF89a rest",
    }
    for name, data in (refused | passing).items():
        if data is not None:
            (files / name).write_bytes(data)
    (files / "link-to-fifo.png").symlink_to(files / "fifo.png")
    (files / "folder.png").mkdir()
    with open(files / "big.png", "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.truncate(65 * 1024 * 1024)

    read_end, write_end = os.pipe()
    gate = subprocess.Popen(["python3", "-I", str(helper)], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            text=True, pass_fds=(read_end,))

    def ask(url):
        gate.stdin.write(json.dumps(url) + "\n")
        gate.stdin.flush()
        # a helper that is still busy keeps every later image waiting
        if not select.select([gate.stdout], [], [], 8)[0]:
            gate.kill()
            raise SystemExit(f"FAIL  no answer within 8 s: {url}")
        return json.loads(gate.stdout.readline())[1]

    url = lambda path: "file://" + str(path).replace("%", "%25").replace("#", "%23")
    for name in refused:
        check(ask(url(files / name)) == "", f"refused: {name}")
    for bad in (f"/proc/self/fd/{read_end}", "/proc/self/fd/0", "/proc/self/status", "/dev/zero", "/dev/stdin",
                str(files / "good #.png") + "%00.png"):
        check(ask("file://" + bad) == "", f"refused: {bad.replace(str(files), '...')}")
    check(ask("https://example.org/a.png") == "", "refused: a web address")
    copies = {name: ask(url(files / name)) for name in passing}
    for name, copy in copies.items():
        check(copy != "" and Path(copy).read_bytes() == passing[name], f"passes: {name}")
    copy = Path(copies["good #.png"])
    check(copy.parent.stat().st_mode & 0o077 == 0 and copy.parent.parent == Path(env["XDG_RUNTIME_DIR"]),
          "the copies are in a private folder of the runtime folder")
    # swapped after the check: what was answered still holds the picture
    (files / "good #.png").unlink()
    os.mkfifo(files / "good #.png")
    check(copy.is_file() and copy.read_bytes() == passing["good #.png"], "the copy outlives a swap for a FIFO")
    check(ask(url(files / "good #.png")) == "", "asked again, the swapped file is refused")
    (files / "good #.png").unlink()
    (files / "good #.png").write_bytes(passing["good #.png"])
    gate.stdin.close()
    gate.wait(timeout=30)
    os.close(read_end)
    os.close(write_end)


def harness(tmp, files, env):
    shell = tmp / "shell"
    shell.mkdir()
    for name in ("services", "components", "themes", "scripts", "sleepybar"):
        shutil.copytree(ROOT / name, shell / name)
    shutil.copy(ROOT / "Theme.qml", shell / "Theme.qml")
    shutil.copy(ROOT / "tests" / "image_gate.qml", shell / "shell.qml")
    (files / "ref.svg").write_bytes(svg(f'<image width="8" height="8" xlink:href="{files}/fifo.png"/>'))
    (files / "good #.png").write_bytes(png(8))
    cases = ("card-fifo", "toast-fifo", "card-svg", "card-traversal", "card-preview", "card-good", "tray-fifo",
             "tray-file", "tray-good", "many")
    for case in cases:
        try:
            # the timeout only fails the test: the harness reports on a signal
            out = subprocess.run(["dbus-run-session", "--", "timeout", "20", "qs", "--no-color", "-p", str(shell / "shell.qml")],
                                 env=env | {"GATETEST_CASE": case}, timeout=30, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True).stdout
        except subprocess.TimeoutExpired:
            out = ""
        shown = [line.split("GATETEST ", 1)[1] for line in out.splitlines() if "GATETEST " in line]
        if not shown:
            check(False, f"{case}: the shell froze or said nothing\n{out}")
            continue
        shown = json.loads(shown[0])
        if case.endswith("good"):
            # the card shows the icon and the preview
            wanted = 2 if case == "card-good" else 1
            ok = len(shown) == wanted and all("/sleepyshell-images/" in s for s in shown)
            check(ok, f"{case}: shows the copy {shown}")
        else:
            check(shown == [], f"{case}: shows no file {shown}")


def main():
    tmp = Path(tempfile.mkdtemp(prefix="gatetest-"))
    try:
        files = tmp / "files"
        files.mkdir()
        os.mkfifo(files / "fifo.png")
        # nothing of the running session: no display, its own bus, home and runtime folder
        env = {"PATH": os.environ["PATH"], "LANG": "C.UTF-8", "QT_QPA_PLATFORM": "offscreen", "GATETEST_DIR": str(files)}
        for var, name in (("HOME", "home"), ("XDG_RUNTIME_DIR", "run"), ("XDG_CONFIG_HOME", "home/config"),
                          ("XDG_CACHE_HOME", "home/cache"), ("XDG_STATE_HOME", "home/state"),
                          ("XDG_DATA_HOME", "home/data")):
            (tmp / name).mkdir(mode=0o700, parents=True, exist_ok=True)
            env[var] = str(tmp / name)
        script(files, env)
        for name in ("ref.svg", "good #.png"):
            (files / name).unlink(missing_ok=True)
        harness(tmp, files, env)
        print(f"image_gate: {len(failures)} failures")
        return 1 if failures else 0
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    sys.exit(main())
