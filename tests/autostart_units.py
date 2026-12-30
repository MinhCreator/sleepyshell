#!/usr/bin/env python3
"""Programs a Hyprland config starts through `uwsm app --` are recognised like plainly started ones.

Runs `scripts/hyprconf.py programs` and `tools/install.py plan` on configs made here, in a throwaway copy with its own
HOME, and runs the start lines the installer writes with stubs in place of uwsm, grep and the programs. Nothing real is
started. Needs python and sh. Exits 0 when every case passes.

    python3 tests/autostart_units.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# command line: the program the Apps tab shows
SHOWN = {
    "firefox": "firefox",
    "uwsm app -- firefox --new-window": "firefox",
    "exec uwsm app -- /usr/bin/firefox": "firefox",
    "uwsm app firefox": "firefox",
    "uwsm-app -s b -- firefox": "firefox",
    "uwsm app -- firefox.desktop:new-window": "firefox",
    "sleep 1; exec uwsm app -- firefox": "firefox",
    "exec firefox -- page": "firefox",
    # no program can be told from these
    "uwsm app -s b firefox": "uwsm",
    "uwsm app --": "uwsm",
    "uwsm stop": "uwsm",
}


class Autostart(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp(prefix="autostart-"))
        self.addCleanup(shutil.rmtree, self.t)
        for name in ("scripts", "tools", "data", "themes"):
            shutil.copytree(ROOT / name, self.t / "shell" / name)
        self.hypr = self.t / "home/.config/hypr"
        self.hypr.mkdir(parents=True)
        self.bin = self.t / "bin"
        self.bin.mkdir()

    def stub(self, name, text):
        (self.bin / name).write_text("#!/bin/sh\n" + text + "\n")
        (self.bin / name).chmod(0o755)

    def run_script(self, script, *args):
        env = {"PATH": os.environ["PATH"], "HOME": str(self.t / "home"), "LANG": "C.UTF-8"}
        done = subprocess.run([sys.executable, "-I", "-B", str(self.t / "shell" / script), *args], env=env, cwd=self.t,
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def config(self, *calls):
        self.hypr.joinpath("hyprland.lua").write_text(
            'hl.on("hyprland.start", function()\n' + "".join(f"    hl.exec_cmd({c})\n" for c in calls) + "end)\n")

    def test_apps_tab_names_the_program(self):
        self.config(*(f'"{c}", {{ workspace = "1 silent" }}' for c in SHOWN))
        got = [a["app"] for a in self.run_script("scripts/hyprconf.py", "programs")["workspaceApps"]]
        self.assertEqual(dict(zip(SHOWN, got, strict=True)), SHOWN)

    def test_installer_sees_what_already_starts(self):
        for prefix in ("", "exec ", "uwsm app -- ", "exec uwsm app -- "):
            with self.subTest(prefix=prefix):
                self.config(*(f'"{prefix}{c}"' for c in ("awww-daemon", "qs -c sleepyshell", "waybar", "hypridle", "qs -c other")))
                plan = self.run_script("tools/install.py", "plan", "--theming")
                self.assertFalse(plan["module"]["startsShell"])
                self.assertFalse(plan["module"]["startsWallpaper"])
                self.assertTrue(plan["hypr"]["startsHypridle"])
                self.assertEqual([c["name"] for c in plan["hypr"]["conflicts"]], ["waybar", "qs -c other"])

    def test_module_starts_in_its_own_unit_only_under_uwsm(self):
        self.config()
        text = self.run_script("tools/install.py", "plan", "--theming")["module"]["text"]
        lines = re.findall(r'^    hl\.exec_cmd\("(.*)"\) --', text, re.M)
        self.assertEqual(len(lines), 2)
        log = self.t / "log"
        self.stub("uwsm", f'echo "uwsm $*" >> "{log}"')
        for name in ("awww-daemon", "qs"):
            self.stub(name, f'echo "{name} $*" >> "{log}"')
        for in_uwsm, want in ((True, ["uwsm app -- awww-daemon", "uwsm app -- qs -c sleepyshell"]),
                              (False, ["awww-daemon", "qs -c sleepyshell"])):
            with self.subTest(in_uwsm=in_uwsm):
                log.write_text("")
                self.stub("grep", f"exit {0 if in_uwsm else 1}")
                for line in lines:
                    subprocess.run(["/bin/sh", "-c", line], env={"PATH": str(self.bin)}, check=True, timeout=20)
                self.assertEqual([l.strip() for l in log.read_text().splitlines()], want)


if __name__ == "__main__":
    unittest.main(verbosity=2)
