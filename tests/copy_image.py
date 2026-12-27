#!/usr/bin/env python3
"""scripts/copyimage.sh copies what it checked: the file changing after the check changes nothing on the clipboard.

Runs the script with a fake wl-copy that keeps what it got, and a fake od that puts other content in the file as soon
as the type has been read. Needs sh and the core tools. Exits 0 when every case passes.

    python3 tests/copy_image.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "copyimage.sh"
PNG = b"\x89PNG\r\n\x1a\n" + b"picture"


def main():
    tmp = Path(tempfile.mkdtemp(prefix="copyimage-"))
    failures = []
    try:
        (tmp / "bin").mkdir()
        (tmp / "tmp").mkdir()
        fakes = {"wl-copy": 'printf "%s" "$2" >"$OUT/type"; cat >"$OUT/clip"',
                 "od": f'{shutil.which("od")} "$@"; [ -z "$SWAP" ] || echo secret >"$SWAP"'}
        for name, body in fakes.items():
            (tmp / "bin" / name).write_text("#!/bin/sh\n" + body + "\n")
            (tmp / "bin" / name).chmod(0o755)
        big = tmp / "big.png"
        with big.open("wb") as f:
            f.write(PNG)
            f.truncate(64 * 1024 * 1024 + 1)
        os.mkfifo(tmp / "pipe.png")

        def run(file, swap=False):
            for n in ("type", "clip"):
                (tmp / n).unlink(missing_ok=True)
            env = {"PATH": f"{tmp / 'bin'}:{os.environ['PATH']}", "OUT": str(tmp), "TMPDIR": str(tmp / "tmp"),
                   "SWAP": str(file) if swap else ""}
            code = subprocess.run(["sh", str(SCRIPT), str(file)], env=env, capture_output=True, timeout=60).returncode
            return code, (tmp / "clip").read_bytes() if (tmp / "clip").exists() else None

        (tmp / "a b.png").write_bytes(PNG)
        for what, got, want in (
                ("a picture", run(tmp / "a b.png"), (0, PNG)),
                ("a picture swapped after the check", run(tmp / "a b.png", swap=True), (0, PNG)),
                ("no picture", run(tmp / "a b.png"), (1, None)),
                ("a picture over 64 MiB", run(big), (1, None)),
                ("a FIFO", run(tmp / "pipe.png"), (1, None))):
            if got != want:
                failures.append(f"{what}: exit {got[0]}, clipboard {None if got[1] is None else got[1][:20]!r}")
        if list((tmp / "tmp").iterdir()):
            failures.append("a copy of the picture was left in the temporary folder")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for f in failures:
        print("FAIL:", f)
    print("copy_image:", "failed" if failures else "ok")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
