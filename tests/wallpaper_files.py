#!/usr/bin/env python3
"""The wallpaper picker lists only files that are pictures by content.

Qt decodes by content: an SVG with endless drawing, named x.png, kept its image thread busy for good.

    python3 tests/wallpaper_files.py
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    with tempfile.TemporaryDirectory(prefix="wallfiles-") as tmp:
        tmp = Path(tmp)
        (tmp / "in side").mkdir()
        good = {"a.png": b"\x89PNG\r\n\x1a\nrest", "B.JPG": b"\xff\xd8\xff\xe0", "in side/c.webp": b"RIFF\0\0\0\0WEBPVP8 ",
                "wrong-name.jpeg": b"\x89PNG\r\n\x1a\nrest"}
        bad = {"svg.png": b"<svg xmlns='http://www.w3.org/2000/svg'/>", "comment.webp": b"<!--RIFFWEBP--><svg/>",
               "empty.png": b"", "text.jpg": b"hello", "line\nbreak.png": b"\x89PNG\r\n\x1a\nrest", "name.svg": b"\x89PNG\r\n\x1a\n"}
        for name, data in (good | bad).items():
            (tmp / name).write_bytes(data)
        os.mkfifo(tmp / "pipe.png")
        (tmp / "link.png").symlink_to("/dev/zero")
        out = subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / "pictures.py"), str(tmp)], timeout=20,
                             capture_output=True, text=True, check=True).stdout.splitlines()
        want = sorted(str(tmp / name) for name in good)
        ok = sorted(out) == want
        print("wallpaper_files: " + ("ok" if ok else f"FAIL: {sorted(out)}, wanted {want}"))
        return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
