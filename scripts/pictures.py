#!/usr/bin/env -S python3 -I
"""Prints the pictures in a folder and the folders in it, one path per line, for the wallpaper picker.

    pictures.py FOLDER

A picture is a regular file whose name and first bytes are PNG, JPEG or WebP (either may be any of the three). Qt
decodes by content: an SVG named x.png, in a wallpaper pack from the internet, kept Qt's image thread busy for good, and
no other picture of the Bar loaded after it. A path with a line break cannot be printed and is left out.
"""
import os
import stat
import sys

NAMES = (".png", ".jpg", ".jpeg", ".webp")


def is_picture(path):
    try:
        if not stat.S_ISREG(os.lstat(path).st_mode):
            return False
        # never waits, should the name lead to a pipe by now
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOCTTY | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as f:
            head = f.read(12)
    except OSError:
        return False
    return (head.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff"))
            or (head[:4] == b"RIFF" and head[8:12] == b"WEBP"))


def main(argv):
    if len(argv) != 1:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    out = sys.stdout.buffer
    for folder, _, names in os.walk(argv[0]):
        for name in names:
            path = os.path.join(folder, name)
            if name.lower().endswith(NAMES) and "\n" not in path and is_picture(path):
                out.write(os.fsencode(path) + b"\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
