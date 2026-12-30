#!/usr/bin/env python3
"""A keybind file from someone else must not be able to use up the memory of the machine that reads it, nor
to add a command that reads differently from what runs.

Runs scripts/hyprconf.py parse-binds on files made in a temporary folder.

    python3 tests/keybind_import.py
"""
import json
import resource
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "hyprconf.py"
fails = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        fails.append(what)


def limit():
    resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024,) * 2)


def parse(folder, name, text):
    path = Path(folder) / name
    path.write_text(text, encoding="utf-8")
    run = subprocess.run([sys.executable, "-I", str(SCRIPT), "parse-binds", str(path)], capture_output=True, text=True,
                         timeout=60, preexec_fn=limit)
    return json.loads(run.stdout) if run.returncode == 0 else None


def main():
    with tempfile.TemporaryDirectory() as folder:
        # each variable is the one before, 40 times: under 1 KB that would fill 10 GB
        names = ["a" * n for n in range(1, 7)]
        lines = ["$a = " + "x" * 100]
        lines += ["$%s = %s" % (name, ("$" + before) * 40) for before, name in zip(names, names[1:])]
        lines += ["bind = SUPER, T, exec, $" + names[-1], "$m = SUPER", "bind = $m, Y, exec, kitty"]
        got = parse(folder, "bomb.conf", "\n".join(lines) + "\n")
        check(got is not None, "variables that multiply each other are read to the end")
        check(got is not None and [b["run"] for b in got["binds"]] == ["kitty"] and len(got["errors"]) == 1,
              "the huge line is refused, the next one is imported")
        got = parse(folder, "long.conf", "$a = " + "x" * 1000 + "\nbind = SUPER, T, exec, " + "$a" * 8 + "\nbind = SUPER, Y, exec, kitty\n")
        check(got is not None and [b["run"] for b in got["binds"]] == ["kitty"] and "too long" in got["errors"][0]["reason"],
              "a line past 8000 characters is refused")

    with tempfile.TemporaryDirectory() as folder:
        # right-to-left override, isolate, zero width space, byte order mark, line separator, a C1 control; then what looks
        # blank: Hangul and Braille fillers, a no-break and an em space, a joiner, a selector after a letter, one unassigned
        hidden = ["\u202e", "\u2066", "\u200b", "\ufeff", "\u2028", "\u0085", "\u3164", "\uffa0", "\u115f", "\u2800", "\u00a0", "\u2003",
                  "\u034f", "\ufe0f", "\u2065"]
        lines = ['hl.bind("SUPER + F%d", hl.dsp.exec_cmd("echo a%s hi"))' % (i + 1, c) for i, c in enumerate(hidden)]
        lines.append('hl.bind("SUPER + T", hl.dsp.exec_cmd("echo café 日本 🎵 ❤\ufe0f ©\ufe0f ‼\ufe0f 1\ufe0f\u20e3"))')
        got = parse(folder, "hidden.lua", "\n".join(lines) + "\n")
        check(got is not None and [b["run"] for b in got["binds"]] == ["echo café 日本 🎵 ❤\ufe0f ©\ufe0f ‼\ufe0f 1\ufe0f\u20e3"],
              "a command with a character that hides or reorders text is refused, ordinary letters are not")
        check(got is not None and len(got["errors"]) == len(hidden), "each refused line is listed")

    print("FAILED %d" % len(fails) if fails else "PASS")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
