#!/usr/bin/env python3
"""The scripts' reader of the settings file (scripts/settingsfile.py) gives the values the Shell uses.

Runs tests/settings_readers.qml headless in a throwaway copy of the Shell, so the real sleepysettings.toml is never
touched, and scripts/settingsfile.py through its command line. Needs qs.

    python3 -I tests/settings_readers.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

# files both readers must understand the same way: the same values, or both refuse them
SAME = {
    "an empty file": "",
    "only a form feed": "\f",
    "the kinds of values": 'a = 1\n[s]\nb = "x\\ty\\u00e9\\U0001F600"\nc = \'C:\\new\'\nd = -1_000.5e-3\ne = [1, "a", true,\n # c\n]\nf = false\n',
    "settings in other sections": '[mine]\nidleLock = false\nthemeMode = "light"\nthemeContrast = 0.3\n[idle]\nidleLock = true\nx = 1\n[z]\nx = 2\n',
    "settings inside [palette], which holds colours only": '[palette]\nidleLock = false\nprimary = "#a00001"\n[idle]\nidleLockMin = 7\n',
    "values of the wrong kind": 'idleLock = 1\nidleLockMin = "x"\nidleDimMin = true\nidleDim = "false"\nthemeMode = []\nwallpaperDir = 5\n'
                                'iconTheme = true\ngtkFont = 2.0\nmainMonitor = 0.5\nthemeContrast = "0.5"\nthemeCoolHues = "yes"\n',
    "numbers in quotes": 'idleLockMin = " 20 "\nidleDimMin = "1_0"\nidleSuspendMin = "\u0663\u0663"\ngtkFontSize = ".9e1"\nthemeContrast = "nan"\n',
    "numbers outside the limits": "idleLockMin = 0\nidleDimMin = 0.5\nidleSuspendMin = -7\nidleBatDimMin = 1000\ngtkFontSize = 11.9\n",
    "numbers without an end": "x = 1e400\ny = -1e400\nidleLockMin = 1e400\nthemeContrast = -1e400\n",
    "a byte order mark": "\ufeffidleLock = false\n",
    "two byte order marks": "\ufeff\ufeffidleLock = false\n",
    "Windows line ends": "idleLock = false\r\n[a]\r\nx = 1\r\n",
    "old Mac line ends": "idleLock = false\r[a]\rx = 1\r",
    "bytes that are no UTF-8": b'wallpaperDir = "/a\xff\xfeb"\nx = "\xc3"\n',
    "a control character in a comment": "# a\x01\nidleLock = false\n",
    "a control character in a literal string": "x = 'a\x1fb'\n",
    "a control character in a string": 'x = "a\x02b"\n',
    "a delete character in a string": 'x = "a\x7fb"\n',
    "a null byte after a value": "x = 1\0\n",
    "names every JavaScript object has": "toString = 1\nhasOwnProperty = 2\n__proto__ = 3\n[constructor]\nvalueOf = 4\n[toString]\n[__proto__]\ny = 5\n",
    "a section name with a no-break space": "[bar\u00a0]\nidleLock = false\n",
    "a section named like a key": "bar = 1\n[bar]\nidleLock = false\n",
    "a section twice": "[a]\nx = 1\n[b]\n[a]\ny = 1\n",
    "a key twice": "[a]\nx = 1\nx = 2\n",
    "a value that is missing": "[idle]\nidleLock =\n",
    "a string that is not closed": 'x = "a\ny = 1\n',
    "a number that starts with a zero": "x = 012\n",
    "half a surrogate pair": 'x = "\\ud800"\n',
    "two keys on a line": "x = 1 y = 2\n",
    "a very long key": "k" * 300 + " = 1\n",
    "very many brackets": "x = " + "[" * 100000,
}
# the differences that stay: the file, and why. The scripts may take a file the Shell refuses, never the reverse
DIFFERENT = {
    "a quoted section name": ('["bar"]\nidleLock = false\n', "the Shell never writes one, and it refuses the file and names the line"),
    "a table in one line": ("x = { a = 1 }\n", "no setting is one"),
    "a dotted key": ("a.b = 1\n", "no setting has one"),
    "a list in a list": ("x = [[1]]\n", "the Shell keeps such a value as JSON text"),
    "text over several lines": ('x = """a\nb"""\n', "no setting needs it"),
    "a date": ("x = 2026-01-01\n", "no setting is one"),
    "a hexadecimal number": ("x = 0x10\n", "no setting needs it"),
    "a number of more than 80 digits": ("x = " + "1" * 90 + "\n", "the Shell reads a number up to there, so that a hostile file is read fast"),
    "a whole number above 9007199254740992": ("x = 9007199254740993\n", "JavaScript rounds it; no setting goes that far"),
    "a whole number above 2147483647": ("idleLockMin = 4294967297\n", "a whole-number setting of the Shell holds no more than 32 bits; it stays within its limits"),
    "a hexadecimal number in quotes": ('idleLockMin = "0x10"\n', "JavaScript reads it as a number, for the scripts it is no number"),
    "a very large number where text belongs": ("gtkFont = 1e21\n", "each language writes such a number in its own way"),
}


def scripts_read(path):
    """The values the scripts use, or None when they refuse the file."""
    done = subprocess.run([sys.executable, "-I", "-B", str(REPO / "scripts" / "settingsfile.py"), str(path)],
                          capture_output=True, text=True, timeout=60)
    if done.returncode and not done.stderr.startswith("does not parse: "):
        raise AssertionError(done.stderr)
    return None if done.returncode else json.loads(done.stdout)


def shown(v):
    """v as the harness writes it: JSON has no Infinity."""
    if isinstance(v, float) and v in (float("inf"), float("-inf")):
        return "Infinity" if v > 0 else "-Infinity"
    return [shown(x) for x in v] if isinstance(v, list) else v


class Readers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.t = Path(tmp.name)
        shell = cls.t / "shell"
        for name in ("services", "components", "themes", "scripts"):
            shutil.copytree(REPO / name, shell / name)
        shutil.copy(REPO / "Theme.qml", shell / "Theme.qml")
        shutil.copy(REPO / "tests" / "settings_readers.qml", shell / "shell.qml")

        cls.files = {}
        for name, text in [*SAME.items(), *((k, v[0]) for k, v in DIFFERENT.items())]:
            cls.files[name] = cls.t / "in" / f"{len(cls.files)}.toml"
            cls.files[name].parent.mkdir(exist_ok=True)
            cls.files[name].write_bytes(text if isinstance(text, bytes) else text.encode())

        # nothing of the running session: no display, no bus, its own home and runtime folder
        env = {"PATH": os.environ["PATH"], "LANG": "C.UTF-8", "QT_QPA_PLATFORM": "offscreen",
               "DBUS_SYSTEM_BUS_ADDRESS": f"unix:path={cls.t}/no-bus", "READERS_OUT": str(cls.t / "out.json"),
               "READERS_IN": json.dumps([str(p) for p in cls.files.values()])}
        for var, name in (("HOME", "home"), ("XDG_RUNTIME_DIR", "run"), ("XDG_CONFIG_HOME", "home/config"),
                          ("XDG_CACHE_HOME", "home/cache"), ("XDG_STATE_HOME", "home/state"),
                          ("XDG_DATA_HOME", "home/data")):
            (cls.t / name).mkdir(mode=0o700, parents=True, exist_ok=True)
            env[var] = str(cls.t / name)
        done = subprocess.run(["qs", "--no-color", "-p", str(shell / "shell.qml")], env=env, timeout=60,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if not (cls.t / "out.json").exists():
            raise AssertionError("the Shell wrote nothing\n" + done.stdout)
        cls.shell = json.loads((cls.t / "out.json").read_text())

    def test_the_defaults_and_limits_are_the_schemas(self):
        schema = self.shell["schema"]
        defaults = scripts_read(self.t / "no file.toml")
        self.assertEqual(defaults, {k: schema[k]["def"] for k in defaults})
        numbers = [k for k, v in defaults.items() if type(v) is int]
        for far, limit in ((-10**9, "min"), (10**9, "max")):
            path = self.t / "far.toml"
            path.write_text("".join(f"{k} = {far}\n" for k in numbers))
            self.assertEqual({k: scripts_read(path)[k] for k in numbers}, {k: schema[k].get(limit, far) for k in numbers})

    def both(self, name):
        """What the Shell and the scripts make of a file: {key: value}, or None when refused. Of the settings, only
        those the scripts use."""
        theirs = scripts_read(self.files[name])
        ours = self.shell["read"][str(self.files[name])]
        if ours["why"]:
            return None, theirs
        used = scripts_read(self.t / "no file.toml")
        flat = {}
        for k, v in ours["values"]:
            if k in used or k not in self.shell["schema"]:
                flat.setdefault(k, v)
        return flat, theirs and {k: shown(v) for k, v in theirs.items()}

    def test_both_read_the_same(self):
        for name in SAME:
            with self.subTest(name):
                shell, scripts = self.both(name)
                self.assertEqual(shell, scripts)

    def test_the_differences_that_stay(self):
        for name in DIFFERENT:
            with self.subTest(name):
                shell, scripts = self.both(name)
                self.assertNotEqual(shell, scripts, "no difference any more: move it to SAME")
                self.assertIsNotNone(scripts, "only the Shell takes this file")


if __name__ == "__main__":
    unittest.main()
