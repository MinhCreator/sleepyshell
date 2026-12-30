#!/usr/bin/env python3
"""A save of the shell's own must not overwrite a hand edit it has not read yet, and is answered once it is in the file.

Runs tests/settings_file.qml headless in a throwaway copy of the shell, so the real
sleepysettings.toml is never touched. Needs qs. Exits 0 when every step passes.

    python3 tests/settings_file.py
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import Shell, tagged


def main():
    with Shell("settings_file.qml") as shell:
        (shell.root / "sleepysettings.toml").write_text("[bar]\nbarHeight = 30\n")

        # the timeout only fails the test: every step waits for a signal
        out = shell.run(late="FILETEST FAIL timed out: a step got no answer")
        lines = tagged(out, "FILETEST")
        passed = "FILETEST PASS" in lines
        print("\n".join(lines))
        if not passed:
            print("--- full output ---\n" + out)
        return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
