#!/usr/bin/env python3
"""A theme run that fails after Apply says why on the Theme tab, and the next good run clears it.

Runs tests/theme_run.qml headless in a throwaway copy of the shell: the real Sleepysettings window, with a stand-in
theme.py that ends with the next code of a list. Needs qs. Exits 0 when every step passes.

    python3 tests/theme_run.py
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import SETTINGS_WINDOW, Shell, script_errors, tagged
THEME = """#!/bin/sh
case "$*" in *--list-presets*) echo '[]'; exit 0 ;; esac
read -r code rest <"$TEST/codes"
echo "$rest" >"$TEST/codes"
[ "$code" != killed ] || kill -9 $$
exit "$code"
"""


def main():
    with Shell("theme_run.qml", *SETTINGS_WINDOW) as shell:
        (shell.root / "scripts" / "theme.py").write_text(THEME)
        (shell.dir / "codes").write_text("3 124 7 killed 0\n")
        for name in ("awww", "swww", "magick", "matugen"):
            shell.stand_in(name, "#!/bin/sh\nexit 0\n")
        out = shell.run(env={"TEST": str(shell.dir)}, timeout=60, late="THEMERUN FAIL timed out")

    lines = tagged(out, "THEMERUN")
    errors = script_errors(out)
    passed = "THEMERUN PASS" in lines and not errors
    print("\n".join(lines + errors))
    if not passed:
        print("--- full output ---\n" + out)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
