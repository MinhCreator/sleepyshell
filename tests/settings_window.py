#!/usr/bin/env python3
"""The settings window fits its screen: a page that does not fit scrolls (#42).

Runs tests/settings_window.qml headless in a throwaway copy of the shell, once per screen size, with
Qt's offscreen platform giving the screen. Needs qs. Exits 0 when every step passes.

    python3 tests/settings_window.py
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import SETTINGS_WINDOW, Shell, script_errors, tagged
# logical pixels: tall enough for every page, 1080p, a small laptop, 1080p at scale 1.5
SCREENS = [(2560, 1440), (1920, 1080), (1366, 768), (1280, 720)]


def run(shell, width, height):
    screens = shell.dir / f"screen-{height}.json"
    screens.write_text(json.dumps({"screens": [{"name": "TEST", "x": 0, "y": 0, "width": width,
                                                "height": height, "logicalDpi": 96, "dpr": 1}]}))
    # a home of its own for each screen; every step waits for a frame
    out = shell.run(env={"QT_QPA_PLATFORM": f"offscreen:configfile={screens}"}, home=str(height),
                    late="WINTEST FAIL timed out: a step got no frame")

    lines = tagged(out, "WINTEST")
    # a script error ends its step early, so it fails the run too
    errors = script_errors(out, "Binding loop")
    print("\n".join(lines + errors))
    passed = "WINTEST PASS" in lines and not errors
    if not passed:
        print("--- full output ---\n" + out)
    return passed


def main():
    with Shell("settings_window.qml", *SETTINGS_WINDOW) as shell:
        results = [run(shell, width, height) for width, height in SCREENS]
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
