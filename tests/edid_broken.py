#!/usr/bin/env python3
"""A monitor with a broken EDID does not hide what the other monitors say about HDR.

Runs scripts/edid.py on made-up files. Needs only python. Exits 0 when every case passes.

    python3 tests/edid_broken.py
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = bytes([0, 255, 255, 255, 255, 255, 255, 0]) + bytes(118) + b"\x01\x00"


def cta(blocks, end):
    """A CTA-861 extension block whose data blocks are said to reach to `end`."""
    return (bytes([2, 3, end, 0]) + blocks).ljust(128, b"\0")


def main():
    hdr = bytes([0xE6, 6, 0b100, 1, 96, 0, 0])
    files = {
        "DP-1": BASE + cta(hdr, 11),
        # an HDR block that starts in the last bytes: it says three bytes, and the file has one more
        "DP-2": BASE + cta(bytes([0x1F]) + bytes(31) + bytes([0x1F]) + bytes(31) + bytes([0x1F]) + bytes(31) + bytes([0x19])
                           + bytes(25) + bytes([0xE3, 6]), 127),
    }
    with tempfile.TemporaryDirectory(prefix="edid-") as tmp:
        for name, data in files.items():
            (Path(tmp) / f"card1-{name}").mkdir()
            (Path(tmp) / f"card1-{name}" / "edid").write_bytes(data)
        done = subprocess.run([sys.executable, "-I", "-B", str(ROOT / "scripts" / "edid.py"), "hdr", "--root", tmp],
                              capture_output=True, text=True, timeout=30)
    said = json.loads(done.stdout or "{}")
    ok = said.get("DP-1", {}).get("hdr") is True and said["DP-1"]["maxNits"] == 400 and said.get("DP-2", {}).get("hdr") is False
    print("edid_broken: " + ("ok" if ok else f"FAIL: {said} {done.stderr[-300:]}"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
