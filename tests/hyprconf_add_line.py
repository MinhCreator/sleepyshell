#!/usr/bin/env python3
"""The line that scripts/hyprconf.py adds to hyprland.lua never lands inside a statement, a block or a comment, or after
the file's `return`; a file where no place is certain stays as it was; and the files keep their own line ends.

Needs python; with `lua` it also checks that Lua reads each result. Exits 0 when every case passes.

    python3 -I tests/hyprconf_add_line.py
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "hyprconf.py"
# what add-require makes of a file: @ is the place of the new line
REQUIRE = {
    "a call that goes on": 'require("a").setup({\n  x = 1,\n})\n@local q = 1\n',
    "a field on the next line": 'local r = require("a")\n  .x\n@local q = 1\n',
    "a bracket on the next line": 'require("a")\n(f or g)()\n@return 1\n',
    "a comment that goes on": 'require("a") --[[ long\nnote ]]\n@local q = 1\n',
    "two statements on a line": 'require("a"); hl.monitor({\n  output = "",\n})\n@local q = 1\n',
    "a require inside a block": 'require("a")\n@if true then\nrequire("a")\nend\n',
    "a require inside a function": 'function f()\nrequire("a")\nend\n@return {}\n',
    "a return": 'local q = 1\n@return { q }\n',
    "a label before the return": 'require("a").x(\n)\n@goto l\n::l::\nreturn 1\n',
    "a return after a label": 'goto l\n::l::\n@return 1\n',
    "a return after a require": 'require("a")\n@-- the end\nreturn {}\n',
    "a loop with a function in its head": 'require("a")\n@while (function() do return end end)() do\nend\nreturn 1\n',
    "text that looks like a require": 'local s = [[\nrequire("a")\n]]\nlocal q = 1\n@',
    "a plain file": 'require("a")\n@\n-- keybinds\nhl.bind("SUPER + A", hl.dsp.exec_cmd("x"))\n',
    "only a first line with #": '#!/usr/bin/lua it\n@',
    "nothing": "@",
}
# files that add-require leaves alone
REFUSED = {
    "a return on the same line": 'require("a") return {}\n',
    "a block that does not end": 'require("a").x(\nif true then\n',
    "a bracket that does not close": 'require("a").setup({\n',
    "a byte order mark": '\ufeffrequire("a")\n',
}
# what add-keyreport makes of a file
KEYREPORT = {
    "a first line with #": '#!/usr/bin/lua\n@require("a")\n',
    "opening comments": '-- mine\n--[[ and\nmore ]]\n@local q = 1\n',
    "a comment that ends on the line of the code": '@--[[ mine\n]] local q = 1\n',
}
KEYREPORT_REFUSED = {
    "a bracket first": '(f or g)()\n',
    "a byte order mark": '\ufefflocal q = 1\n',
}
fails = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        fails.append(what)


def run(*args, text=None):
    done = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), *args], capture_output=True, input=text)
    try:
        return json.loads(done.stdout)
    except ValueError:
        return {"ok": None, "line": "", "message": done.stderr.decode()[-200:]}


def lua_reads(path):
    lua = shutil.which("luac")
    return not lua or subprocess.run([lua, "-p", str(path)], capture_output=True).returncode == 0


def main():
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        main_file = root / "hyprland.lua"
        (root / "a.lua").write_text("return {}\n")
        (root / "new.lua").write_text("local x = 1\n")

        def add(command, text):
            main_file.write_bytes(text.encode())
            extra = ["new.lua"] if command == "add-require" else ["--expect", run("keyreport-state", "--root", folder)["sha"]]
            got = run(command, *extra, "--root", folder)
            return got, main_file.read_bytes().decode()

        for command, cases in (("add-require", REQUIRE), ("add-keyreport", KEYREPORT)):
            for name, text in cases.items():
                for end in ("\n", "\r\n") if "\n" in text else ("\n",):
                    old = text.replace("\n", end)
                    got, new = add(command, old.replace("@", ""))
                    check(got["ok"] is True and new == old.replace("@", got["line"] + end) and lua_reads(main_file),
                          "%s, %s%s" % (command, name, " (CRLF)" if end != "\n" else ""))
        for command, cases in (("add-require", REFUSED), ("add-keyreport", KEYREPORT_REFUSED)):
            for name, text in cases.items():
                got, new = add(command, text)
                check(got["ok"] is False and got["message"] and new == text, "%s refuses %s" % (command, name))

        binds = root / "binds.lua"
        old = b"-- Keybinds added in Sleepysettings\r\n-- x\r\n"
        binds.write_bytes(old)
        got = run("write-binds", str(binds), text=old)
        check(got["ok"] is True and not got["changed"] and binds.read_bytes() == old, "write-binds keeps CRLF line ends")
        got = run("write-binds", str(binds), text=b"-- Keybinds added in Sleepysettings\n-- \xff\n")
        check(got["ok"] is False and binds.read_bytes() == old, "write-binds leaves the file alone when the new text is not UTF-8")
        got = run("export-binds", str(root / "out.lua"), text=b"\xff")
        check(got["ok"] is False and not (root / "out.lua").exists(), "export-binds writes nothing when the text is not UTF-8")

        (root / "modules").mkdir()
        programs = root / "modules" / "programs.lua"
        programs.write_bytes(b'return {\r\n  terminal = "a",\r\n}\r\n')
        main_file.write_text('local app = require("modules.programs")\n')
        got = run("set-programs", "--root", folder, "terminal=b")
        check(got["ok"] is True and programs.read_bytes() == b'return {\r\n  terminal = "b",\r\n}\r\n', "set-programs keeps CRLF line ends")
        # the one plain line is in another table, so the new value does not read back and the file is put back
        other = b'local other = {\n  terminal = "a",\n}\nreturn { terminal = "a" }\n'
        programs.write_bytes(other)
        got = run("set-programs", "--root", folder, "terminal=b")
        check(got["ok"] is False and programs.read_bytes() == other, "set-programs puts the whole file back")

    print("FAILED %d" % len(fails) if fails else "PASS")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
