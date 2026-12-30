#!/usr/bin/env python3
"""The colours come from [palette] in sleepysettings.toml, and from the old colours file for what it does not give.

Runs tests/palette_read.qml headless in a throwaway copy of the shell. Needs qs. Exits 0 when every step passes.

    python3 tests/palette_read.py
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import Shell
COLOURS = '{"surface": "#b00001", "primary": "#nothex", "on_surface": "#b00002"}\n'


def run(settings, start_only=False):
    """One run on this settings file: (what qs printed, whether the colours file is untouched)."""
    with Shell("palette_read.qml") as shell:
        (shell.root / "sleepysettings.toml").write_text(settings)
        shell.env()  # makes the home
        colours = shell.home / ".local/state/quickshell/colors.json"
        colours.parent.mkdir(parents=True)
        colours.write_text(COLOURS)
        before = colours.stat()
        # the timeout only fails the test
        out = shell.run(env={"PALETTE_START_ONLY": "1"} if start_only else {}, late="timed out: the colours never came")
        now = colours.stat() if colours.exists() else None
        same = now is not None and (now.st_ino, now.st_mtime_ns) == (before.st_ino, before.st_mtime_ns)
        return out, same and colours.read_text() == COLOURS


def main():
    failed = 0

    def check(ok, what, out):
        nonlocal failed
        print(f"{'PASS' if ok else 'FAIL'}  {what}")
        if not ok:
            failed += 1
            print("--- full output ---\n" + out)

    out, untouched = run("[bar]\nbarHeight = 30\n")
    check("PALETTE DONE" in out and "PALETTE FAIL" not in out, "every step of the harness", out)
    told = [line for line in out.splitlines() if "Theme: [palette]" in line]
    check(len(told) == 1 and told[0].endswith(": surface, on_surface, primary"),
          "one log line names the roles it cannot use", out)
    check(untouched, "the old colours file is left alone", out)

    out, _ = run('[bar]\nbarHeight = 36\n[palette]\nsurface = "#a00001"\non_surface = "#a00002"\nprimary_container = "#a00003"\n'
                 'primary = "#a00004"\n', start_only=True)
    check("PALETTE DONE" in out, "a shell started with [palette] draws with it", out)

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
