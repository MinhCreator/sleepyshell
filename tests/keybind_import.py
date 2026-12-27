#!/usr/bin/env python3
"""A keybind file from someone else must not be able to use up the memory of the machine that reads it.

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

    print("FAILED %d" % len(fails) if fails else "PASS")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
