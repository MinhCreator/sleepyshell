pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "Lua.js" as Lua

// Display settings for the settings window's Display tab. Under the Lua config a monitor cannot
// be changed at run time (`hyprctl keyword monitor` fails), so
// this edits ~/.config/hypr/modules/monitors.lua, which Hyprland reloads on save. Only the
// hl.monitor({...}) block of each edited output is rewritten; other blocks, values that were not
// edited and keys the tab does not know (position, mirror, ...) stay as they were. Comments stay
// too, except the ones inside a rewritten block. Apply writes
// through scripts/hyprconf.py write-monitors, which keeps a dated copy first. After it the previous
// file is written back after 15 s unless Keep is pressed, so a mode the panel
// cannot show reverts by itself. When the file was edited by hand meanwhile, only the blocks that
// Apply wrote go back, and one that the hand edit changed stays, with a message.
Singleton {
    id: root

    // the file the Config tab names (pathMonitors, applied); the usual place until it is changed
    readonly property string path: Settings.pathMonitors
    // its name alone, for messages
    readonly property string fileName: path.replace(/^.*\//, "")
    readonly property int revertSeconds: 15

    // connected outputs from hyprctl: {name, model, modes, running, scale}
    property var monitors: []
    property string fileText: ""
    // output name -> {mode, scale, transform, vrr, bitdepth, cm, sdrbrightness, sdrsaturation}, what the tab shows and edits
    //
    // HDR (the field names are from the Hyprland wiki's Monitors page, Fields table, and from
    // `hyprctl monitors -j` of Hyprland 0.56.2, which reports colorManagementPreset, sdrBrightness and sdrSaturation):
    //  - `cm` is the colour management preset, a string, default "srgb"; "hdr" is the HDR preset ("hdredid" uses the monitor's own EDID values;
    //    both count as on here). Off is written as "srgb".
    //  - `sdrbrightness` ("SDR brightness in HDR mode") is a float, default 1.0; the wiki says "Typical brightness value should be in the
    //    1.0 ... 2.0 range" and its example uses 1.2: that is the slider's range and the "around 1.2 to 1.5" of the tip.
    //  - `sdrsaturation` ("SDR saturation in HDR mode") is a float, default 1.0, no range given (its example uses 0.98): the slider is 0.5 to 1.5
    //    in steps of 0.05, an own choice that keeps 1.0 in the middle.
    //  - `bitdepth` 10 (8 or 10, default 8): the wiki's HDR examples set bitdepth = 10 with cm = "hdr"; it does not say it is required, so turning
    //    HDR on also sets the draft's 10-bit colour (the row shows it) and turning it off leaves 10-bit as it is.
    //  The switch is always in the Advanced fold but works only for an output whose EDID advertises HDR (scripts/edid.py hdr: the PQ bit of the
    //  CTA-861 HDR static metadata block); otherwise it is greyed and says why (hdrReason). It is staged like the resolution and goes through the same keep-or-revert countdown, because HDR can blank or wash out a screen.
    property var draft: ({})
    property bool pending: false
    // the script is writing what Apply made; it is stopped after `writeSeconds`
    property bool writing: false
    property int writeSeconds: 10
    property int countdown: 0
    property string backup: ""
    // the dated copy of it
    property string copy: ""
    // what Apply made of it
    property string applied: ""
    // why the last Apply wrote nothing or a revert left something, in plain words ("" when fine)
    property string writeError: ""
    // output name -> { hdr, pq, hlg, maxNits } from the EDID (scripts/edid.py hdr), read when the monitors are
    property var hdr: ({})
    function hasHdr(name) {
        return root.hdr[name]?.hdr === true;
    }
    // why the HDR row is greyed: "" when the monitor advertises HDR
    function hdrReason(name) {
        const h = root.hdr[name];
        if (!h || h.error)
            return "Couldn't read this monitor's capabilities.";
        return h.hdr === true ? "" : "This monitor doesn't report HDR support.";
    }
    function hdrOn(d) {
        return d.cm === "hdr" || d.cm === "hdredid";
    }

    readonly property bool dirty: {
        fileText;
        for (const m of monitors) {
            const d = draft[m.name];
            if (d && JSON.stringify(d) !== JSON.stringify(configured(m.name)))
                return true;
        }
        return false;
    }

    // ---- reading ------------------------------------------------------------------------------

    function unquote(s) {
        return Lua.literal(s) ?? s;
    }

    function num(s, def) {
        if (s === null || s === undefined)
            return def;
        if (s === "true")
            return 1;
        if (s === "false")
            return 0;
        const n = Number(s);
        return isNaN(n) ? def : n;
    }

    // the keys the tab reads and sets
    readonly property var ownKeys: ["output", "mode", "scale", "transform", "vrr", "bitdepth", "cm", "sdrbrightness", "sdrsaturation"]

    // every hl.monitor({...}) call that is no comment: its span, output and [key, raw value] pairs. A block is `supported` only when
    // all of it was read: nothing nested (reserved = {...}), nothing left between the pairs, no key twice, and in the tab's own keys a
    // plain string, number, true or false. Any other block is left alone: a variable or a sum would be shown wrong and written over.
    function blocks(text) {
        const { clean, code } = Lua.scan(text);
        const re = /hl\.monitor\(\s*\{([\s\S]*?)\}\s*\)/g;
        const out = [];
        let m;
        while ((m = re.exec(code)) !== null) {
            const from = m.index + m[0].indexOf("{") + 1;
            const kre = /(\w+)\s*=\s*("_*"|[^,;\n}]+)/g;
            const keys = [];
            let k;
            while ((k = kre.exec(m[1])) !== null) {
                const end = from + k.index + k[0].length;
                keys.push([k[1], clean.slice(end - k[2].length, end).trim()]);
            }
            const o = keys.find(p => p[0] === "output");
            out.push({
                start: m.index,
                end: m.index + m[0].length,
                output: o ? unquote(o[1]) : "",
                keys: keys,
                supported: !m[1].includes("{") && /^[\s,;]*$/.test(m[1].replace(kre, "")) && new Set(keys.map(p => p[0])).size === keys.length
                    && keys.every(p => !ownKeys.includes(p[0]) || Lua.literal(p[1]) !== null || /^(true|false|-?\d+(\.\d*)?|-?\.\d+)$/.test(p[1]))
            });
        }
        return out;
    }

    // what the file says for an output, filled in from the running state where it says nothing
    function configured(name) {
        const mon = monitors.find(x => x.name === name);
        const b = blocks(fileText).find(x => x.output === name);
        const get = k => {
            const p = b ? b.keys.find(q => q[0] === k) : null;
            return p ? unquote(p[1]) : null;
        };
        return {
            mode: get("mode") ?? (mon ? mon.running : "preferred"),
            scale: num(get("scale"), mon ? mon.scale : 1),
            transform: num(get("transform"), 0),
            vrr: num(get("vrr"), 0),
            bitdepth: num(get("bitdepth"), 8),
            cm: get("cm") ?? "srgb",
            sdrbrightness: num(get("sdrbrightness"), 1),
            sdrsaturation: num(get("sdrsaturation"), 1)
        };
    }

    function editable(name) {
        const b = blocks(fileText).find(x => x.output === name);
        return !b || b.supported;
    }

    // what `configured` said when the draft was last brought up to date: a value that differs from it was edited in the tab
    property var base: ({})

    function resetDraft() {
        const d = {};
        for (const m of monitors)
            d[m.name] = configured(m.name);
        base = d;
        draft = d;
        writeError = "";
    }

    // the file or the running state changed: values that were not edited follow it, unapplied edits stay (review 3, F7)
    function follow() {
        const b = Object.assign({}, base), d = Object.assign({}, draft);
        for (const m of monitors) {
            const c = configured(m.name), old = b[m.name], mine = d[m.name];
            b[m.name] = c;
            d[m.name] = Object.assign({}, c);
            for (const k in c)
                if (old && mine && mine[k] !== old[k])
                    d[m.name][k] = mine[k];
        }
        base = b;
        draft = d;
    }

    function setDraft(name, key, value) {
        const d = Object.assign({}, draft);
        d[name] = Object.assign({}, d[name]);
        d[name][key] = value;
        draft = d;
    }

    // several keys of one output at once
    function setDraftKeys(name, values) {
        const d = Object.assign({}, draft);
        d[name] = Object.assign({}, d[name], values);
        draft = d;
    }

    // the revert arrow of a row: these keys of this output go back to what the file says now
    function revertKeys(name, keys) {
        const c = configured(name);
        const v = {};
        for (const k of keys)
            v[k] = c[k];
        setDraftKeys(name, v);
    }

    // does the draft of this output differ from the file in one of these keys?
    function changed(name, keys) {
        const d = draft[name];
        if (!d)
            return false;
        const c = configured(name);
        return keys.some(k => d[k] !== c[k]);
    }

    // take the colour management key out of this monitor's block (the notice about an HDR line on a monitor that has none); written by Apply
    function removeCm(name) {
        setDraftKeys(name, { cm: "" });
    }

    // HDR on or off: on also asks for 10-bit colour (see the note on `draft`)
    function setHdr(name, on) {
        // a monitor that does not report HDR is never switched into it
        if (on && !hasHdr(name))
            return;
        setDraftKeys(name, on ? { cm: "hdr", bitdepth: 10 } : { cm: "srgb" });
    }

    function setMonitors(json) {
        let list;
        try {
            list = JSON.parse(json);
        } catch (e) {
            console.warn("Displays: hyprctl monitors: " + e);
            return;
        }
        const size = v => {
            const mm = v.match(/^(\d+)x(\d+)@([\d.]+)$/);
            return mm ? [Number(mm[1]) * Number(mm[2]), Number(mm[3])] : [0, 0];
        };
        // virtual monitors named "sleepytest…" are for testing: left out of the Display tab
        monitors = list.filter(m => !String(m.name).startsWith("sleepytest")).map(m => {
            const modes = [];
            for (const s of m.availableModes ?? []) {
                const v = s.replace(/Hz$/, "");
                if (!modes.includes(v))
                    modes.push(v);
            }
            modes.sort((a, b) => {
                const ka = size(a), kb = size(b);
                return kb[0] - ka[0] || kb[1] - ka[1];
            });
            return {
                name: m.name,
                model: (m.model ?? "").trim(),
                modes: modes,
                running: m.width + "x" + m.height + "@" + Number(m.refreshRate).toFixed(2),
                scale: m.scale,
                vrrActive: m.vrr === true
            };
        });
        if (!pending)
            follow();
        root.readHdr();
    }

    // which of the outputs advertise HDR: read once for the names that are there now
    function readHdr() {
        const names = monitors.map(m => m.name).filter(n => /^[A-Za-z0-9._-]+$/.test(n));
        if (names.length === 0 || JSON.stringify(names) === root.hdrAsked)
            return;
        root.hdrAsked = JSON.stringify(names);
        edid.command = ["python3", "-I", root.edidScript, "hdr"].concat(root.edidArgs, names);
        edid.running = true;
    }
    property string hdrAsked: ""
    readonly property string edidScript: Quickshell.shellPath("scripts/edid.py")
    // extra arguments for the script; a test copy can put --root DIR here to read fixture EDIDs
    readonly property var edidArgs: []

    // ---- writing ------------------------------------------------------------------------------

    function fmtScale(s) {
        return String(Number(Number(s).toFixed(2)));
    }

    // a plain Lua number for sdrbrightness and sdrsaturation (two decimals at most)
    function fmtNum(s) {
        return String(Number(Number(s).toFixed(2)));
    }

    // one hl.monitor block, keys in their old order, values from the draft. A new block gets the usual keys, transform and
    // bitdepth only when they differ from Hyprland's default; with `was` (what the file says) only the values that differ
    // from it are written, so "auto", 1.333333 or a key that is not there stay that way
    function blockText(name, keys, d, was) {
        const same = k => was !== undefined && (k === "output" || k === "position" || d[k] === was[k]);
        const set = {
            output: Lua.str(name),
            mode: Lua.str(d.mode),
            scale: Lua.str(fmtScale(d.scale)),
            vrr: String(d.vrr),
            transform: String(d.transform),
            bitdepth: String(d.bitdepth),
            cm: Lua.str(d.cm),
            sdrbrightness: fmtNum(d.sdrbrightness),
            sdrsaturation: fmtNum(d.sdrsaturation)
        };
        const quiet = {
            transform: "0",
            bitdepth: "8",
            cm: '"srgb"',
            sdrbrightness: "1",
            sdrsaturation: "1"
        };
        const have = keys.map(p => p[0]);
        // an empty `cm` in the draft means "take the key out of the block" (the HDR notice's Remove it): only that key goes
        const pairs = keys.filter(p => !(p[0] === "cm" && d.cm === "")).map(p => [p[0], same(p[0]) ? p[1] : set[p[0]] ?? p[1]]);
        for (const k of ["output", "mode", "position", "scale", "vrr", "transform", "bitdepth", "cm", "sdrbrightness", "sdrsaturation"]) {
            if (have.includes(k) || same(k) || (k === "cm" && d.cm === ""))
                continue;
            if (k === "position")
                pairs.push([k, '"auto"']);
            else if (quiet[k] !== set[k])
                pairs.push([k, set[k]]);
        }
        const w = Math.max(...pairs.map(p => p[0].length));
        return "hl.monitor({\n" + pairs.map(p => "    " + p[0].padEnd(w) + " = " + p[1] + ",").join("\n") + "\n})";
    }

    function compose() {
        let text = fileText;
        const bs = blocks(text);
        const edits = [];
        const appends = [];
        for (const m of monitors) {
            const d = draft[m.name];
            const c = configured(m.name);
            // only the monitors that were edited
            if (!d || JSON.stringify(d) === JSON.stringify(c))
                continue;
            const b = bs.find(x => x.output === m.name);
            if (!b)
                appends.push(blockText(m.name, [], d));
            else if (b.supported)
                edits.push([b.start, b.end, blockText(m.name, b.keys, d, c)]);
        }
        edits.sort((a, b) => b[0] - a[0]);
        for (const e of edits)
            text = text.slice(0, e[0]) + e[2] + text.slice(e[1]);
        for (const a of appends)
            text = text.replace(/\s*$/, "") + "\n\n" + a + "\n";
        return text;
    }

    // why `compose` cannot write the draft, or "": an edited monitor without a block needs one at the end of the file
    function refusal() {
        const { code } = Lua.scan(fileText);
        const bs = blocks(fileText);
        const adds = monitors.some(m => draft[m.name] && JSON.stringify(draft[m.name]) !== JSON.stringify(configured(m.name)) && !bs.some(b => b.output === m.name));
        if (adds && Lua.endsInReturn(code))
            return fileName + " ends in a return, and Lua allows nothing after it, so a monitor can't be added here. Open the file and add it by hand above the return. Your changes are still there to apply.";
        return "";
    }

    // a new monitors file (FileChecks "Create", the file is missing): a header and one block for each connected output as it is set now
    function createFile() {
        let text = "-- Monitors, written by Sleepysettings (Display tab). Hyprland loads this file with a require line in hyprland.lua.\n";
        for (const m of monitors)
            text += "\n" + blockText(m.name, [], configured(m.name)) + "\n";
        // one that was made by hand meanwhile stays
        fileText = onDisk();
        if (fileText !== "")
            return;
        if (!write(text))
            writeError = fileName + " could not be written.";
        fileText = onDisk();
    }

    // the text of the file now, "" when there is none
    function onDisk() {
        file.reload();
        // text() waits for the read, `loaded` does not
        const text = file.text();
        return file.loaded ? text : "";
    }

    // writes the file here, without the script; false when it does not hold the text afterwards
    function write(text) {
        file.setText(text);
        requery.restart();
        return onDisk() === text;
    }

    function apply() {
        if (pending || writing || !dirty)
            return;
        writeError = refusal();
        if (writeError !== "")
            return;
        backup = fileText;
        applied = compose();
        writing = true;
        writer.command = ["timeout", "-k", "1", String(writeSeconds), "python3", "-I", HyprConfig.script, "write-monitors", path];
        writer.stdinEnabled = true;
        writer.running = true;
    }

    // the script ended; `answer` is null when it was stopped or broke
    function written(answer) {
        fileText = onDisk();
        // stopped halfway: the file holds only the start of the new text
        if (!answer && fileText !== applied && fileText !== backup && applied.startsWith(fileText)) {
            write(backup);
            fileText = onDisk();
        }
        // what is on disk counts, not only the answer: with the new text there the screen can be dark, and only the countdown brings it back
        if (answer?.ok || fileText === applied) {
            copy = answer?.backup ?? "";
            countdown = revertSeconds;
            pending = true;
            tick.restart();
            requery.restart();
        } else {
            follow();
            writeError = (answer?.message || fileName + " could not be written.") + " Your changes are still there to apply.";
        }
        writing = false;
    }

    function keep() {
        tick.stop();
        pending = false;
        // the kept file is the new starting point
        resetDraft();
    }

    // written here and not by the script: with a dark screen this is the only way back, so it needs no other program
    function revert() {
        tick.stop();
        // the file can have been edited by hand since Apply; a file that is gone is written again
        const now = onDisk();
        const back = file.loaded && now !== applied ? undo(now) : { text: backup, left: [] };
        if (!(file.loaded && back.text === now) && !write(back.text)) {
            // tried again after another countdown, from what the file holds by then
            backup = back.text;
            applied = fileText = onDisk();
            writeError = fileName + " could not be written, so the old settings are not back yet. This is tried again after the countdown."
                + (copy !== "" ? " The old file is kept as " + copy.replace(/^.*\//, "") + "." : "");
            countdown = revertSeconds;
            tick.restart();
            return;
        }
        fileText = back.text;
        pending = false;
        resetDraft();
        if (back.left.length > 0)
            writeError = fileName + " was changed by hand during the countdown, so the new values of " + back.left.join(", ") + " were not taken back. Open the file and check them.";
    }

    // `text` with every block that is still as Apply wrote it put back to what it was before; `left`: the outputs whose block is not
    function undo(text) {
        const firsts = t => new Map(blocks(t).reverse().map(b => [b.output, t.slice(b.start, b.end)]));
        const before = firsts(backup);
        const left = [];
        for (const [name, block] of firsts(applied)) {
            const old = before.get(name) ?? "";
            if (block === old || (firsts(text).get(name) ?? "") === old)
                continue;
            const same = blocks(text).filter(b => b.output === name && text.slice(b.start, b.end) === block);
            // a block that Apply added goes, but not out of the middle of other code
            if (same.length !== 1 || (old === "" && !Lua.standsAlone(Lua.scan(text).code, same[0].start, same[0].end)))
                left.push(name);
            else if (old === "")
                text = text.slice(0, same[0].start).replace(/\n\n$/, "\n") + text.slice(same[0].end).replace(/^\n/, "");
            else
                text = text.slice(0, same[0].start) + old + text.slice(same[0].end);
        }
        return { text: text, left: left };
    }

    function refresh() {
        query.running = true;
        file.reload();
    }

    FileView {
        id: file
        path: root.path
        watchChanges: true
        // in place, so Hyprland's watch on the file sees a plain modification
        atomicWrites: false
        // at once, both ways: revert() must see what is on disk now, after the write of Apply
        blockWrites: true
        blockAllReads: true
        onFileChanged: reload()
        onLoaded: {
            // half a file can be there while the script writes; `written` reads it
            if (root.writing)
                return;
            root.fileText = text();
            if (!root.pending)
                root.follow();
        }
    }

    Process {
        id: query
        command: ["hyprctl", "monitors", "all", "-j"]
        stdout: StdioCollector {
            onStreamFinished: root.setMonitors(text)
        }
    }

    Process {
        id: writer
        // both texts go in on stdin and stdin is closed at once, so the script reads all of it
        onStarted: {
            write(JSON.stringify({ old: root.backup, new: root.applied }));
            stdinEnabled = false;
        }
        stdout: StdioCollector {
            id: writerOut
        }
        onExited: {
            let answer = null;
            try {
                answer = JSON.parse(writerOut.text);
            } catch (e) {}
            root.written(answer);
        }
    }

    Process {
        id: edid
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    root.hdr = JSON.parse(text);
                } catch (e) {
                    root.hdr = {};
                }
            }
        }
    }

    Component.onCompleted: query.running = true

    // the running mode settles a moment after Hyprland reloads the file
    Timer {
        id: requery
        interval: 1500
        onTriggered: query.running = true
    }

    Timer {
        id: tick
        interval: 1000
        repeat: true
        onTriggered: {
            root.countdown -= 1;
            if (root.countdown <= 0)
                root.revert();
        }
    }
}
