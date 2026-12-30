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


def scripts_read(path):
    """The values the scripts use, or None when they refuse the file."""
    done = subprocess.run([sys.executable, "-I", "-B", str(REPO / "scripts" / "settingsfile.py"), str(path)],
                          capture_output=True, text=True, timeout=60)
    if done.returncode and not done.stderr.startswith("does not parse: "):
        raise AssertionError(done.stderr)
    return None if done.returncode else json.loads(done.stdout)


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

        # nothing of the running session: no display, no bus, its own home and runtime folder
        env = {"PATH": os.environ["PATH"], "LANG": "C.UTF-8", "QT_QPA_PLATFORM": "offscreen",
               "DBUS_SYSTEM_BUS_ADDRESS": f"unix:path={cls.t}/no-bus", "READERS_OUT": str(cls.t / "out.json")}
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


if __name__ == "__main__":
    unittest.main()
