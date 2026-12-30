#!/usr/bin/env python3
"""The name of an icon theme's folder is no markup in the Theme tab's tip: the icon's address holds no quote and no <,
and the picture still loads from it.

Runs tests/icon_mark.qml headless in a throwaway copy of the shell. Needs qs. Exits 0 when it passes.

    python3 tests/icon_mark.py
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import Shell, tagged


def main():
    with Shell("icon_mark.qml") as shell:
        icon = shell.dir / '"> <b>50%20 #1?' / "folder.svg"
        icon.parent.mkdir()
        icon.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="8" height="8"/>')
        # the timeout only fails the test
        out = shell.run(env={"MARKTEST_FILE": str(icon)}, timeout=20)
    said = [json.loads(line.removeprefix("MARKTEST ")) for line in tagged(out, "MARKTEST ")]
    ok = bool(said) and said[0][1] and not set('"<>#?') & set(said[0][0])
    print("icon_mark: " + ("ok" if ok else f"FAIL: {said or out}"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
