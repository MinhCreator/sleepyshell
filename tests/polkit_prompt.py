#!/usr/bin/env python3
"""The password prompt: what is typed for one request never goes to the next, and long text keeps the field on screen.

Runs tests/polkit_prompt.qml headless in a throwaway copy of the shell. In that copy the prompt's agent is a
stand-in (no polkit, no PAM, no system bus) and its overlay a plain window. Needs qs. Exits 0 when it passes.

    python3 tests/polkit_prompt.py
"""
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import PRIVATE_BUS, Shell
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
    with Shell("polkit_prompt.qml", "sleepybar") as shell:
        prompt = shell.root / PROMPT
        text = stand_in(prompt.read_text())
        if "PanelWindow {" in text or "Services.Polkit" in text:
            print("polkit_prompt: FAIL the stand-in no longer fits PolkitPrompt.qml")
            return 1
        prompt.write_text(text)
        (prompt.parent / "PolkitAgent.qml").write_text(AGENT)
        # the timeout only fails the test
        out = shell.run(wrap=PRIVATE_BUS, timeout=20)
    passed = "POLKITTEST PASS" in out
    print("polkit_prompt: PASS" if passed else "polkit_prompt: FAIL\n" + out)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
