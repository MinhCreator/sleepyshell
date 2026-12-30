#!/usr/bin/env python3
"""The folder icons drawn from a palette by the shell itself, without matugen, for the Theme tab's preview: every
template of templates/folders carries the two colours, and nothing lands in the icon folder or matugen's config.

Runs `scripts/appearance.py folders-preview` with its own HOME and XDG folders; matugen is a stand-in that must stay
unused. Needs only python.

    python3 tests/folder_icons.py
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAMES = ["folder", "folder-documents", "folder-download", "folder-music", "folder-open", "folder-pictures",
         "folder-publicshare", "folder-recent", "folder-remote", "folder-templates", "folder-videos", "inode-directory",
         "user-desktop", "user-home"]
# plain folders: their templates have no second colour
PLAIN = {"folder", "folder-open", "inode-directory"}


def main():
    fails = 0

    def check(ok, what):
        nonlocal fails
        fails += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {what}")

    with tempfile.TemporaryDirectory(prefix="foldericons-") as tmp:
        tmp = Path(tmp)
        env = {"LANG": "C.UTF-8", "PATH": f"{tmp / 'bin'}:{os.environ['PATH']}"}
        for var, name in (("HOME", "home"), ("XDG_CONFIG_HOME", "config"), ("XDG_CACHE_HOME", "cache"),
                          ("XDG_DATA_HOME", "data")):
            (tmp / name).mkdir()
            env[var] = str(tmp / name)
        (tmp / "bin").mkdir()
        (tmp / "bin" / "matugen").write_text(f"#!/bin/sh\n: > '{tmp}/matugen-ran'\n")
        (tmp / "bin" / "matugen").chmod(0o755)

        done = subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / "appearance.py"), "folders-preview",
                               "--primary", "#a10001", "--on", "#a20002"], env=env, capture_output=True, text=True,
                              timeout=30)
        icons = json.loads(done.stdout or "{}").get("icons", {})
        check(done.returncode == 0 and sorted(icons) == NAMES, f"every folder icon is drawn: {sorted(icons)}")
        for name, path in sorted(icons.items()):
            text = Path(path).read_text()
            check("#a10001" in text and ("#a20002" in text) == (name not in PLAIN) and "{{" not in text
                  and Path(path).is_relative_to(tmp / "cache"), f"{name}: the palette's colours, in the cache folder")
        check(not list((tmp / "data").iterdir()) and not list((tmp / "config").iterdir())
              and not list((tmp / "home").iterdir()), "the icon folder and matugen's config are not written")
        check(not (tmp / "matugen-ran").exists(), "matugen is not run")

    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
