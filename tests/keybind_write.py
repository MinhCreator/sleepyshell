#!/usr/bin/env python3
"""The Keybinds tab's Apply edits the file as it is now: it takes out the keybinds the user chose and adds new ones, and a hand
edit stays. When it is not clear what to take out or where to add, nothing is written and the answer says why.

Runs scripts/hyprconf.py edit-binds on a file in a temporary folder. Needs python. Exits 0 when every case passes.

    python3 tests/keybind_write.py
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "hyprconf.py"
MARK = "-- Keybinds added in Sleepysettings\n"
A = 'hl.bind("SUPER + A", hl.dsp.exec_cmd("echo a"))'
B = 'hl.bind("SUPER + B", hl.dsp.exec_cmd("echo b"), { locked = true }) -- mine'


def bind(text, nth=1, of=1):
    return {"text": text, "nth": nth, "of": of}


# what: (the file, what goes, what is added, the file afterwards)
WRITTEN = {
    "one goes, one comes": (f"{MARK}{A}\n{B}\n", [bind(A)], ["hl.bind(1, 2)"], f"{MARK}{B}\nhl.bind(1, 2)\n"),
    "a keybind that moved": (f"{MARK}{B}\n-- by hand\n\n{A}\n", [bind(A)], [], f"{MARK}{B}\n-- by hand\n"),
    "the first of two": (f"{MARK}-- one\n{A}\n-- two\n{A}\nf()\n", [bind(A, 1, 2)], [], f"{MARK}-- one\n-- two\n{A}\nf()\n"),
    "the second of two": (f"{MARK}-- one\n{A}\n-- two\n{A}\nf()\n", [bind(A, 2, 2)], [], f"{MARK}-- one\n{A}\n-- two\nf()\n"),
    "both": (f"{MARK}{A}\n{B}\n{A}\n", [bind(A, 1, 2), bind(A, 2, 2)], [], f"{MARK}{B}\n"),
    "the same text in a comment and a string": (f"{MARK}--[[\n{A}\n]]\ns = [[\n{A}\n]]\n{A}\nf()\n", [bind(A)], [],
                                                f"{MARK}--[[\n{A}\n]]\ns = [[\n{A}\n]]\nf()\n"),
    "a keybind on two lines": (f'{MARK}hl.bind("SUPER + A",\n    f(")")) -- a\n{B}\n', [bind('hl.bind("SUPER + A",\n    f(")")) -- a')], [],
                               f"{MARK}{B}\n"),
    "line ends of Windows": (f"{MARK}{A}\r\n{B}\r\nf()\r\n", [bind(A + "\r")], ["hl.bind(1, 2)"], f"{MARK}{B}\r\nf()\r\nhl.bind(1, 2)\r\n"),
}
# what: (the file, what goes, what is added, words of the message)
REFUSED = {
    "changed": (f"{MARK}{A} -- new note\n{B}\n", [bind(A)], [], "changed"),
    "one of two is left": (f"{MARK}{A}\n", [bind(A, 1, 2)], [], "changed"),
    "one more like it": (f"{MARK}{A}\n{A}\n", [bind(A)], [], "changed"),
    "two on one line": (f"{MARK}{A} {A}\n", [bind(A + " " + A, 1, 2)], [], "edit it by hand"),
    "a line after a return": (f"{MARK}{A}\nreturn {{}}\n", [], ["hl.bind(1, 2)"], "add it by hand"),
}
# a keybind that is part of the code before or after it stays, whichever line that code is on
for joined in (f"{A}\n:set_enabled(false)\n", f"{A}\n\n  :set_enabled(false)\n", f"{A}\n.x = 1\n", f"{A}\n(f or g)()\n", f"{A}\n\"text\"\n",
               f"{A}\n-- note\n{{}}\n", f"{A}\nand b\n", f"local h =\n{A}\n", f"local h = -- note\n{A}\nf()\n", f"f(1,\n{A}\n)\n",
               f"local h = a or\n{A}\n", f"local h = f() ..\n{A}\n", f"return\n{A}\n", f"local h = {{\n{A}\n}}\n", f"--[[ a\n]]\n{A}\n:x()\n"):
    REFUSED["part of " + repr(joined)] = (MARK + joined, [bind(A)], [], "edit it by hand")
for whole in ("f()\n{}\ng()\n", "local a = 1\n{}\nlocal b = 2\n", 'local a = "return"\n{}\n-- and :this\norder = 1\n', "if a then\n{}\nend\n",
              "f();\n{}\n;g()\n", "local a = {{}}\n{}\nreturn a\n"):
    WRITTEN["a statement of its own in " + repr(whole)] = (MARK + whole.format(A), [bind(A)], [], MARK + whole.format("@").replace("@\n", ""))
for ends in ("return", "return { a = 1 } -- end\n", "return function() if a then return 1 end return 2 end\n",
             "local function f() return 1 end\nreturn f\n", "repeat local a = b until a\nreturn;\n"):
    REFUSED["a line after " + repr(ends)] = (MARK + ends, [], [B], "add it by hand")
for goes_on in ("local function f() return 1 end\n", "if a then return end\n", "for i = 1, 2 do\n    while a do\n        return\n    end\nend\n",
                "repeat return until a\n", "if a then f() elseif b then return else f() end\n", 'local a = "return" -- return\n--[[\nreturn\n]]\n',
                "local returned = 1\n"):
    WRITTEN["a line after " + repr(goes_on)] = (MARK + goes_on, [], [B], MARK + goes_on + B + "\n")


def main():
    tmp = Path(tempfile.mkdtemp(prefix="keybindwrite-"))
    failures = []

    def edit(path, remove, add, *more):
        done = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), "edit-binds", str(path), *more], timeout=60,
                              input=json.dumps({"remove": remove, "add": add}), capture_output=True, text=True)
        try:
            return done.returncode, json.loads(done.stdout)
        except ValueError:
            return done.returncode, {"message": "crash: " + done.stderr.strip()}

    def check(ok, what):
        if not ok:
            failures.append(what)

    try:
        for n, (what, (before, remove, add, after)) in enumerate(WRITTEN.items()):
            path = tmp / f"w{n}.lua"
            path.write_bytes(before.encode())
            code, answer = edit(path, remove, add)
            got = path.read_bytes().decode()
            check(code == 0 and got == after, f"{what}: {answer['message']}: {got!r}")
            check(answer.get("text") == after, f"{what}: the answer holds the new text")
            check([p.read_bytes().decode() for p in tmp.glob(f"w{n}.lua.bak-*")] == [before], f"{what}: a dated copy of the old file")
        for n, (what, (before, remove, add, words)) in enumerate(REFUSED.items()):
            path = tmp / f"r{n}.lua"
            path.write_text(before)
            code, answer = edit(path, remove, add)
            check(code == 1 and words in answer["message"], f"{what}: exit {code}: {answer['message']}")
            check(path.read_text() == before and not list(tmp.glob(f"r{n}.lua.*")), f"{what}: something was written: {path.read_text()!r}")

        # a file Sleepysettings did not create: the yes counts only for the change that was shown
        path = tmp / "own.lua"
        path.write_text(f"{A}\n{B}\n")
        code, asked = edit(path, [bind(A)], ["hl.bind(1, 2)"])
        check(code == 3 and asked["foreign"] and asked["removed"] == [A] and "hl.bind(1, 2)" in asked["added"] and B not in asked["added"],
              f"the lines of the change: {asked}")
        path.write_text(f"{A}\n{B}\nf()\n")
        code, again = edit(path, [bind(A)], ["hl.bind(1, 2)"], "--confirmed", asked["sha"])
        check(code == 3 and again["sha"] != asked["sha"] and path.read_text() == f"{A}\n{B}\nf()\n" and not list(tmp.glob("own.lua.*")),
              "a yes for another change writes nothing")
        code, answer = edit(path, [bind(A)], ["hl.bind(1, 2)"], "--confirmed", again["sha"])
        lines = path.read_text().splitlines()
        check(code == 0 and lines[0].startswith("-- Keybinds added in Sleepysettings") and lines[-3:] == [B, "f()", "hl.bind(1, 2)"],
              f"the accepted change is written: {answer['message']}: {lines}")
        check(answer.get("text") == path.read_text(), "the answer holds the header too")
        check([p.read_text() for p in tmp.glob("own.lua.bak-*")] == [f"{A}\n{B}\nf()\n"], "a dated copy of the user's file")

        # no file yet: only the header, then a line below it
        path = tmp / "new" / "binds.lua"
        code, answer = edit(path, [], [])
        lines = path.read_text().splitlines()
        check(code == 0 and len(lines) == 2 and lines[0].startswith("-- Keybinds added in Sleepysettings"), f"a new file holds its header: {lines}")
        edit(path, [], [A])
        check(path.read_text().splitlines() == lines + [A], "a keybind comes below the header")
        code, answer = edit(tmp / "first.lua", [], [A])
        check((tmp / "first.lua").read_text().splitlines() == lines + ["", A], "a first keybind makes the file")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for f in failures:
        print("FAIL:", f)
    print("keybind_write:", "failed" if failures else "ok")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
