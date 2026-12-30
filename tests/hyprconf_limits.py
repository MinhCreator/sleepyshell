#!/usr/bin/env python3
"""A Hyprland file or an imported keybinds file cannot fill the memory, run for ever or end scripts/hyprconf.py with a
traceback.

Runs `hyprconf.py discover` and `parse-binds` on small files made here, each with a limit on memory and on processor
time (a file that costs more fails the case, without waiting). Needs python. Exits 0 when every case passes.

    python3 tests/hyprconf_limits.py
"""
import json
import resource
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "hyprconf.py"
BIND = "hl.bind('SUPER + a', hl.dsp.exec_cmd('x'))\n"
DOUBLING = "".join(f"$v{i:02} = $v{i + 1:02}$v{i + 1:02}$v{i + 1:02}$v{i + 1:02}\n" for i in range(40))
LONG = "s = 'yyyyyyyyyyyyyyyy'\n" + "s = s .. s\n" * 12

CONFIGS = {
    "deep brackets": {"hyprland.lua": "local x = " + "(" * 3000 + "1" + ")" * 3000 + "\n" + BIND},
    "a long chain": {"hyprland.lua": "local x = a" + ".b" * 5000 + "\nlocal y = 1" + " + 1" * 5000 + "\n" + BIND},
    "deep loops": {"hyprland.lua": BIND + "for i = 1, 1 do\n" * 2000 + "end\n" * 2000},
    "a chain of files": {"hyprland.lua": BIND + 'require("m0")\n',
                         **{f"m{i}.lua": f'require("m{i + 1}")\n' for i in range(600)}},
    "loops in loops": {"hyprland.lua": BIND + "for a = 1, 10000 do for b = 1, 10000 do " + BIND + " end end\n"},
    "a doubling string": {"hyprland.lua": 's = "aaaaaaaaaaaaaaaa"\n' + "s = s .. s\n" * 40 + BIND},
    "odd values": {"hyprland.lua": "local t = { [{}] = 1 }\nlocal n = math.floor(1e999)\nlocal m = " + "1" * 5000 + "\n" + BIND},
    "doubling variables": {"hyprland.conf": DOUBLING + "bind = SUPER, a, exec, x\nbind = SUPER, b, exec, $v00\n"},
    "a chain of sources": {"hyprland.conf": "bind = SUPER, a, exec, x\nsource = c0.conf\n",
                           **{f"c{i}.conf": f"source = c{i + 1}.conf\n" for i in range(1500)}},
    "a doubling table": {"hyprland.lua": BIND + "a = { 1 }\n" + "a = { a, a }\n" * 40 + "hl.monitor({ output = 'x', r = a })\n"},
    "tables inside tables": {"hyprland.lua": BIND + "a = {}\n" + "a = { a }\n" * 3000 + "hl.monitor({ output = 'x', r = a })\n"},
    "growing numbers": {"hyprland.lua": "x = 99\n" + "x = x * x\n" * 40 + BIND},
    "a long string in many keybinds": {"hyprland.lua": BIND + LONG + "for i = 1, 9000 do hl.bind('B', hl.dsp.exec_cmd(s .. i)) end\n"},
    "a long string in many values": {"hyprland.lua": BIND + LONG + "".join(f"s{i} = s .. {i}\n" for i in range(9000))},
    "a long variable in many lines": {"hyprland.conf": "bind = SUPER, a, exec, x\n$a = " + "z" * 90000 + "\n" + "bind=SUPER,x,exec,$a\n" * 9000},
    "loops that do not end": {"hyprland.lua": BIND + "for i = 1, 2\n" * 8000},
    "values JSON has no word for": {"hyprland.lua": BIND + "hl.monitor({ output = 'x', scale = 1e999, r = { [function() end] = 1 } })\n"
                                    "hl.monitor({ [{}] = 1 })\nhl.bind('a', hl.dsp.window.float({ action = {} }))\n"},
    "digits Lua does not know": {"hyprland.lua": BIND + "local a = \u00b2\nlocal b = '\\\u00b2'\n"},
}
# name: (file, content, keybinds an import takes)
IMPORTS = {
    "doubling variables": ("x.conf", DOUBLING + "bind = SUPER, a, exec, $v00\nbind = SUPER, b, exec, x\n", 1),
    "deep tables": ("x.lua", "hl.bind('a'," + "{" * 100000, 0),
    "a long number": ("x.lua", "hl.bind(" + "1" * 200000, 0),
    "a long key in many lines": ("x.conf", "$a = " + "z" * 7000 + "\n" + "bind=SUPER,$a,exec,x\n" * 11000, 0),
    "a long modifier in many lines": ("x.conf", "$a = " + "z" * 7000 + "\n" + "bind=$a,x,exec,x\n" * 13000, 0),
    "functions that do not end": ("x.lua", "hl.bind(function \n" * 8000, 0),
    "many bad lines": ("x.lua", "x\n" * 100000, 0),
}


def limited():
    resource.setrlimit(resource.RLIMIT_AS, (512 << 20, 512 << 20))
    resource.setrlimit(resource.RLIMIT_CPU, (20, 20))


def no_word(name):
    raise ValueError(name + " is not JSON")


def answer(*args):
    done = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), *args], capture_output=True, text=True,
                          preexec_fn=limited, timeout=120)
    try:
        return json.loads(done.stdout, parse_constant=no_word)
    except ValueError as e:
        return {"crash": f"exit {done.returncode}: {str(e)[:60]} {done.stderr.strip().splitlines()[-1:]}"}


def main():
    tmp = Path(tempfile.mkdtemp(prefix="hyprlimits-"))
    failures = []
    try:
        for n, (name, files) in enumerate(CONFIGS.items()):
            root = tmp / f"c{n}"
            root.mkdir()
            for file, text in files.items():
                (root / file).write_text(text)
            got = answer("discover", "--root", str(root))
            # the keybind written plainly is still found
            if "crash" in got or not got["binds"]:
                failures.append(f"config with {name}: {got.get('crash', 'no keybinds found')}")
            if "crash" in answer("programs", "--root", str(root)):
                failures.append(f"programs of a config with {name}")
        for name, (file, text, binds) in IMPORTS.items():
            (tmp / file).write_text(text)
            got = answer("parse-binds", str(tmp / file))
            if "crash" in got or len(got["binds"]) != binds or max(len(e["reason"]) for e in got["errors"]) > 300 or not 0 < len(got["errors"]) <= 501:
                failures.append(f"import with {name}: " + got.get("crash", f"{len(got.get('binds', []))} binds, "
                                f"{len(got.get('errors', []))} errors"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for f in failures:
        print("FAIL:", f)
    print("hyprconf_limits:", "failed" if failures else "ok")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
