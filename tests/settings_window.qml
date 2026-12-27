import QtQuick
import Quickshell
import qs
import qs.services
import qs.sleepysettings

// The harness of tests/settings_window.py, which copies it as shell.qml into a throwaway shell folder: the
// real Sleepysettings window on an offscreen screen of a given size. Each step is checked on the frame after
// it, when the layouts have placed everything; the runner holds the only timeout.
ShellRoot {
    id: t

    property var steps: []
    property var check: null
    property int failures: 0

    function expect(ok, what) {
        if (!ok) {
            t.failures++;
            console.log("WINTEST FAIL " + what);
        }
    }
    function find(item, test) {
        if (test(item))
            return item;
        for (const c of item.children) {
            const found = t.find(c, test);
            if (found)
                return found;
        }
        return null;
    }
    function named(name) {
        return t.find(win.contentItem, i => i.objectName === name);
    }
    function bottom(item) {
        return item.mapToItem(win.contentItem, 0, item.height).y;
    }

    Sleepysettings {
        id: win
        open: true
    }

    Connections {
        target: win.contentItem.Window.window
        function onFrameSwapped() {
            Qt.callLater(t.next);
        }
    }

    function next() {
        if (t.check === null) {
            if (t.steps.length === 0)
                return;
            t.check = t.steps.shift();
        }
        // a check that returns false waits for a later frame
        if (t.check() !== false)
            t.check = null;
        win.contentItem.Window.window.update();
    }

    Component.onCompleted: {
        const flick = () => t.named("pageArea");
        const bar = () => t.find(win.contentItem, i => "idleText" in i && "collapsed" in i);
        const page = () => bar().parent;
        const wanted = () => page().implicitHeight + bar().collapsed + 36;
        const fits = () => wanted() <= win.screen.height - win.screenReserve;
        let tallest = 0;

        // the whole window as it opens
        t.steps.push(() => {
            const screen = win.screen.height;
            console.log("WINTEST screen " + win.screen.width + "x" + screen + " wanted " + wanted() + " preferred " + win.implicitHeight + " minimum " + win.minimumSize.height);
            const room = screen - 2 * Theme.exclusive;
            t.expect(win.implicitHeight <= room, "preferred height " + win.implicitHeight + " does not fit in " + room);
            t.expect(win.minimumSize.height <= room, "minimum height " + win.minimumSize.height + " does not fit in " + room);
            if (fits())
                t.expect(win.implicitHeight === wanted() && win.minimumSize.height === wanted(), "a tall screen changed the height");
        });

        // every tab, with the Apply bar up: nothing below the window's edge
        t.steps.push(() => Settings.stage("barHeight", Settings.barHeight + 1));
        t.steps.push(() => bar().collapsed === 0);
        for (const key of win.pages.map(p => p.key)) {
            t.steps.push(() => win.tab = key);
            t.steps.push(() => {
                const f = flick();
                const entries = t.named("appName").parent;
                const note = t.named("linkNote");
                t.expect(f !== null, "no scrolling page area");
                t.expect(t.bottom(bar()) <= win.height, key + ": the Apply bar ends at " + t.bottom(bar()) + " of " + win.height);
                // the tabs column ends above the footer and the open tab is in view, scrolled to if need be
                const tabs = t.named("tabsArea");
                t.expect(tabs !== null, "no scrolling tabs column");
                t.expect((tabs ? t.bottom(tabs) : t.bottom(entries)) <= note.y, key + ": the tabs end under the footer at " + note.y);
                if (tabs && win.currentEntry) {
                    const top = win.currentEntry.mapToItem(tabs, 0, 0).y;
                    t.expect(top >= 0 && top + win.currentEntry.height <= tabs.height + 0.5, key + ": its tab is at " + top + " of " + tabs.height);
                    if (win.screen.height > 1000)
                        t.expect(!tabs.scrolls, key + ": the tabs column scrolls on a tall screen");
                }
                if (!f)
                    return;
                const need = win.current.implicitHeight;
                t.expect(f.contentY === 0, key + ": does not start at the top");
                t.expect(f.contentHeight >= need, key + ": " + need + " px of page in " + f.contentHeight);
                t.expect(f.scrolls === need > f.height, key + ": scrolls " + f.scrolls + " with " + need + " px in " + f.height);
                t.expect(t.find(f, i => i.objectName === "scrollMark").visible === f.scrolls, key + ": scroll mark");
                // the heights as the tabs load their files; from the first tab on, a tab change moves nothing
                tallest = tallest || win.implicitHeight;
                t.expect(win.implicitHeight === tallest, key + ": the window jumps from " + tallest + " to " + win.implicitHeight);
                if (fits())
                    t.expect(!f.scrolls && win.implicitHeight === wanted(), key + ": a tall screen changed the height or scrolls");
                console.log("WINTEST tab " + key + " area " + f.height + (f.scrolls ? " scrolls" : ""));
                f.contentY = f.contentHeight - f.height;
            });
        }

        // "Configure in Config" from another tab brings the file's row into view
        t.steps.push(() => win.tab = "bar");
        t.steps.push(() => FileChecks.configureRequested("colors"));
        // the Bar tab has a staged change: leave() asks first
        t.steps.push(() => Settings.drop(["barHeight"]));
        t.steps.push(() => {
            const dialog = t.find(win.contentItem, i => "askLine" in i);
            dialog.visible = false;
        });
        t.steps.push(() => FileChecks.configureRequested("colors"));
        t.steps.push(() => {
            const f = flick();
            const row = win.current.flashing;
            t.expect(win.tab === "files" && row !== null, "reveal did not reach the Config tab");
            if (!f || !row)
                return;
            const y = row.mapToItem(f, 0, 0).y;
            t.expect(y >= 0 && y + row.height <= f.height + 0.5, "the revealed row is at " + y + " in an area of " + f.height);
        });

        // a window the user or the compositor made shorter: the page gives way, the rest stays
        t.steps.push(() => win.tab = "centre");
        t.steps.push(() => {
            // the file checks answer at their own time and can make a page taller; the window then takes its new
            // preferred height, so the resize is asked again until it holds
            if (win.height !== 560) {
                win.contentItem.Window.window.height = 560;
                return false;
            }
            const f = flick();
            t.expect(f !== null && f.scrolls, "a short window does not scroll");
            t.expect(t.bottom(page()) <= 560, "the page ends at " + t.bottom(page()) + " of 560");
        });

        t.steps.push(() => {
            for (const p of win.pages)
                console.log("WINTEST page " + p.key + " " + p.implicitHeight);
            console.log(t.failures ? "WINTEST DONE with failures" : "WINTEST PASS");
            Qt.quit();
        });
    }
}
