import QtQuick
import Quickshell
import Quickshell.Io
import qs.services
import qs.sleepybar.widgets.clock
import qs.sleepybar.popups.keyboard
import qs.sleepybar.popups.wallpaper

// The harness of tests/theme_run_bar.py, which copies it as shell.qml into a throwaway shell folder. Each step starts
// the theme script the way a click does; the next one follows once the stand-in script has written that it ran.
// The linter cannot find the "qs" modules, so it takes every use of them for an unknown name:
// qmllint disable
ShellRoot {
    id: t
    property int step: 0
    // the Notifications the steps give
    readonly property int failed: Number(Quickshell.env("SAID"))
    readonly property var steps: [
        () => centre.theme([]),
        () => centre.theme(["--palette"]),
        () => picker.pick("/tmp/a b.png"),
        () => picker.shuffle(),
        () => osk.fnAction("p"),
        () => timer.tick(),
        () => timer.tick(),
        () => timer.tick(),
        () => timer.tick(),
        () => timer.tick(),
        () => timer.tick(),
        () => timer.tick(),
        () => picker.pick("/tmp/moving.webp"),
        () => picker.pick("/tmp/a.png"),
        () => {
            picker.pick("/tmp/a.png");
            osk.fnAction("r");
        }
    ]

    function lines(file) {
        return file.text().split("\n").length - 1;
    }
    function look() {
        if (t.lines(ran) >= t.step && t.step < t.steps.length)
            t.steps[t.step++]();
        else if (t.step === t.steps.length && t.lines(ran) > t.step && t.lines(said) === t.failed) {
            t.step++;
            // a damaged settings file: nothing runs, and that is told once
            Settings.broken = true;
            picker.shuffle();
            centre.theme([]);
        } else if (t.lines(said) > t.failed)
            Qt.quit();
    }

    component Log: FileView {
        blockAllReads: true
        watchChanges: true
        onFileChanged: {
            reload();
            t.look();
        }
    }
    Log {
        id: ran
        path: Quickshell.env("TEST") + "/ran"
    }
    Log {
        id: said
        path: Quickshell.env("TEST") + "/said"
    }

    QtObject {
        id: island
        property bool open: true
        property real sideDepth: 0
    }
    QtObject {
        id: bar
        readonly property var screen: Quickshell.screens[0]
    }
    FloatingWindow {
        ControlCentre {
            id: centre
            centre: island
        }
    }
    WallpaperPicker {
        id: picker
        bar: bar
    }
    OskPanel {
        id: osk
        bar: bar
    }
    WallpaperTimer {
        id: timer
        loginDelayMs: 3600000
    }

    // the timer does nothing while it is switched off
    Connections {
        target: Settings
        function onCommitted() {
            t.look();
        }
    }
    Component.onCompleted: Settings.commitValues({ wallpaperAuto: true })
}
