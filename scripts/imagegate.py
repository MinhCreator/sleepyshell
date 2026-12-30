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
hundred bytes of <use> inside <use>, or of a line in very short dashes, kept Qt busy for minutes) nor for buffers
larger than MAX_AREA. That is measured for an icon: nothing may show an SVG much larger. A JPEG has at most
MAX_SCANS scans, a PNG at most MAX_TEXT of text, and the pictures inside an SVG at most MAX_PIXELS. The size of any other
picture is left to Qt, which refuses to decode
more than 256 MB.
"""
import base64
import hashlib
import json
import math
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
# a progressive JPEG is drawn once more for each of its scans: cameras and programs write 1 to about 20, and 1500 of
# them, a few hundred bytes each, kept Qt busy for 22 s
MAX_SCANS = 100
# the texts in a PNG, unzipped: Qt keeps all of them. A title or the settings of the program that made it take
# kilobytes; 60 zipped texts of 8 MB fit in 462 KB and took 1.1 GB
MAX_TEXT = 8 * 1024 * 1024
# of all pictures inside one SVG: Qt keeps each of them unpacked, in 4 to 8 bytes a pixel. Two 4K screens are 17
# million; nine flat ones of 64 million fit in 2 MB and took 2.3 GB
MAX_PIXELS = 32_000_000
# one is about 60 microseconds of Qt's time for an icon 80 pixels wide, the 40 of a card on a screen at 200%: some 3 s
# in all. The icon with the most points among 135,000 of the common themes has 16,000 numbers in its paths
MAX_WORK = 50_000
# how much larger than the picture the things in it may be, in area, once Qt needs a buffer as large as they are: icons
# hold shapes that stick out, or leftovers beside the picture. At 100 times a buffer takes some 3 MB
MAX_AREA = 100
CACHE_BYTES = 256 * 1024 * 1024   # the folder is in memory (XDG_RUNTIME_DIR): the oldest copies go
CACHE_FILES = 600                 # more than the answers ImageGate.qml keeps (500): what it names is still there
MAX_SECONDS = 5                   # for one image: the next ones wait for it
MAX_MEMORY = 1024 * 1024 * 1024   # for the whole helper

# one way to match the spaces: two in a row tried every split of them, and a 4 KB file took hours
URL = re.compile(r"url\(\s*(?:[\"']\s*)?#([^\"')]*)", re.I)
# what a reference costs beside the elements it draws again: each of these gets a picture of its own first
EXTRA = {"filter": 2500, "mask": 200, "pattern": 200}
# and a filter works through every pixel of that picture once for each of its steps; a blur is the slowest of them
BLUR, STEP = 2500, 800
# one dash of a dashed line is a shape of its own; wide ones that overlap are far slower than this
DASH = 20
# a group with an opacity of its own is drawn beside the picture first, and letters are far slower than a shape
LAYER, LETTERS = 5, 3
# pixels of a picture inside the file that Qt goes through in the time of one, each time it draws it
PIXELS = 1_500_000
SHAPES = {"path", "line", "polyline", "polygon", "rect", "circle", "ellipse"}
NUMBER = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
COMMAND = re.compile(r"([MmLlHhVvCcSsQqTtAaZz])([^MmLlHhVvCcSsQqTtAaZz]*)")
# how often each measure of a box, a circle or an ellipse goes into the line around it, at most
AROUND = {"width": 2, "height": 2, "r": 8, "rx": 4, "ry": 4}
# what these hold is drawn only where something refers to it
ASIDE = {"defs", "clipPath", "symbol", "pattern", "mask", "marker", "filter"}
BUFFERS = ("filter", "mask", "pattern")
TRANSFORM = re.compile(r"[\s,]*(matrix|translate|scale|rotate|skewX|skewY)\s*\(([^()]*)\)")
SAME = (1, 0, 0, 1, 0, 0)
TAKES = {"m": 2, "l": 2, "h": 1, "v": 1, "c": 6, "s": 4, "q": 4, "t": 2, "a": 7}
PNG, JPEG = b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff"
# what follows a byte FF in a JPEG, unless it is a 0 (then the FF is part of the picture)
MARKER = re.compile(rb"\xff+([^\x00\xff])", re.S)
# a picture written inside the file, in the one form Qt and this read the same way
INLINE = re.compile(r"data:image/(?:png|jpeg);base64,([A-Za-z0-9+/=\s]*)")


def dash_size(value):
    """How long one round of a dash pattern is: 0 for an unbroken line, None when the value names no pattern."""
    value = value.strip().lower()
    if value == "none":
        return 0
    parts = re.split(r"[ \t\r\n]*,[ \t\r\n]*|[ \t\r\n]+", value)
    if all(NUMBER.fullmatch(p) and float(p) >= 0 for p in parts):
        return sum(map(float, parts))
    # with a unit or a word in it Qt may stop reading halfway: the finest dash it could find
    sizes = [abs(float(n)) for n in NUMBER.findall(value)]
    return min((n for n in sizes if n), default=0) if sizes else None


def style_dashes(text):
    """The dash patterns that a style attribute or a style sheet sets."""
    text = text.lower()
    found = re.findall(r"stroke-dasharray\s*:([^;}]*)", text)
    if len(found) != text.count("dasharray") or any("/" in v for v in found):
        raise ValueError("a dash pattern this cannot read")
    return [size for size in map(dash_size, found) if size is not None]


def path_length(d, corners=None):
    """No less than the length of a path: a curve is never longer than the line through its control points. Fills corners,
    when given, with points that the path stays between."""
    at = first = control = 0j
    length, before = 0, ""
    for command, rest in COMMAND.findall(d):
        letter, words = command.lower(), NUMBER.findall(rest)
        if letter == "z":
            length += abs(at - first)
            at, before = first, "z"
            continue
        size = TAKES[letter]
        # flags may be written without a space after them: then this reads other numbers than Qt
        if letter == "a" and (len(words) % 7 or not {*words[3::7], *words[4::7]} <= {"0", "1"}):
            return math.inf
        for i in range(0, len(words) - size + 1, size):
            n = [float(w) for w in words[i:i + size]]
            base = at if command == letter else 0j
            if letter == "h":
                points = [complex(base.real + n[0], at.imag)]
            elif letter == "v":
                points = [complex(at.real, base.imag + n[0])]
            else:
                points = [base + complex(x, y) for x, y in zip(n[-size % 2::2], n[1 + size % 2::2])]
            if letter == "a":
                points = points[-1:]
                length += 7 * (abs(n[0]) + abs(n[1]) + abs(points[0] - at))
                if corners is not None:
                    far = abs(points[0] - at)
                    # the longer way round leaves its two ends by more than their distance
                    far = 2 * max(far, abs(n[0]), abs(n[1])) if n[4] else far
                    corners += [at - complex(far, far), at + complex(far, far)]
            elif letter in ("s", "t"):
                # its first control point is the last one mirrored
                points.insert(0, 2 * at - control if before in (("c", "s") if letter == "s" else ("q", "t")) else at)
            if letter == "m" and i == 0:
                at = first = points[0]
            for point in points:
                length += abs(point - at)
                at = point
            if corners is not None:
                corners += points
            control = points[-2] if len(points) > 1 else at
            before = letter
    return length


def outline(tag, attrs):
    """No less than the length of the line around a shape."""
    length, ends = 0, {"x": [], "y": []}
    for key, value in attrs:
        if key == "d":
            length += path_length(value)
        elif key == "points":
            length += path_length(f"M{value}z")
        elif key in AROUND or key in ("x1", "y1", "x2", "y2"):
            number = value.strip().removesuffix("px")
            # another unit, or a part of the picture: this does not know how long that is
            size = float(number) if NUMBER.fullmatch(number) else math.inf
            if key in AROUND:
                length += AROUND[key] * abs(size)
            else:
                ends[key[0]].append(size)
    if tag == "line":
        # an end that is not given is at 0
        length += sum(max(e) - min(e) for e in (e if len(e) > 1 else [*e, 0] for e in ends.values()))
    return length


def prop(attrs, name):
    """What an element sets for a property, as an attribute or in its style."""
    found = [v for k, v in attrs if k == name]
    for style in (v for k, v in attrs if k == "style"):
        found += re.findall(rf"(?<![-\w]){name}\s*:([^;]*)", style, re.I)
    return [v.strip() for v in found]


def then(m, n):
    """The matrix that does n and after it m."""
    a, b, c, d, e, f = m
    return (a * n[0] + c * n[1], b * n[0] + d * n[1], a * n[2] + c * n[3], b * n[2] + d * n[3],
            a * n[4] + c * n[5] + e, b * n[4] + d * n[5] + f)


def matrix_of(text):
    """The matrix of a transform attribute. A ValueError when this cannot read it."""
    m, at = SAME, 0
    while found := TRANSFORM.match(text, at):
        n, at = [float(w) for w in NUMBER.findall(found[2])], found.end()
        name = found[1]
        if len(n) not in {"matrix": (6,), "translate": (1, 2), "scale": (1, 2), "rotate": (1, 3)}.get(name, (1,)):
            raise ValueError("a transform")
        if name == "translate":
            n = [1, 0, 0, 1, *n, 0][:6]
        elif name == "scale":
            n = [n[0], 0, 0, n[-1], 0, 0]
        elif name == "rotate":
            turn, x, y = math.radians(n[0]), *(n[1:] or (0, 0))
            c, s = math.cos(turn), math.sin(turn)
            n = [c, s, -s, c, x - c * x + s * y, y - s * x - c * y]
        elif name != "matrix":
            slope = math.tan(math.radians(n[0]))
            n = [1, 0, slope, 1, 0, 0] if name == "skewX" else [1, slope, 0, 1, 0, 0]
        m = then(m, n)
    if text[at:].strip(" ,\t\r\n") not in ("", "none"):
        raise ValueError("a transform")
    return m


class Area:
    """How large the things in an SVG are beside the picture. Qt draws a filter, a mask, a pattern and a group with an
    opacity in a buffer as large as they are, also where that is outside the picture: a few of them took gigabytes and
    minutes. Read only when a file has one of them; what this cannot read is refused then."""

    def __init__(self):
        self.buffers = False       # is there a group with an opacity?
        self.unread = False        # is there something this cannot measure?
        self.picture = None        # the attributes of the outermost element
        self.open = [SAME]         # from each open element to the part it is in
        self.pens = [("1", "12")]  # the line width and the letter size of each open element
        self.things = []           # [part, matrix, tag, attributes, line width, letter size, number of letters]
        self.placed = {}           # part -> (part or name, matrix) of what is drawn in it
        self.region = 1            # the largest filter, mask or pattern, beside the shape it is for
        self.stroked = False
        self.miter = 4

    def start(self, tag, attrs, outer, part):
        """part is a new one when it is not outer."""
        if self.picture is None:
            self.picture = attrs
        elif tag in ("svg", "symbol", "marker", "pattern") and prop(attrs, "viewBox") or tag == "set" or tag.startswith("animate"):
            self.unread = True
        # a comment may stand between a name and its value
        if any(k == "style" and "/*" in v for k, v in attrs):
            self.buffers = self.unread = True
        self.unread |= bool(prop(attrs, "font"))
        opacity = prop(attrs, "opacity")
        if tag not in SHAPES and tag != "stop" and any(v not in ("1", "1.0") for v in opacity):
            self.buffers = True
        own = SAME
        try:
            for text in prop(attrs, "transform") + prop(attrs, "patternTransform"):
                own = then(own, matrix_of(text))
        except ValueError:
            self.unread = True
        here = then(self.open[-1], own)
        if part != outer:
            if tag not in ASIDE:
                self.placed.setdefault(outer, []).append((part, self.open[-1]))
            here = own
        self.open.append(here)
        self.pens.append(((prop(attrs, "stroke-width") or self.pens[-1][:1])[-1], (prop(attrs, "font-size") or self.pens[-1][1:])[-1]))
        self.stroked |= any(v != "none" for v in prop(attrs, "stroke"))
        for v in prop(attrs, "stroke-miterlimit"):
            self.miter = max(self.miter, self.size(v))
        if tag in SHAPES or tag in BUFFERS or tag in ("image", "text", "tspan", "textArea"):
            self.things.append([part, here, tag, attrs, *self.pens[-1], 0])

    def refer(self, part, target, attrs=None):
        here = self.open[-1]
        if attrs is not None:      # a <use> moves what it shows
            x, y = (sum(self.size(v) for v in prop(attrs, k)) for k in ("x", "y"))
            here = then(here, (1, 0, 0, 1, x, y))
        self.placed.setdefault(part, []).append((target, here))

    def letters(self, count):
        if self.things and self.things[-1][2] in ("text", "tspan", "textArea"):
            self.things[-1][6] += count

    def end(self):
        self.open.pop()
        self.pens.pop()

    def size(self, text, whole=None):
        number = text.strip().removesuffix("px")
        if whole and number.endswith("%") and NUMBER.fullmatch(number[:-1]):
            return float(number[:-1]) / 100 * whole
        if not NUMBER.fullmatch(number) or not math.isfinite(float(number)):
            self.unread = True
            return 0
        return float(number)

    def corners(self, tag, attrs, pen, font, letters, whole):
        """Points in its own measure that a thing stays between."""
        def get(name, default=0.0):
            return max((self.size(v, whole) for v in prop(attrs, name)), key=abs, default=default)

        points = []
        if tag in BUFFERS:
            if any(v != "userSpaceOnUse" for v in prop(attrs, tag + "Units")) or not prop(attrs, tag + "Units"):
                sides = [max((self.size(v, 1) for v in prop(attrs, k)), default=1.2) for k in ("width", "height")]
                self.region = max(self.region, sides[0] * sides[1])
                return []
        if tag in ("circle", "ellipse"):
            x, y = get("cx"), get("cy")
            rx, ry = abs(get("r")) + abs(get("rx")), abs(get("r")) + abs(get("ry"))
            points = [complex(x - rx, y - ry), complex(x + rx, y + ry)]
        elif tag == "line":
            points = [complex(get("x1"), get("y1")), complex(get("x2"), get("y2"))]
        elif tag in ("path", "polyline", "polygon"):
            for key, value in attrs:
                if key in ("d", "points") and not path_length(value if key == "d" else f"M{value}z", points) < math.inf:
                    self.unread = True
        else:
            x, y = get("x"), get("y")
            points = [complex(x, y), complex(x + get("width"), y + get("height"))]
        pad = abs(self.size(pen, whole)) * self.miter / 2 if self.stroked and tag not in BUFFERS else 0
        wide = high = pad
        if letters:
            high += 2 * abs(self.size(font))
            wide += letters * abs(self.size(font))
        return [p + complex(i * wide, i * high) for p in points for i in (-1, 1)]

    def check(self, sheet, named, kinds):
        """A ValueError when something that needs a buffer may be too large."""
        sheet = re.sub(r"/\*.*?\*/", "", sheet, flags=re.S)
        found = set().union(*kinds.values())
        if not (self.buffers or found & set(BUFFERS) or re.search(r"(?<![-\w])opacity", sheet)):
            return
        if re.search(r"transform|miterlimit|\bfont\s*:", sheet):
            self.unread = True
        pens, fonts = (max((abs(self.size(v)) for v in re.findall(name + r"\s*:([^;}]*)", sheet)), default=0)
                       for name in ("stroke-width", "font-size"))
        self.stroked |= "stroke" in sheet
        box = [n for v in prop(self.picture, "viewBox") for n in map(float, NUMBER.findall(v))]
        if not box:
            box = [0, 0, *(self.size(v) for k in ("width", "height") for v in prop(self.picture, k))]
        # with no size at all the picture is as large as what is in it
        whole = max(box[2:], default=0)
        if len(box) not in (2, 4) or len(box) == 4 and min(box[2:]) <= 0:
            raise ValueError("a picture of no size")
        boxes = {}
        for part, matrix, tag, attrs, pen, font, letters in self.things:
            points = self.corners(tag, attrs, pen, font, letters, whole)
            if pens and points:
                points = [p + i * complex(pens, pens) * self.miter / 2 for p in points for i in (-1, 1)]
            if fonts and letters:
                points = [p + i * complex(letters * fonts, 2 * fonts) for p in points for i in (-1, 1)]
            self.join(boxes, part, matrix, points)
        done = set()

        # references in a circle were refused before this
        def box_of(part):
            if part not in done:
                done.add(part)
                for target, matrix in self.placed.get(part, ()):
                    for p in [target] if isinstance(target, int) else named.get(target, ()):
                        self.join(boxes, part, matrix, box_of(p))
            return boxes.get(part, [])

        ends = box_of(0)
        if ends and len(box) == 4:
            size = ends[1] - ends[0]
            if not size.real * size.imag * self.region <= MAX_AREA * box[2] * box[3]:
                raise ValueError("larger than the picture")
        if self.unread:
            raise ValueError("a size this cannot read")

    def join(self, boxes, part, m, points):
        """Make the box of a part, two opposite corners, large enough for these points."""
        if points:
            x0, x1 = min(p.real for p in points), max(p.real for p in points)
            y0, y1 = min(p.imag for p in points), max(p.imag for p in points)
            all_ = [complex(m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]) for x in (x0, x1) for y in (y0, y1)]
            all_ += boxes.get(part, [])
            self.unread |= not all(math.isfinite(n) for p in all_ for n in (p.real, p.imag))
            boxes[part] = [complex(min(p.real for p in all_), min(p.imag for p in all_)),
                           complex(max(p.real for p in all_), max(p.imag for p in all_))]


class Work:
    """How much an SVG draws once its references are followed: <use>, patterns, masks and markers draw their target again,
    and a target can hold references itself, so a small file can ask for billions of elements."""

    def __init__(self):
        self.parts = [[0, []]]     # own cost, and (name, times) for each reference
        self.named = {}            # id -> the parts that carry it
        self.kinds = {}            # id -> the tags that carry it
        self.open = [0]            # the part each open element counts for
        self.filters = [None]      # the part of the filter each open element is in
        self.steps = {}            # the part of a filter -> what its steps cost
        self.dashes = [0]          # the dash pattern each open element draws with
        self.shapes = []           # (part, tag, dash pattern, attributes) of each shape
        self.anywhere = []         # dash patterns that any shape may get
        self.words = False         # is there text?
        self.area = Area()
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
        outer = at
        if names or tag in ASIDE:
            self.parts.append([0, []])
            self.parts[at][1].append((len(self.parts) - 1, 1))
            at = len(self.parts) - 1
        for name in names:
            self.named.setdefault(name, []).append(at)
            self.kinds.setdefault(name, set()).add(tag)
        self.open.append(at)
        self.filters.append(at if tag == "filter" else self.filters[-1])
        if tag.startswith("fe") and self.filters[-1] is not None:
            step = BLUR if tag == "feGaussianBlur" else STEP
            self.steps[self.filters[-1]] = self.steps.get(self.filters[-1], 0) + step
        self.dash(tag, plain, at)
        self.area.start(tag, plain, outer, at)
        # a long text is work as well, and each point of a path far more: a line right across the picture for each
        self.add(1 + sum(len(v) for _, v in plain) // 50
                 + sum(len(NUMBER.findall(v)) for k, v in plain if k in ("d", "points"))
                 + (LETTERS if tag in ("text", "tspan", "textArea") else 0)
                 + (LAYER if tag not in SHAPES and prop(plain, "opacity") else 0))
        # one marker is drawn at each point of the line
        points = 1 + sum(len(v) for k, v in plain if k in ("d", "points")) // 2
        for key, value in plain:
            if key == "href" and value.startswith("#"):
                self.parts[at][1].append((value[1:].strip(), 1))
                if tag == "use":
                    self.area.refer(at, value[1:].strip(), plain)
            if "\\" in value and key == "style":
                raise ValueError("an escape in a style can hide a reference")
            times = points if "marker" in key or "marker" in value else 1
            for target in URL.findall(value):
                self.parts[at][1].append((target.strip(), times))
                self.area.refer(at, target.strip())
                # a marker is drawn in the width of the line and turned along it
                self.area.unread |= "marker" in key or bool(re.search(r"marker[\w-]*\s*:[^;]*url", value, re.I))

    def dash(self, tag, plain, at):
        own = []
        for key, value in plain:
            if key == "stroke-dasharray":
                own.append(dash_size(value))
            elif key == "style":
                own += style_dashes(value)
        own = [size for size in own if size is not None]
        # of two the finer one; an element without its own takes that of the one around it
        size = min(filter(None, own), default=0) if own else self.dashes[-1]
        self.dashes.append(size)
        if tag in SHAPES:
            self.shapes.append((at, tag, size, plain))
        elif tag == "use" and size:
            self.anywhere.append(size)
        elif tag in ("text", "tspan", "textArea"):
            self.words = True
            if size:
                raise ValueError("dashed letters: their outline is not in the file")

    def count_dashes(self, sheet):
        anywhere = min(filter(None, self.anywhere + style_dashes(sheet)), default=0)
        if anywhere and self.words:
            raise ValueError("letters that may be dashed")
        for part, tag, size, attrs in self.shapes:
            size = min(filter(None, (size, anywhere)), default=0)
            if size:
                dashes = outline(tag, attrs) / size
                if not dashes * DASH <= MAX_WORK:
                    raise ValueError("too many dashes")
                self.parts[part][0] += int(dashes * DASH)

    def end(self):
        self.open.pop()
        self.filters.pop()
        self.dashes.pop()
        self.area.end()

    def total(self):
        sheet = "".join(self.sheet)
        # a style sheet can hang a reference on any element: only colours may come from there
        if "\\" in sheet or any(not self.kinds.get(t.strip(), set()) <= {"linearGradient", "radialGradient"}
                                for t in URL.findall(sheet)):
            raise ValueError("a style sheet that refers to more than a gradient")
        self.count_dashes(sheet)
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
                same = self.named.get(target, ())
                extra = max([EXTRA.get(k, 0) for k in self.kinds.get(target, ())] + [self.steps.get(p, 0) for p in same], default=0)
                own += times * (extra + sum(cost(p) for p in same))
                if own > MAX_WORK:
                    raise ValueError("too much to draw")
            busy.discard(part)
            done[part] = own
            return own

        work = cost(0)
        self.area.check(sheet, self.named, self.kinds)
        return work


def jpeg_parts(data):
    """The markers of a JPEG and where their contents start, found the way the JPEG library walks through the file."""
    at = 2
    while found := MARKER.search(data, at):
        marker, at = found[1][0], found.end()
        if marker == 0xD9:      # the end of the picture: a phone can put a film behind it
            break
        if marker < 0xC0 or 0xD0 <= marker <= 0xD8:     # nothing belongs to these
            continue
        yield marker, at
        at += int.from_bytes(data[at:at + 2])


def jpeg_is_safe(data):
    scans = 0
    for marker, _ in jpeg_parts(data):
        scans += marker == 0xDA
        if scans > MAX_SCANS:
            return False
    return True


def png_is_safe(data, start=0):
    """No more than MAX_TEXT of text in the PNG that starts there."""
    at, room = start + len(PNG), MAX_TEXT
    while at + 8 <= len(data):
        size, name = int.from_bytes(data[at:at + 4]), data[at + 4:at + 8]
        if name == b"IEND":
            break
        if name in (b"tEXt", b"zTXt", b"iTXt"):
            text = data[at + 8:at + 8 + size]
            room -= len(text)
            # the zipped part comes after the name and a byte, and in an iTXt after the name, two bytes and two more names
            rest = text.split(b"\0", 1)[-1]
            if name == b"iTXt":
                rest = rest[2:].split(b"\0", 2)[-1] if rest[:1] != b"\0" else b""
            else:
                rest = rest[1:]
            if name != b"tEXt" and room >= 0:
                try:
                    room -= len(zlib.decompressobj().decompress(rest, room + 1))
                except zlib.error:      # Qt cannot read it either
                    pass
            if room < 0:
                return False
        at += 12 + size
    return True


def ico_is_safe(data):
    """An icon file can hold whole PNGs."""
    at = data.find(PNG)
    while at >= 0:
        if not png_is_safe(data, at):
            return False
        at = data.find(PNG, at + 1)
    return True


def inline_pixels(value):
    """The size of a PNG or JPEG inside the file, which is all a reference may be. Qt goes by the bytes, not by the type
    written before them: an SVG there is drawn as one, with references of its own."""
    found = INLINE.fullmatch(value)
    if not found:
        raise ValueError("outside reference")
    data = base64.b64decode("".join(found[1].split()), validate=True)    # a bad one raises a ValueError
    if not data.startswith((PNG, JPEG)) or kind(data) is None:
        raise ValueError("no picture this takes")
    if data.startswith(PNG):
        return int.from_bytes(data[16:20]) * int.from_bytes(data[20:24])
    # C4, C8 and CC are something else than the size
    return max((int.from_bytes(data[at + 3:at + 5]) * int.from_bytes(data[at + 5:at + 7])
                for marker, at in jpeg_parts(data) if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC)), default=0)


def svg_is_safe(data):
    """An SVG with no reference to another file (Qt loads what <image> and href name while it draws) and a bounded
    amount of drawing."""
    seen_root = []
    work = Work()
    in_style = []
    pixels = 0

    def start(name, attrs):
        nonlocal pixels
        size = 0
        tag = name.rsplit(" ", 1)[-1]
        if not seen_root:
            seen_root.append(tag)
        for key, value in attrs.items():
            if key.rsplit(" ", 1)[-1] != "href" or tag == "a" or value.startswith("#"):
                continue
            size += inline_pixels(value)
            pixels += size
            if pixels > MAX_PIXELS:
                raise ValueError("pictures too large")
        if tag in ("image", "feImage") and not any(k.rsplit(" ", 1)[-1] == "href" for k in attrs):
            raise ValueError("an image with no reference this reads")
        # a font inside the file goes through a font reader of its own; pictures and icons have outlines instead
        if tag in ("font", "font-face"):
            raise ValueError("a font of its own")
        work.start(tag, attrs)
        work.add(size // PIXELS)
        if tag == "style":
            in_style.append(tag)

    def end(name):
        work.end()
        if name.rsplit(" ", 1)[-1] == "style":
            in_style.pop()

    def text(chars):
        if in_style:
            work.sheet.append(chars)
        work.area.letters(len(chars))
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
    if data.startswith(PNG):
        return "png" if png_is_safe(data) else None
    if data.startswith(JPEG):
        return "jpg" if jpeg_is_safe(data) else None
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data.startswith(b"BM"):
        return "bmp"
    if data.startswith(b"\x00\x00\x01\x00"):
        return "ico" if ico_is_safe(data) else None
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
