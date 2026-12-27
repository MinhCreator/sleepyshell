#!/usr/bin/env -S python3 -I
"""Which outside image may the shell load? Answers with a private copy of it, or with nothing.

Run by services/ImageGate.qml. Reads one JSON string per line (a file:// URL another program sent) and prints
one JSON list per line: [that URL, the path of the copy, or "" when it must not be loaded].

Qt opens and decodes an image on the thread that asks for it: a FIFO or a pipe that never sends freezes the
whole shell, and so does an SVG that names one. So the file is looked at here, off that thread, and what
passes is copied into a folder only this user can reach. The shell loads the copy: the sender cannot swap it
for something else after the check.

Passes: a regular file of at most MAX_BYTES that starts as a PNG, JPEG, GIF, WebP, BMP, ICO, XPM or AVIF, or
is an SVG that refers to nothing outside itself and does not ask for more drawing work than MAX_WORK (a few
hundred bytes of <use> inside <use> kept Qt busy for minutes). The size in pixels is left to Qt, which refuses to decode
more than 256 MB.
"""
import base64
import hashlib
import json
import os
import re
import resource
import signal
import stat
import sys
import tempfile
import zlib
from urllib.parse import unquote_to_bytes
from xml.parsers import expat

MAX_BYTES = 64 * 1024 * 1024      # a lossless screenshot of two 4K screens of noise stays under this
MAX_SVG = 4 * 1024 * 1024         # drawn, not decoded: its cost grows with its text
MAX_WORK = 50_000                 # about one per element drawn; Qt takes some 25 ms for this many
CACHE_BYTES = 256 * 1024 * 1024   # the folder is in memory (XDG_RUNTIME_DIR): the oldest copies go
CACHE_FILES = 600                 # more than the answers ImageGate.qml keeps (500): what it names is still there
MAX_SECONDS = 5                   # for one image: the next ones wait for it
MAX_MEMORY = 1024 * 1024 * 1024   # for the whole helper

# one way to match the spaces: two in a row tried every split of them, and a 4 KB file took hours
URL = re.compile(r"url\(\s*(?:[\"']\s*)?#([^\"')]*)", re.I)
# what a reference costs beside the elements it draws again: each of these gets a picture of its own first
EXTRA = {"filter": 2500, "mask": 200, "pattern": 200}
# a picture written inside the file, in the one form Qt and this read the same way
INLINE = re.compile(r"data:image/(?:png|jpeg);base64,([A-Za-z0-9+/=\s]*)")


