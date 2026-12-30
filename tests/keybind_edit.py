#!/usr/bin/env python3
"""Removing a keybind on the Keybinds tab removes exactly that one, and a key that is taken is found, whichever way it is written.
A keybind that is part of other code is refused, a file that ends in `return` gets nothing after it, and the written file is still Lua (checked when luac is there).
An import removes only the keybinds that its preview named, and never a loop.
Apply keeps a hand edit that the tab has not read yet. When that edit changed a keybind to remove, nothing is written and the tab says why.
A file Sleepysettings did not create is changed only after the question, and a yes counts only for the change it showed.

Runs tests/keybind_edit.qml headless in a throwaway copy of the services, with a small Hyprland config. Needs qs.

    python3 tests/keybind_edit.py
"""
import shutil
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import Shell, tagged

MAIN = """require("modules.sleepybinds")
hl.bind("SUPER + code:36", hl.dsp.exec_cmd("echo main"))
for i = 1, 3 do
    hl.bind("SUPER + F" .. i, hl.dsp.focus({ workspace = i }))
end
"""

# the lines the test removes end in "gone"
BINDS = """-- Keybinds added in Sleepysettings: managed by Sleepysettings (Keybinds tab), loaded by its require line
hl.bind("SUPER + A", hl.dsp.exec_cmd("echo a")) -- gone
--[[ kept as a note:
hl.bind("SUPER + A", hl.dsp.exec_cmd("echo a")) -- gone
]]
hl.bind("SUPER + B", hl.dsp.exec_cmd([[echo ")" gone]]))
if true then
    hl.bind("SUPER + C", hl.dsp.exec_cmd('echo c')) -- not "sleepyshell:keys"
end
hl.bind("SUPER + D", hl.dsp.exec_cmd("echo d")) hl.bind("SUPER + E", hl.dsp.exec_cmd("echo e"))
hl.bind("SUPER + G", hl.dsp.exec_cmd("echo twice"))
hl.bind("SUPER + G", hl.dsp.exec_cmd("echo twice"))
hl.bind("SUPER + H", hl.dsp.event("sleepyshell:keys")) -- gone
"""
LATER = 'hl.bind("SUPER + J", hl.dsp.exec_cmd("echo by hand"))\n'


def expected():
    lines = (BINDS + LATER).splitlines(keepends=True)
    del lines[12], lines[11], lines[5], lines[1]
    return "".join(lines)


def main():
    with Shell("keybind_edit.qml", "data") as shell:
        hypr = shell.home / ".config" / "hypr"
        (hypr / "modules").mkdir(parents=True)
        (hypr / "hyprland.lua").write_text(MAIN)
        binds = hypr / "modules" / "sleepybinds.lua"
        binds.write_text(BINDS)

        out = shell.run(late="EDITTEST FAIL timed out")
        lines = tagged(out, "EDITTEST")
        passed = "EDITTEST PASS" in lines
        if passed and binds.read_text() != expected():
            passed = False
            lines.append("EDITTEST FAIL the file holds something else:\n" + binds.read_text())
        if passed and shutil.which("luac"):
            parsed = subprocess.run(["luac", "-p", str(binds)], timeout=30, capture_output=True, text=True)
            if parsed.returncode != 0:
                passed = False
                lines.append("EDITTEST FAIL the file is no Lua any more: " + parsed.stderr)
        print("\n".join(lines))
        if not passed:
            print("--- full output ---\n" + out)
        return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
