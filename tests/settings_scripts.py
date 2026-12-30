#!/usr/bin/env python3
"""The theme script, the idle script and the Installer take the same values from sleepysettings.toml as the Shell does.

Runs each script in a throwaway copy with its own HOME; the outside programs are stubs that record their call. Needs only
python. tests/settings_readers.py holds the scripts' reader against the Shell's own.

    python3 -I tests/settings_scripts.py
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
STUBS = {
    "awww": 'case $1 in img) echo "$2" >"$T/wallpaper" ;; esac',
    "magick": "echo '1: (1,2,3) #112233 srgb(1,2,3)'",
    "matugen": 'echo "$*" >"$T/matugen"',
    "notify-send": 'echo "$*" >>"$T/told"',
    "systemctl": "exit 1",
    "hyprctl": "exit 1",
}


class Scripts(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t = Path(tmp.name)
        self.shell = self.t / "shell"
        for name in ("scripts", "themes", "tools"):
            shutil.copytree(REPO / name, self.shell / name)
        for name in ("home", "bin", "proc", "run"):
            (self.t / name).mkdir(mode=0o700)
        for name, body in STUBS.items():
            (self.t / "bin" / name).write_text(f"#!/bin/sh\n{body}\n")
            (self.t / "bin" / name).chmod(0o755)
        self.env = {
            "PATH": f"{self.t}/bin:/usr/bin:/bin", "T": str(self.t), "HOME": str(self.t / "home"), "LANG": "C.UTF-8",
            "XDG_RUNTIME_DIR": str(self.t / "run"), "THEME_PROC": str(self.t / "proc"),
            "SLEEPYSHELL_HYPRIDLE_PROC": str(self.t / "proc"), "SLEEPYSHELL_HYPRIDLE_SERVICE": "none",
            "DBUS_SYSTEM_BUS_ADDRESS": f"unix:path={self.t}/no-bus",
        }

    def settings(self, text, name="sleepysettings.toml"):
        (self.shell / name).write_bytes(text.encode())

    def run_script(self, name, *args):
        return subprocess.run([sys.executable, "-I", "-B", str(self.shell / name), *args], env=self.env, cwd=self.t,
                              capture_output=True, text=True, timeout=60)

    def idle(self):
        """The hypridle.conf the idle script makes."""
        done = self.run_script("scripts/idle.py", "--print", "--ac")
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def theme(self, folder):
        """What a theme run gives matugen, with one picture in `folder` (below the temporary folder)."""
        (self.t / folder).mkdir(parents=True)
        (self.t / folder / "a.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        done = self.run_script("scripts/theme.py")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.t / (self.t / "wallpaper").read_text().strip(), self.t / folder / "a.png")
        return (self.t / "matugen").read_text()

    def plan(self):
        """What the Installer would do."""
        done = self.run_script("tools/install.py", "plan")
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_a_key_in_two_sections_the_first_wins(self):
        self.settings('[idle]\nidleLock = false\nlockBeforeSleep = false\n[theme]\nthemeMode = "light"\n[files]\n'
                      'pathColors = "~/first.json"\n[other]\nidleLock = true\nthemeMode = "dark"\npathColors = "~/last.json"\n')
        self.assertNotIn("on-timeout = loginctl lock-session", self.idle())
        self.assertIn("--mode light", self.theme("home/Pictures/Wallpapers"))
        self.assertEqual(self.plan()["colors"], f"{self.t}/home/first.json")

    def test_a_byte_order_mark_is_accepted(self):
        self.settings('\ufeff[idle]\nidleLockMin = 42\n[theme]\nthemeMode = "light"\n[files]\npathColors = "~/mine.json"\n')
        self.assertIn("timeout = 2520\n", self.idle())
        self.assertIn("--mode light", self.theme("home/Pictures/Wallpapers"))
        self.assertEqual(self.plan()["colors"], f"{self.t}/home/mine.json")

    def test_a_key_above_the_first_section_counts(self):
        self.settings('pathColors = "~/mine.json"\nidleLockMin = 42\nthemeMode = "light"\n[bar]\nbarHeight = 30\n')
        self.assertEqual(self.plan()["colors"], f"{self.t}/home/mine.json")
        self.assertIn("timeout = 2520\n", self.idle())
        self.assertIn("--mode light", self.theme("home/Pictures/Wallpapers"))

    def test_a_number_where_text_belongs_is_read_as_text(self):
        self.settings("[theme]\nwallpaperDir = 5\n")
        self.theme("5")

    def test_a_list_where_text_belongs_gives_the_default(self):
        self.settings('[theme]\nwallpaperDir = ["a"]\n[files]\npathColors = ["a"]\n')
        self.theme("home/Pictures/Wallpapers")
        self.assertEqual(self.plan()["colors"], f"{self.t}/home/.local/state/quickshell/colors.json")

    def test_the_old_file_is_read_while_the_new_one_does_not_exist(self):
        self.settings('{"idleLockMin": 42, "themeMode": "light", "pathColors": "~/mine.json"}', "settings.json")
        self.assertIn("timeout = 2520\n", self.idle())
        self.assertIn("--mode light", self.theme("home/Pictures/Wallpapers"))
        self.assertEqual(self.plan()["colors"], f"{self.t}/home/mine.json")
        self.settings("[bar]\n")
        self.assertIn("timeout = 600\n", self.idle())

    def test_a_file_that_does_not_parse_changes_nothing_and_says_why(self):
        # far too many brackets also break the parser itself
        for bad in ('[idle]\nidleLockMin = \n', "a = 1\nb = " + "[" * 100000):
            with self.subTest(bad[:30]):
                self.settings(bad)
                (self.t / "told").unlink(missing_ok=True)
                conf = self.t / "home/.config/hypr/hypridle.conf"
                done = self.run_script("scripts/idle.py", "--create")
                self.assertEqual((done.returncode, conf.exists()), (9, False), done.stderr)
                self.assertIn("hypridle.conf wasn't changed", (self.t / "told").read_text())
                done = self.run_script("scripts/theme.py")
                self.assertEqual(done.returncode, 9, done.stderr)
                self.assertFalse((self.t / "wallpaper").exists() or (self.t / "matugen").exists())
                self.assertIn("theme weren't changed", (self.t / "told").read_text())


if __name__ == "__main__":
    unittest.main()
