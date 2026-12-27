pragma Singleton
import Quickshell
import Quickshell.Hyprland

// Tracks the one open dropdown so opening another closes it, and a name registry for
// `qs ipc call sleepybar toggle <name>` (clock, audio, network, privacy, wallpaper).
// Every screen has its own set of surfaces, so a name maps to a list and toggle picks the one
// on the focused monitor; surfaces unregister when their screen goes away.
// toggle takes names from outside (IPC, Hyprland's custom events), so a name that was never registered is refused
// with one log line and changes nothing; only the map's own keys count, not names inherited from Object
// ("constructor", "__proto__", "hasOwnProperty"), which would be found and then throw.
Singleton {
    property var current: null
    property var byName: ({})

    function register(name, p) {
        const l = byName[name] ?? [];
        l.push(p);
        byName[name] = l;
    }

    function unregister(name, p) {
        const l = byName[name];
        if (l)
            byName[name] = l.filter(x => x !== p);
        if (current === p)
            current = null;
    }

    function toggle(name) {
        if (typeof name !== "string" || !Object.prototype.hasOwnProperty.call(byName, name)) {
            // JSON.stringify keeps a name with a line break on this one line
            console.warn("popouts: no popup named " + JSON.stringify(String(name)) + "; nothing changed. Known: "
                + Object.keys(byName).sort().join(", "));
            return;
        }
        const l = byName[name];
        if (l.length === 0)
            return;
        const mon = Hyprland.focusedMonitor;
        const p = l.find(x => mon && x.bar && x.bar.screen && x.bar.screen.name === mon.name) ?? l[0];
        p.open = !p.open;
    }

    function opened(p) {
        if (current && current !== p)
            current.open = false;
        current = p;
    }

    function closed(p) {
        if (current === p)
            current = null;
    }
}
