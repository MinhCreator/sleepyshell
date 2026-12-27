import QtQuick
import Quickshell
import qs.services

// The harness of tests/monitor_block.py: the block Sleepysettings writes for an output with quotes in its name.
ShellRoot {
    Component.onCompleted: {
        const name = 'X", disabled = true, y = "';
        const draft = { mode: "1920x1080@60", scale: 1, vrr: 0, transform: 0, bitdepth: 8, cm: "srgb", sdrbrightness: 1, sdrsaturation: 1 };
        const text = Displays.blockText(name, [], draft); // qmllint disable unqualified
        const found = Displays.blocks(text); // qmllint disable unqualified
        const ok = found.length === 1 && found[0].output === name && !/^\s*disabled\s*=/m.test(text)
            && text.includes('output   = "X\\", disabled = true, y = \\""');
        console.log("MONITORTEST " + (ok ? "PASS" : "FAIL the name is one escaped string: " + text.replace(/\n/g, " ")));
        Qt.callLater(Qt.quit);
    }
}
