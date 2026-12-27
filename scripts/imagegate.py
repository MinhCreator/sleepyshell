#!/usr/bin/env -S python3 -I
"""Which outside image may the shell load? Answers with a private copy of it, or with nothing.

Run by services/ImageGate.qml. Reads one JSON string per line (a file:// URL another program sent) and prints
one JSON list per line: [that URL, the path of the copy, or "" when it must not be loaded].

Qt opens and decodes an image on the thread that asks for it: a FIFO or a pipe that never sends freezes the
whole shell, and so does an SVG that names one. So the file is looked at here, off that thread, and what
passes is copied into a folder only this user can reach. The shell loads the copy: the sender cannot swap it
for something else after the check.

Passes: a regular file of at most MAX_BYTES that starts as a PNG, JPEG, GIF, WebP, BMP, ICO, XPM or AVIF, or
is an SVG that refers to nothing outside itself. The size in pixels is left to Qt, which refuses to decode
more than 256 MB.
"""
import hashlib
import json
import os
import stat
import sys
import tempfile
import zlib
from urllib.parse import unquote_to_bytes
from xml.parsers import expat

MAX_BYTES = 64 * 1024 * 1024      # a lossless screenshot of two 4K screens of noise stays under this
MAX_SVG = 4 * 1024 * 1024         # drawn, not decoded: its cost grows with its text
CACHE_BYTES = 256 * 1024 * 1024   # the folder is in memory (XDG_RUNTIME_DIR): the oldest copies go
CACHE_FILES = 200


def svg_is_closed(data):
    """An SVG with no reference to another file: Qt loads what <image> and href name while it draws."""
    seen_root = []

    def start(name, attrs):
        tag = name.rsplit(" ", 1)[-1]
        if not seen_root:
            seen_root.append(tag)
        for key, value in attrs.items():
            if key.rsplit(" ", 1)[-1] != "href" or tag == "a" or value.startswith("#"):
                continue
            if not value.startswith(("data:image/png;", "data:image/jpeg;")):
                raise ValueError("outside reference")
        if tag in ("image", "feImage") and not any(k.rsplit(" ", 1)[-1] == "href" for k in attrs):
            raise ValueError("an image with no reference this reads")

    # drawing programs declare their own short names (expat expands them, so what they hold is checked too);
    # one that stands for a file, or that builds other declarations, is not read
    def entity(_name, is_parameter, value, *_):
        if is_parameter or value is None:
            raise ValueError("entity")

    parser = expat.ParserCreate(namespace_separator=" ")
    parser.StartElementHandler = start
    parser.EntityDeclHandler = entity
    try:
        parser.Parse(data, True)
    except (expat.ExpatError, ValueError, LookupError):
        return False
    return seen_root == ["svg"]


def kind(data):
    """The extension for what the bytes are, or None."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data.startswith(b"BM"):
        return "bmp"
    if data.startswith(b"\x00\x00\x01\x00"):
        return "ico"
    if data.startswith(b"/* XPM */"):
        return "xpm"
    if data[4:12] in (b"ftypavif", b"ftypavis"):
        return "avif"
    text, ext = data, "svg"
    if data.startswith(b"\x1f\x8b"):
        unzip = zlib.decompressobj(wbits=31)
        try:
            text, ext = unzip.decompress(data, MAX_SVG + 1), "svgz"
        except zlib.error:
            return None
        if not unzip.eof or unzip.unused_data:
            return None
    if len(text) <= MAX_SVG and svg_is_closed(text):
        return ext
    return None


def read_regular(path):
    """The bytes of a regular file of a fair size, else None. Never waits for a writer."""
    # looked at before it is opened: opening some device files does something
    if not stat.S_ISREG(os.stat(path).st_mode):
        return None
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOCTTY)
    with os.fdopen(fd, "rb") as f:
        # and again on what was opened: the name may point elsewhere by now
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return None
        data = f.read(MAX_BYTES + 1)
    return data if data and len(data) <= MAX_BYTES else None


def private_folder():
    run = os.environ.get("XDG_RUNTIME_DIR", "")
    if os.path.isabs(run):
        folder = os.path.join(run, "sleepyshell-images")
        os.makedirs(folder, mode=0o700, exist_ok=True)
        info = os.lstat(folder)
        if stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077:
            return folder
    return tempfile.mkdtemp(prefix="sleepyshell-images-")


def trim(folder, keep):
    files = []
    for entry in os.scandir(folder):
        info = entry.stat(follow_symlinks=False)
        files.append((info.st_mtime_ns, info.st_size, entry.path))
    files.sort()
    total, count = sum(f[1] for f in files), len(files)
    for _, size, path in files:
        if total <= CACHE_BYTES and count <= CACHE_FILES:
            break
        if path != keep:
            os.unlink(path)
            total, count = total - size, count - 1


def copy_of(url, folder):
    if not url.startswith("file:///"):
        return ""
    path = unquote_to_bytes(url[len("file://"):].encode("utf-8", "surrogateescape"))
    if b"\0" in path:
        return ""
    data = read_regular(path)
    ext = kind(data) if data else None
    if ext is None:
        return ""
    # named by content: the same picture is one file, and a changed one gets a new URL
    dest = os.path.join(folder, hashlib.sha256(data).hexdigest()[:32] + "." + ext)
    if os.path.exists(dest):
        os.utime(dest)
    else:
        fd, part = tempfile.mkstemp(dir=folder)
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(part, dest)
    trim(folder, dest)
    return dest


def main():
    folder = private_folder()
    for line in sys.stdin:
        url = ""
        try:
            url = json.loads(line)
            copy = copy_of(url, folder)
        except (OSError, ValueError, TypeError, AttributeError):
            copy = ""
        print(json.dumps([url, copy]), flush=True)


if __name__ == "__main__":
    main()
