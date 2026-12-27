#!/usr/bin/env python3
"""The password prompt: what is typed for one request never goes to the next, and long text keeps the field on screen.

Runs tests/polkit_prompt.qml headless in a throwaway copy of the shell. In that copy the prompt's agent is a
stand-in (no polkit, no PAM, no system bus) and its overlay a plain window. Needs qs. Exits 0 when it passes.

    python3 tests/polkit_prompt.py
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROMPT = "sleepybar/popups/polkit/PolkitPrompt.qml"
AGENT = """import QtQuick

QtObject {
    property var flow: null
    readonly property bool isActive: flow !== null
}
"""


def stand_in(text):
    """The prompt without what needs the real session: the polkit module and the layer surface."""
    text = text.replace("import Quickshell.Services.Polkit\n", "")
    text = re.sub(r"PanelWindow \{\n        id: win\n.*?(?=        onVisibleChanged)",
                  "FloatingWindow {\\n        id: win\\n        visible: root.shown\\n"
                  "        implicitWidth: 800\\n        implicitHeight: 600\\n\\n", text, flags=re.S)
    return text.replace("    id: root\n", "    id: root\n\n    property alias testAgent: agent\n"
                        "    property alias testField: field\n    property alias testCard: card\n", 1)


def main():
    tmp = Path(tempfile.mkdtemp(prefix="polkittest-"))
    try:
        shell = tmp / "shell"
        shell.mkdir()
        for name in ("services", "components", "themes", "scripts", "sleepybar"):
            shutil.copytree(ROOT / name, shell / name)
        shutil.copy(ROOT / "Theme.qml", shell / "Theme.qml")
        shutil.copy(ROOT / "tests" / "polkit_prompt.qml", shell / "shell.qml")
        prompt = shell / PROMPT
        text = stand_in(prompt.read_text())
        if "PanelWindow {" in text or "Services.Polkit" in text:
            print("polkit_prompt: FAIL the stand-in no longer fits PolkitPrompt.qml")
            return 1
        prompt.write_text(text)
        (prompt.parent / "PolkitAgent.qml").write_text(AGENT)
        # nothing of the running session: no display, no bus of either kind, its own home and runtime folder
        env = {"PATH": os.environ["PATH"], "LANG": "C.UTF-8", "QT_QPA_PLATFORM": "offscreen",
               "DBUS_SYSTEM_BUS_ADDRESS": f"unix:path={tmp}/no-system-bus"}
        for var, name in (("HOME", "home"), ("XDG_RUNTIME_DIR", "run"), ("XDG_CONFIG_HOME", "home/config"),
                          ("XDG_CACHE_HOME", "home/cache"), ("XDG_STATE_HOME", "home/state"),
                          ("XDG_DATA_HOME", "home/data")):
            (tmp / name).mkdir(mode=0o700, parents=True, exist_ok=True)
            env[var] = str(tmp / name)
        # the timeout only fails the test
        out = subprocess.run(["dbus-run-session", "--", "timeout", "20", "qs", "--no-color", "-p", str(shell / "shell.qml")],
                             env=env, timeout=30, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout
        passed = "POLKITTEST PASS" in out
        print("polkit_prompt: PASS" if passed else "polkit_prompt: FAIL\n" + out)
        return 0 if passed else 1
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    sys.exit(main())
