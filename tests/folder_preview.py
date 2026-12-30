#!/usr/bin/env python3
"""The Theme tab's preview of the matched folder icons is drawn in the palette's primary and on_primary colours.

Runs tests/folder_preview.qml headless in a throwaway copy of the shell. Needs qs. Exits 0 when the step passes.

    python3 tests/folder_preview.py
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import SETTINGS_WINDOW, Shell


def main():
    with Shell("folder_preview.qml", *SETTINGS_WINDOW) as shell:
        (shell.root / "sleepysettings.toml").write_text('[palette]\nsurface = "#a00001"\nprimary = "#a10001"\non_primary = "#a20002"\n')
        out = shell.run(late="timed out: the preview never showed")

        shown = [url.removeprefix("file://") for line in out.splitlines() if "PREVIEW " in line
                 for url in line.split("PREVIEW ", 1)[1].split()]
        texts = [Path(p).read_text() for p in shown]
        # the first is the plain folder, whose template has no second colour
        passed = len(texts) == 5 and all("#a10001" in s for s in texts) and all("#a20002" in s for s in texts[1:])
        print(f"{'PASS' if passed else 'FAIL'}  the preview's five folder icons carry primary and on_primary")
        if not passed:
            print(f"shown: {shown}\n{texts[:1]}\n--- full output ---\n{out}")
        return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