class Work:
    """How much an SVG draws once its references are followed: <use>, patterns, masks and markers draw their target again,
    and a target can hold references itself, so a small file can ask for billions of elements."""

    def __init__(self):
        self.parts = [[0, []]]     # own cost, and (name, times) for each reference
        self.named = {}            # id -> the parts that carry it
        self.kinds = {}            # id -> the tags that carry it
        self.open = [0]            # the part each open element counts for
        self.sheet = []            # the text of <style> elements
        self.seen = 0              # everything so far, drawn or not

    def add(self, amount):
        """Counted while the file is read: a few entities can unfold into gigabytes before its end."""
        self.parts[self.open[-1]][0] += amount
        self.seen += amount
        if self.seen > MAX_WORK:
            raise ValueError("too much to draw")

    def start(self, tag, attrs):
        # by local name, and every one of them: Qt can take another "href" or "id" than the last
        plain = [(k.rsplit(" ", 1)[-1], v) for k, v in attrs.items()]
        at = self.open[-1]
        names = [v.strip() for k, v in plain if k == "id"]
        if names:
            self.parts.append([0, []])
            self.parts[at][1].append((len(self.parts) - 1, 1))
            at = len(self.parts) - 1
        for name in names:
            self.named.setdefault(name, []).append(at)
            self.kinds.setdefault(name, set()).add(tag)
        self.open.append(at)
        # a long path or text is work as well
        self.add(1 + sum(len(v) for _, v in plain) // 50)
        # one marker is drawn at each point of the line
        points = 1 + sum(len(v) for k, v in plain if k in ("d", "points")) // 2
        for key, value in plain:
            if key == "href" and value.startswith("#"):
                self.parts[at][1].append((value[1:].strip(), 1))
            if "\\" in value and key == "style":
                raise ValueError("an escape in a style can hide a reference")
            times = points if "marker" in key or "marker" in value else 1
            self.parts[at][1] += [(target.strip(), times) for target in URL.findall(value)]

    def end(self):
        self.open.pop()

    def total(self):
        sheet = "".join(self.sheet)
        # a style sheet can hang a reference on any element: only colours may come from there
        if "\\" in sheet or any(not self.kinds.get(t.strip(), set()) <= {"linearGradient", "radialGradient"}
                                for t in URL.findall(sheet)):
            raise ValueError("a style sheet that refers to more than a gradient")
        done, busy = {}, set()

        def cost(part):
            if part in done:
                return done[part]
            if part in busy or len(busy) > 200:
                raise ValueError("references in a circle, or too deep")
            busy.add(part)
            own, refs = self.parts[part]
            for target, times in refs:
                if isinstance(target, int):
                    own += cost(target)
                    continue
                extra = max((EXTRA.get(k, 0) for k in self.kinds.get(target, ())), default=0)
                own += times * (extra + sum(cost(p) for p in self.named.get(target, ())))
                if own > MAX_WORK:
                    raise ValueError("too much to draw")
            busy.discard(part)
            done[part] = own
            return own

        return cost(0)


def inline_picture(value):
    """Is this reference a PNG or JPEG inside the file? Qt goes by the bytes, not by the type written before them: an SVG
    there is drawn as one, with references of its own."""
    found = INLINE.fullmatch(value)
    if not found:
        return False
    data = base64.b64decode("".join(found[1].split()), validate=True)    # a bad one raises a ValueError
    return data.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff"))


def svg_is_safe(data):
    """An SVG with no reference to another file (Qt loads what <image> and href name while it draws) and a bounded
    amount of drawing."""
    seen_root = []
    work = Work()
    in_style = []

    def start(name, attrs):
        tag = name.rsplit(" ", 1)[-1]
        if not seen_root:
            seen_root.append(tag)
        for key, value in attrs.items():
            if key.rsplit(" ", 1)[-1] != "href" or tag == "a" or value.startswith("#"):
                continue
            if not inline_picture(value):
                raise ValueError("outside reference")
        if tag in ("image", "feImage") and not any(k.rsplit(" ", 1)[-1] == "href" for k in attrs):
            raise ValueError("an image with no reference this reads")
        # a font inside the file goes through a font reader of its own; pictures and icons have outlines instead
        if tag in ("font", "font-face"):
            raise ValueError("a font of its own")
        work.start(tag, attrs)
        if tag == "style":
            in_style.append(tag)

    def end(name):
        work.end()
        if name.rsplit(" ", 1)[-1] == "style":
            in_style.pop()

    def text(chars):
        if in_style:
            work.sheet.append(chars)
        work.add(len(chars.strip()) // 50 + len(chars) // 1000)

    # drawing programs declare their own short names (expat expands them, so what they hold is checked too);
    # one that stands for a file, or that builds other declarations, is not read
    def entity(_name, is_parameter, value, *_):
        if is_parameter or value is None:
            raise ValueError("entity")

    # <?xml-stylesheet href="..."?> names a file, and Qt opens it; pictures need none of these lines
    def instruction(_target, _data):
        raise ValueError("a processing instruction")

    # another reader could take another alphabet for this file's bytes, and see other elements in them
    def declared(_version, encoding, _standalone):
        if encoding and encoding.lower() not in ("utf-8", "utf8", "utf-16", "us-ascii", "ascii", "iso-8859-1", "windows-1252"):
            raise ValueError("encoding")

    parser = expat.ParserCreate(namespace_separator=" ")
    parser.buffer_text = True
    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = text
    parser.EntityDeclHandler = entity
    parser.XmlDeclHandler = declared
    parser.ProcessingInstructionHandler = instruction
    try:
        parser.Parse(data, True)
        return seen_root == ["svg"] and work.total() <= MAX_WORK
    except (expat.ExpatError, ValueError, LookupError):
        return False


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
    # the length of the first box comes before the name; without a look at it "<!--ftypavif-->" passed, which is an
    # SVG to Qt, and nothing had read what it names
    if data[:2] == b"\0\0" and data[4:12] in (b"ftypavif", b"ftypavis"):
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
    if len(text) <= MAX_SVG and svg_is_safe(text):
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


def out_of_time(*_):
    raise TimeoutError


def main():
    folder = private_folder()
    resource.setrlimit(resource.RLIMIT_AS, (MAX_MEMORY, resource.getrlimit(resource.RLIMIT_AS)[1]))
    signal.signal(signal.SIGALRM, out_of_time)
    for line in sys.stdin:
        url = ""
        try:
            url = json.loads(line)
            signal.alarm(MAX_SECONDS)
            copy = copy_of(url, folder)
            signal.alarm(0)
        except (OSError, ValueError, TypeError, AttributeError, MemoryError):
            copy = ""
        finally:
            signal.alarm(0)
        print(json.dumps([url, copy]), flush=True)


if __name__ == "__main__":
    main()
