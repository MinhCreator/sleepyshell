#!/usr/bin/env python3
"""One broken theme file does not empty the list of themes, and a dry run writes only in its own temporary folder,
whatever a template in the matugen config is called.

Runs `scripts/theme.py` in a throwaway copy with its own HOME. Needs only python. Exits 0 when every case passes.

    python3 tests/theme_presets.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
THEMES = {
    "good.toml": 'name = "Good"\n[variants.dark]\nmode = "dark"\nsurface = "#1a2b3c"\n',
    "text.toml": 'variants = "dark"\n',
    "inner.toml": '[variants]\ndark = "dark"\n',
    "date.toml": 'name = 2020-01-01\n[variants.dark]\nmode = "dark"\n',
}


def main():
    tmp = Path(tempfile.mkdtemp(prefix="themepresets-"))
    failures = []
    try:
        shutil.copytree(ROOT / "scripts", tmp / "shell" / "scripts")
        (tmp / "shell" / "themes").mkdir()
        for name, text in THEMES.items():
            (tmp / "shell" / "themes" / name).write_text(text)
        (tmp / "template").write_text("{{colors.surface.default.hex}}\n")
        (tmp / "work").mkdir()
        (tmp / "matugen.toml").write_text("".join(
            f'[templates."{name}"]\ninput_path = "{tmp / "template"}"\noutput_path = "{tmp / "never" / "out.txt"}"\n'
            for name in ("plain", "../../outside", "..", str(tmp / "absolute"))))
        env = {"PATH": os.environ["PATH"], "HOME": str(tmp), "LANG": "C.UTF-8", "TMPDIR": str(tmp / "work"),
               "THEME_SETTINGS": str(tmp / "settings.toml"), "THEME_MATUGEN_CONFIG": str(tmp / "matugen.toml")}

        def theme(*args):
            return subprocess.run([sys.executable, "-I", "-B", str(tmp / "shell" / "scripts" / "theme.py"), *args], env=env,
                                  cwd=tmp, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)

        done = theme("--list-presets")
        ids = [p["id"] for p in json.loads(done.stdout or "[]")]
        if ids != ["date", "good"]:
            failures.append(f"--list-presets: {ids}, exit {done.returncode}: {done.stderr[-300:]}")

        before = set(tmp.rglob("*"))
        done = theme("--preset", "good", "--dry-run")
        new = [p for p in tmp.rglob("*") if p not in before and p.is_file()]
        outside = [str(p) for p in new if not p.relative_to(tmp).parts[1].startswith("theme-dry-")]
        # the four templates and the shell's own palette
        if done.returncode != 0 or outside or len(new) != 5:
            failures.append(f"--dry-run: exit {done.returncode}, {len(new)} files, outside its folder: {outside}: {done.stderr[-300:]}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for f in failures:
        print("FAIL:", f)
    print("theme_presets:", "failed" if failures else "ok")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
