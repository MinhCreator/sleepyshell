pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "Lua.js" as Lua
import "KeyNames.js" as KeyNames

// Keybinds for the settings window's Keybinds tab. `hyprctl binds -j` only reports "__lua" for Lua binds (checked under the Lua
// config: just __lua and an index, no action text), so the list is read from the config files themselves. That is every file Hyprland loads: HyprConfig runs scripts/hyprconf.py, which starts at hyprland.lua, follows each
// require and reads the hl.bind calls of all of them, with the variables, app.* from programs.lua and numeric loops resolved. Each
// bind carries its file and line; the tab shows the file on hover and opens it. The old parser below (binds.lua only) stays as the
// fallback for when hyprconf.py cannot run (no python3, no hyprland.lua). Binds added in the tab go to the sleepybinds file (Config
// tab), edited in place by this file (a removed bind's line is deleted, an added one appended, everything else in the file is left
// alone); it counts as "added here" and is not listed again among the built-in ones. Hyprland reloads it on save, if it loads it.
Singleton {
    id: root

    readonly property string dir: HyprConfig.dir
    // the Hyprland config that requires the modules (read only here: the Config tab shows it)
    readonly property string mainPath: HyprConfig.main !== "" ? HyprConfig.main : dir + "/hyprland.lua"
    // the file the Config tab names (pathCustombinds, applied); whether Hyprland loads it is FileChecks' question
    readonly property string customPath: Settings.pathCustombinds
    readonly property string defaultCustomPath: HyprMain.part("sleepybinds") // qmllint disable unqualified
    // the fallback's binds file, when hyprconf.py gave no answer
    readonly property string fallbackBindsPath: HyprMain.part("binds") // qmllint disable unqualified

    property string bindsText: ""
    property string programsText: ""
    property string customText: ""
    property string mainText: ""

    // hyprland.lua loads the custombinds file (the discovery says so; without it, the old test: the require line for sleepybinds.lua)
    readonly property bool customRequired: HyprConfig.ok ? HyprConfig.isLoaded(customPath) : /^\s*require\(\s*["'](?:modules\.)?sleepybinds["']\s*\)/m.test(mainText)
    // the binds written to customPath load (without the discovery: and customPath is the file the line names)
    readonly property bool customEnabled: HyprConfig.ok ? customRequired : customRequired && customPath === defaultCustomPath
    readonly property var app: parseAssignments(programsText, /(\w+)\s*=\s*"((?:[^"\\]|\\.)*)"/g)
    readonly property var vars: {
        const v = parseAssignments(bindsText, /local\s+(\w+)\s*=\s*"((?:[^"\\]|\\.)*)"/g);
        // the workspace loop in binds.lua: `for i = 1, 10 do local key = i % 10`
        v.key = "1…0";
        v.i = "1…10";
        return v;
    }
    // [{combo, keys, action, run, group, flags, note, custom, index, file, line}]: the built-in binds, from every file Hyprland loads
    // (HyprConfig), without the sleepybinds file's, which are the "added here" ones below; from binds.lua alone when the discovery failed
    readonly property bool discovered: HyprConfig.ok
    readonly property var binds: HyprConfig.ok ? fromDiscover(HyprConfig.binds.filter(b => b.file !== customPath)) : parse(bindsText, false).map(b => Object.assign(b, { file: fallbackBindsPath, line: 0 }))
    // every file a built-in bind was found in (the Config tab's "Keybind files"), in the order found
    readonly property var bindFiles: {
        const out = [];
        for (const b of binds)
            if (!out.includes(b.file))
                out.push(b.file);
        return out;
    }
    // what the discovery could not turn into a bind (a Lua function as the action, an unknown dispatcher), for a hint
    readonly property int unreadableCount: HyprConfig.ok ? HyprConfig.unreadable.length : 0
    readonly property var fileCustom: parse(customText, true)
    // added and removed binds wait here until Apply (null: nothing staged)
    property var staged: null
    // the file's binds the draft removes (their `id`); Apply deletes only these, so a line written meanwhile by hand stays
    property var removed: []
    readonly property bool dirty: staged !== null
    readonly property var custom: staged === null ? fileCustom : staged.map((b, i) => ({
                combo: b.combo,
                keys: b.combo.split("+").map(x => x.trim()).filter(x => x !== ""),
                action: b.src ? (fileCustom.find(f => f.id === b.id)?.action ?? "Run " + b.run) : (b.action ?? "Run " + b.run),
                run: b.run,
                group: groupOf(b.combo, b.src ? "Run " + b.run : (b.action ?? "Run " + b.run), b.run),
                flags: b.src ? (fileCustom.find(f => f.id === b.id)?.flags ?? []) : (b.flags ?? []),
                note: "",
                custom: true,
                index: i,
                src: b.src ?? "",
                id: b.id ?? "",
                alone: fileCustom.find(f => f.id === b.id)?.alone ?? true,
                oneKey: fileCustom.find(f => f.id === b.id)?.oneKey ?? true,
                lua: b.lua ?? "",
                file: customPath,
                line: fileCustom.find(f => f.id === b.id)?.line ?? 0
            }))
    readonly property var all: binds.concat(custom)

    // ---- the discovery's binds (scripts/hyprconf.py) ------------------------------------------

    // hyprconf.py binds -> the tab's shape. A bind a numeric loop made (workspaces 1 to 10) is one row: its keys "1…0" and its
    // action with the number range ("Go to workspace 1…10"), as the old parser showed it.
    function fromDiscover(list) {
        const rows = [];
        const loops = new Map();
        for (const b of list) {
            if (b.from_loop) {
                const k = b.file + ":" + b.line;
                if (loops.has(k)) {
                    loops.get(k).push(b);
                    continue;
                }
                loops.set(k, [b]);
                rows.push({ loop: loops.get(k) });
            } else {
                rows.push({ one: b });
            }
        }
        return rows.map((r, i) => {
            let b, key, action, covers;
            if (r.one) {
                b = r.one;
                key = b.key;
                action = b.action;
            } else {
                b = r.loop[0];
                const z = r.loop[r.loop.length - 1];
                // the keys the loop really binds: "1…0" does not say which
                covers = r.loop.map(x => keysOf(x.mods.concat([x.key]).join(" + "))[0]);
                key = r.loop.length > 1 && z.key !== b.key ? b.key + "…" + z.key : b.key;
                const ta = b.action.split(" "), tz = z.action.split(" ");
                action = ta.map((t, j) => tz[j] !== undefined && tz[j] !== t ? t + "…" + tz[j] : t).join(" ");
            }
            const keys = b.mods.concat([key]);
            const combo = keys.join(" + ");
            const run = action.startsWith("Run ") ? action.slice(4) : "";
            // a trailing comment on the bind's line, when it has one
            const note = (String(b.raw ?? "").match(/\)\s+--\s+([^"'()]+)$/) ?? ["", ""])[1].trim();
            return {
                combo: combo,
                keys: keys,
                covers: covers,
                action: action,
                run: run,
                group: groupOf(combo, action, run),
                flags: (b.flags ?? []).filter(f => ["locked", "repeating", "mouse", "release"].includes(f)),
                note: note,
                custom: false,
                index: i,
                src: "",
                file: b.file,
                line: b.line,
                // the bind's line as written (an app.* name in it says what kind of app it opens) and the comment
                // block above it (hyprconf.py `doc`): both feed explain()
                raw: String(b.raw ?? ""),
                doc: String(b.doc ?? "")
            };
        });
    }

    // ---- parsing ------------------------------------------------------------------------------

    function parseAssignments(text, re) {
        const out = {};
        let m;
        re.lastIndex = 0;
        while ((m = re.exec(text)) !== null)
            out[m[1]] = Lua.unstr(m[2]);
        return out;
    }

    // split s at sep where not inside a string, parentheses or braces
    function splitTop(s, sep) {
        const code = Lua.scan(s).code;
        const out = [];
        let depth = 0, start = 0;
        for (let i = 0; i < code.length; i++) {
            const c = code[i];
            if (c === "(" || c === "{")
                depth++;
            else if (c === ")" || c === "}")
                depth--;
            else if (depth === 0 && code.startsWith(sep, i)) {
                out.push(s.slice(start, i));
                start = i + sep.length;
                i += sep.length - 1;
            }
        }
        out.push(s.slice(start));
        return out.map(x => x.trim()).filter(x => x !== "");
    }

    function evalExpr(e) {
        return splitTop(e, "..").map(t => {
            const text = Lua.literal(t);
            if (text !== null)
                return text;
            if (t in vars)
                return vars[t];
            const m = t.match(/^app\.(\w+)$/);
            if (m && m[1] in app)
                return app[m[1]];
            return t;
        }).join("");
    }

    function table(s) {
        const t = {};
        const body = s.trim().replace(/^\{/, "").replace(/\}$/, "");
        for (const part of splitTop(body, ",")) {
            const m = part.match(/^(\w+)\s*=\s*([\s\S]+)$/);
            if (m)
                t[m[1]] = m[2].trim();
        }
        return t;
    }

    function workspace(v) {
        const w = evalExpr(v);
        if (w === "e+1")
            return "next workspace";
        if (w === "e-1")
            return "previous workspace";
        if (w.startsWith("special:"))
            return "special workspace " + w.slice(8);
        return "workspace " + w;
    }

    // a readable action; run is the command for exec_cmd binds, "" otherwise
    function describe(a) {
        const m = a.match(/^hl\.dsp\.([\w.]+)\(([\s\S]*)\)$/);
        if (!m)
            return {
                action: a,
                run: ""
            };
        const fn = m[1], arg = m[2].trim();
        const t = arg.startsWith("{") ? table(arg) : {};
        let text;
        switch (fn) {
        case "exec_cmd":
            return {
                action: "Run " + evalExpr(arg),
                run: evalExpr(arg)
            };
        case "window.close":
            text = "Close window";
            break;
        case "window.float":
            text = "Toggle floating";
            break;
        case "window.pseudo":
            text = "Toggle pseudo-tiling";
            break;
        case "window.drag":
            text = "Drag window";
            break;
        case "window.resize":
            text = "Resize window";
            break;
        case "layout":
            text = "Layout: " + evalExpr(arg);
            break;
        case "focus":
            text = t.direction ? "Focus " + evalExpr(t.direction) : t.workspace ? "Go to " + workspace(t.workspace) : "Focus " + arg;
            break;
        case "window.move":
            text = t.workspace ? "Move window to " + workspace(t.workspace) : "Move window " + arg;
            break;
        case "workspace.toggle_special":
            text = "Toggle special workspace " + evalExpr(arg);
            break;
        case "event": {
            // sleepyshell's own events (shell.qml splits them): readable names for the ones the binds use
            const ev = evalExpr(arg);
            const names = {
                "sleepyshell:capslock": "Refresh the Caps Lock indicator",
                // "Toggle the ..." files it under Media and system with the shell's other panels (groupOf)
                "sleepyshell:keybinds": "Toggle the Keybinds window",
                "sleepyshell:keys": "Toggle the keybind overlay",
                "sleepyshell:clicks": "Toggle the click circles",
                "sleepyshell:toggle:session": "Session menu"
            };
            text = names[ev] ?? (ev.startsWith("sleepyshell:toggle:") ? "Toggle the " + ev.slice(19) + " panel" : ev.startsWith("sleepyshell:") ? "Shell event " + ev.slice(12) : "Event " + ev);
            break;
        }
        default:
            text = fn.replace(/[._]/g, " ") + (arg ? " " + arg : "");
        }
        return {
            action: text,
            run: ""
        };
    }

    // the group a bind is listed under on the Keybinds tab: Workspaces, Windows, Media and system (media keys, Print, Caps Lock,
    // volume, lock, the session menu), Apps (everything else that runs a command), else Other
    readonly property var groupNames: ["Apps", "Windows", "Workspaces", "Media and system", "Other"]
    function groupOf(combo, action, run) {
        const key = combo.split("+").pop().trim();
        if (/^(XF86|Print|Caps_Lock)/i.test(key) || /wpctl|lock\.qml|lock-session|brightnessctl|playerctl/.test(run) || /^(Session menu|Refresh the Caps|Toggle the )/.test(action))
            return "Media and system";
        if (/workspace/i.test(action))
            return "Workspaces";
        if (/^(Focus|Close window|Toggle floating|Toggle pseudo|Drag window|Resize window|Layout:|Move window)/.test(action) || /^hyprctl/.test(run))
            return "Windows";
        if (action.startsWith("Run "))
            return "Apps";
        return "Other";
    }

    function parse(text, isCustom) {
        const out = [];
        const { clean, code } = Lua.scan(text);
        const re = /\bhl\.bind\s*\(/g;
        const seen = new Map();
        let m;
        while ((m = re.exec(code)) !== null) {
            const lineStart = text.lastIndexOf("\n", m.index) + 1;
            // find the matching ")"
            let depth = 1, i = re.lastIndex;
            for (; i < code.length && depth > 0; i++) {
                if (code[i] === "(")
                    depth++;
                else if (code[i] === ")")
                    depth--;
            }
            const args = splitTop(clean.slice(re.lastIndex, i - 1), ",");
            const lineEnd = text.indexOf("\n", i);
            const rest = text.slice(i, lineEnd < 0 ? text.length : lineEnd);
            const note = (rest.match(/--\s*(.*)$/) ?? ["", ""])[1].trim();
            if (args.length < 2)
                continue;
            const lineNo = text.slice(0, m.index).split("\n").length;
            const combo = evalExpr(args[0]);
            const d = describe(args[1]);
            const opts = args[2] ? table(args[2]) : {};
            const flags = ["locked", "repeating", "mouse", "release"].filter(f => opts[f] === "true");
            const end = lineEnd < 0 ? text.length : lineEnd;
            const src = text.slice(lineStart, end);
            // the same line can be in the file more than once: its number tells them apart, also after an edit elsewhere
            const nth = (seen.get(src) ?? 0) + 1;
            seen.set(src, nth);
            out.push({
                combo: combo,
                keys: combo.split("+").map(x => x.trim()).filter(x => x !== ""),
                action: d.action,
                run: d.run,
                group: groupOf(combo, d.action, d.run),
                flags: flags,
                note: note,
                custom: isCustom,
                file: isCustom ? customPath : fallbackBindsPath,
                line: lineNo,
                index: out.length,
                // the bind's own line(s) in the file and their place, what writeCustom deletes when it is removed
                src: src,
                id: nth + ":" + src,
                start: lineStart,
                end: lineEnd < 0 ? end : end + 1,
                // nothing but the bind is on its line(s): no other code, and no comment or string that goes on past them; and
                // the code on the lines before and after does not belong to it
                alone: depth === 0 && (lineStart === 0 || code[lineStart - 1] === "\n") && (lineEnd < 0 || code[lineEnd] === "\n")
                    && /^[\s;]*$/.test(code.slice(lineStart, m.index) + code.slice(i, end)) && Lua.standsAlone(code, m.index, end),
                // the keys are written out; a loop's variable (or one not known here) can stand for many keys
                oneKey: splitTop(args[0], "..").every(t => Lua.literal(t) !== null || (t in vars && !String(vars[t]).includes("…")))
            });
            re.lastIndex = i;
        }
        return out;
    }

    // ---- conflicts ----------------------------------------------------------------------------

    // every concrete combo a bind covers, normalised ("1…0" covers the ten digits)
    function normalised(combo) {
        const parts = combo.split("+").map(x => x.trim().toUpperCase()).filter(x => x !== "");
        const alias = {
            CONTROL: "CTRL",
            MOD1: "ALT",
            MOD4: "SUPER",
            WIN: "SUPER"
        };
        const order = ["SUPER", "CTRL", "ALT", "SHIFT"];
        const mods = [];
        let key = "";
        for (const p of parts) {
            const q = alias[p] ?? p;
            if (order.includes(q))
                mods.push(q);
            else
                key = q;
        }
        mods.sort((a, b) => order.indexOf(a) - order.indexOf(b));
        const keys = key.includes("…") ? ["0", "1", "2", "3", "4", "5", "6", "7", "8", "9"] : [key];
        return keys.map(k => mods.concat([k]).join(" + "));
    }

    // normalised, with the keys that have two names under one: a key code (code:36 is Return), Prior and Next. Only to compare:
    // the descriptions are stored under the names of `normalised`.
    function keysOf(combo) {
        return normalised(combo).map(k => k.replace(/CODE:(\d+)$/, (code, n) => KeyNames.fromCode(Number(n)).toUpperCase() || code).replace(/\bPRIOR$/, "PAGE_UP").replace(/\bNEXT$/, "PAGE_DOWN"));
    }
    // does bind `b` use the keys of `combo`?
    function uses(b, combo) {
        return (b.covers ?? keysOf(b.combo)).includes(keysOf(combo)[0]);
    }

    function conflict(combo) {
        return all.find(b => uses(b, combo)) ?? null;
    }

    // ---- writing custom binds ----------------------------------------------------------------

    function luaString(s) {
        return Lua.str(s);
    }

    // Edit sleepybinds.lua in place: the line of every file bind the draft `removed` is deleted at its place in the file,
    // binds without a source line (added in the tab) are appended, and the rest of the file is
    // left as it is. Regenerating the file turned hand-written non-exec binds into exec_cmd("")
    // and dropped their flags and comments (review 3, F6).
    // `apply`: the write is the tab's Apply (its draft is dropped once the file is written); `sha`: the change the user
    // saw and accepted for a file Sleepysettings did not create (hyprconf.py write-binds refuses that file without it)
    function writeCustom(list, apply, sha) {
        // the file can have changed since the draft was made
        const refused = refusal(fileCustom.filter(b => removed.includes(b.id)), list.some(b => !b.src));
        if (refused !== "") {
            writeError = refused + " Your changes are still there to apply.";
            return;
        }
        let text = customText;
        // from the end, so the places before it stay right
        for (const b of fileCustom.slice().reverse())
            if (removed.includes(b.id))
                text = text.slice(0, b.start) + text.slice(b.end);
        const fresh = text.trim() === "";
        if (fresh)
            text = ["-- Keybinds added in Sleepysettings: managed by Sleepysettings (Keybinds tab), loaded by its require line",
                "-- in hyprland.lua. The tab deletes the line of a removed bind and appends added ones; the rest is left alone.", ""].join("\n");
        // an imported bind brings its canonical line (hyprconf.py parse-binds built it from the parsed values, with its options)
        const added = list.filter(b => !b.src).map(b => b.lua ? b.lua : "hl.bind(" + luaString(b.combo) + ", hl.dsp.exec_cmd(" + luaString(b.run) + "))");
        if (added.length > 0)
            text = text.replace(/\s*$/, "\n") + (fresh ? "\n" : "") + added.join("\n");
        text = text.replace(/\s*$/, "\n");
        // hyprconf.py write-binds: in place, a backup first, the folder made when missing; a file Sleepysettings did not create
        // is written only after the question (customAsk)
        writeError = "";
        bindsProc.list = list;
        bindsProc.apply = apply === true;
        bindsProc.text = text;
        bindsProc.command = ["python3", "-I", HyprConfig.script, "write-binds", customPath].concat(sha ? ["--confirmed", sha] : []);
        bindsProc.stdinEnabled = true;
        bindsProc.running = true;
    }

    // the user's yes to customAsk: the same change, with its hash
    function confirmWrite() {
        const a = customAsk;
        customAsk = null;
        if (a)
            writeCustom(a.list, a.apply, a.sha);
    }

    // a new custom keybinds file with nothing in it but its header (FileChecks "Create"; the file is missing, so the list is empty)
    function createCustomFile() {
        customText = "";
        writeCustom([]);
    }

    // returns "" on success or the reason it was refused
    function add(combo, command) {
        if (combo === "" || command.trim() === "")
            return "Press a key combination and type a command.";
        if (normalised(combo)[0].split(" + ").length < 2 && !/^(F\d+|Print|XF86\w+)$/i.test(combo))
            return "Use at least one modifier (SUPER, CTRL, ALT or SHIFT).";
        const c = conflict(combo);
        if (c)
            return KeyNames.combo(combo) + " is already bound: " + c.action;
        return settle(current().concat([{
                    combo: combo,
                    run: command.trim()
                }]));
    }

    // returns "" on success or the reason it was refused
    function remove(index) {
        return settle(current().filter((b, i) => i !== index));
    }

    // ---- plain descriptions (the Keybinds window, and the tab's lists) ----
    // What a bind is for, in words, from the first of four sources that has something:
    //   1. the user's own description (keybindNotes, set on the Keybinds tab), by the bind's key combination
    //   2. a plain name for a common action (builtinName: the terminal, volume, a screenshot, focus, ...)
    //   3. "Open <name>" for a bind that runs an installed app, from the app's desktop entry
    //   4. the first sentence of the comment block above the bind in the config
    // and else the action itself ("Run ...", Hyprland's own words). The action stays visible beside it.
    readonly property var notes: Settings.keybindNotes
    function noteKey(combo) {
        return normalised(combo)[0];
    }
    function noteOf(combo) {
        return String(root.notes[root.noteKey(combo)] ?? "");
    }
    // stage the user's description of a bind ("" removes it); written by the tab's Apply
    function setNote(combo, text) {
        const n = Object.assign({}, Settings.get("keybindNotes") ?? {});
        const t = String(text).trim();
        if (t === "")
            delete n[root.noteKey(combo)];
        else
            n[root.noteKey(combo)] = t;
        Settings.stage("keybindNotes", n);
    }
    function explain(b) {
        return root.noteOf(b.combo) || root.builtinName(b) || root.appName(b) || root.docSentence(b.doc) || b.action;
    }

    // app.* names of programs.lua (Hyprland's example config and this setup use these)
    readonly property var appNames: ({
            terminal: "Open the terminal",
            launcher: "Open the app launcher",
            menu: "Open the app launcher",
            browser: "Open the web browser",
            editor: "Open the text editor",
            files: "Open the file manager",
            filemanager: "Open the file manager",
            fileManager: "Open the file manager",
            wallpaper: "Random wallpaper and colours",
            lock: "Lock the screen"
        })
    // [pattern on the action, or on the command it runs, plain name]; the first that matches wins
    readonly property var actionNames: [
        [/^Close window$/, "Close the focused window"],
        [/^Toggle floating$/, "Float or tile the window"],
        [/^Toggle pseudo/, "Pseudo-tile the window"],
        [/^Toggle fullscreen/, "Fullscreen the window"],
        [/^Layout: togglesplit$/, "Change the split direction"],
        [/^Focus (left|right|up|down)$/, "Focus the window $1"],
        [/^Move window (left|right|up|down)$/, "Move the window $1"],
        [/^Next workspace$/, "Next workspace"],
        [/^Previous workspace$/, "Previous workspace"],
        [/^Drag window$/, "Move a window with the mouse"],
        [/^Resize window$/, "Resize a window with the mouse"],
        [/^Toggle special workspace (\S+)$/, "Show or hide the scratchpad ($1)"],
        [/^Move window to special workspace (\S+)$/, "Move the window to the scratchpad ($1)"],
        [/^Event sleepyshell:keybinds$/, "Keybinds window"],
        [/^Event sleepyshell:capslock$/, "Caps Lock indicator (the key still works)"],
        [/^Event sleepyshell:sleepylock$/, "Lock the screen"],
        [/^Event sleepyshell:toggle:session$/, "Session menu (lock, log out, power)"],
        [/^Event sleepyshell:toggle:(\w+)$/, "Open or close the $1 panel"],
        [/^Toggle the Keybinds window$/, "Keybinds window"],
        [/^Toggle the keybind overlay$/, "Keybind overlay (names each keybind as it is used)"],
        [/^Toggle the click circles$/, "Click circles (a ring at each click)"]
    ]
    readonly property var commandNames: [
        [/wpctl set-volume\b.*%\+/, "Volume up"],
        [/wpctl set-volume\b.*%-/, "Volume down"],
        [/wpctl set-mute @DEFAULT_AUDIO_SINK@/, "Mute or unmute the sound"],
        [/wpctl set-mute @DEFAULT_AUDIO_SOURCE@/, "Mute or unmute the microphone"],
        [/brightnessctl\b.*\+/, "Brightness up"],
        [/brightnessctl\b.*-/, "Brightness down"],
        [/playerctl\s+play-pause/, "Play or pause"],
        [/playerctl\s+next/, "Next track"],
        [/playerctl\s+previous/, "Previous track"],
        [/^hyprshot\b.*-m\s+region/, "Screenshot of an area"],
        [/^hyprshot\b.*-m\s+window/, "Screenshot of a window"],
        [/^hyprshot\b.*-m\s+output/, "Screenshot of the screen"],
        [/^hyprpicker\b/, "Pick a colour from the screen"],
        [/^hyprctl\s+kill\b/, "Close a window by clicking it"],
        [/sleepylock\.qml/, "Lock the screen"],
        [/loginctl\s+lock-session/, "Lock the screen"]
    ]
    function builtinName(b) {
        const v = (String(b.raw ?? "").match(/\bapp\.(\w+)/) ?? [])[1];
        if (v && root.appNames[v])
            return root.appNames[v];
        for (const [re, name] of root.actionNames) {
            const m = String(b.action).match(re);
            if (m)
                return name.replace("$1", m[1] ?? "");
        }
        for (const [re, name] of root.commandNames)
            if (re.test(String(b.run ?? "")))
                return name;
        return "";
    }
    // "Open <name>" when the command's program is an installed app (a desktop entry runs it); shells and
    // tools that run something else are not apps
    function appName(b) {
        const run = String(b.run ?? "").trim();
        if (run === "")
            return "";
        const prog = run.split(/\s+/)[0].replace(/^.*\//, "");
        if (["sh", "bash", "fish", "zsh", "python3", "python", "hyprctl", "qs", "env", "flatpak"].includes(prog))
            return "";
        const e = DesktopEntries.applications.values.find(x => x.command && x.command.length > 0 && String(x.command[0]).replace(/^.*\//, "") === prog && !x.noDisplay);
        return e ? "Open " + e.name : "";
    }
    // the first sentence of a comment, without the dates and file names that comments for the config's
    // reader carry, cut to a line
    function docSentence(doc) {
        let t = String(doc ?? "").replace(/\s*\(\d{1,2} \w{3,9} \d{4}\)/g, "").replace(/\s*\([^()]*\.(qml|lua|py|sh)\)/g, "").trim();
        if (t === "")
            return "";
        const end = t.search(/[.;:](\s|$)/);
        if (end > 0)
            t = t.slice(0, end);
        t = t.charAt(0).toUpperCase() + t.slice(1);
        return t.length > 90 ? t.slice(0, 89).replace(/\s+\S*$/, "") + "…" : t;
    }

    // ---- shell shortcuts (the tab's "Shell shortcuts") ----
    // Binds that send one of the shell's own events instead of running a command, so they are set by picking
    // a key, not by typing anything. They live in the custom file like the binds added in the tab (one line,
    // `hl.bind("<combo>", hl.dsp.event("<event>"))`), so the tab can change their key: setting a new one
    // drops the old line and appends the new one on Apply. `label` is what the tab shows; the action text the
    // lists show comes from `describe` (the "sleepyshell:..." names there). `suggested` fills the tab's key field while
    // the action has no key; like any key there it is written only after Set key and Apply.
    readonly property var shellActions: [
        {
            event: "sleepyshell:keybinds",
            label: "Keybinds window"
        },
        {
            event: "sleepyshell:keys",
            label: "Keybind overlay",
            suggested: "SUPER + SHIFT + K"
        },
        {
            event: "sleepyshell:clicks",
            label: "Click circles",
            suggested: "SUPER + SHIFT + L"
        }
    ]
    function isShellBind(b, event) {
        // a bind of the file by what it does: its line can also name the event in a comment
        return b.lua ? b.lua.includes(luaString(event)) : b.run === "" && b.action === describe("hl.dsp.event(" + luaString(event) + ")").action;
    }
    // the custom bind (staged or in the file) that sends `event`, or null
    function shellBindOf(event) {
        return custom.find(b => root.isShellBind(b, event)) ?? null;
    }
    // returns "" on success or the reason it was refused
    function setShellBind(event, combo) {
        if (combo === "")
            return "Click the key field and press the keys first.";
        if (normalised(combo)[0].split(" + ").length < 2 && !/^(F\d+|Print|XF86\w+)$/i.test(combo))
            return "Use at least one modifier (SUPER, CTRL, ALT or SHIFT).";
        const mine = shellBindOf(event);
        const c = conflict(combo);
        if (c && !(mine && uses(mine, combo)))
            return KeyNames.combo(combo) + " is already bound: " + c.action;
        const action = describe("hl.dsp.event(" + luaString(event) + ")").action;
        return settle(current().filter(b => !root.isShellBind(b, event)).concat([{
                    combo: combo,
                    run: "",
                    lua: "hl.bind(" + luaString(combo) + ", hl.dsp.event(" + luaString(event) + "))",
                    flags: [],
                    action: action
                }]));
    }
    // returns "" on success or the reason it was refused
    function removeShellBind(event) {
        return settle(current().filter(b => !root.isShellBind(b, event)));
    }

    // why the binds `gone` cannot be taken out of the file, or (`adds`) nothing can be added at its end; "" when all is fine
    function refusal(gone, adds) {
        if (gone.some(b => !b.alone))
            return "A keybind to remove is part of other code in " + fileName(customPath) + ", so it can't be removed here. Open the file and edit it by hand.";
        if (adds && Lua.endsInReturn(Lua.scan(customText).code))
            return fileName(customPath) + " ends in a return, and Lua allows nothing after it, so a keybind can't be added here. Open the file and add it by hand above the return.";
        return "";
    }

    // stage `list`, or nothing when it is the file's binds unchanged: removing a pending add left
    // an empty staged list behind, so the tab stayed dirty with nothing to apply (review 3, F45).
    // A bind added in the tab has no source line, so re-adding a removed file bind still differs.
    // Returns "" or, when the file cannot be changed that way (refusal), why nothing was staged.
    function settle(list) {
        const gone = current().filter(b => b.id !== "" && !list.some(x => x.id === b.id));
        const refused = refusal(gone, list.some(b => !b.src));
        if (refused !== "")
            return refused;
        const same = list.length === fileCustom.length && list.every((b, i) => b.id === fileCustom[i].id);
        removed = same ? [] : removed.concat(gone.map(b => b.id));
        staged = same ? null : list;
        return "";
    }

    // the custom binds as plain {combo, run, src, id}, staged or from the file (src "" for one added in the tab)
    function current() {
        return custom.map(b => ({
                    combo: b.combo,
                    run: b.run,
                    src: b.src ?? "",
                    id: b.id ?? "",
                    alone: b.alone ?? false,
                    lua: b.lua ?? "",
                    flags: b.flags ?? [],
                    action: b.action
                }));
    }

    // Apply: the writer keeps a dated backup of a file with content (sleepybinds.lua.bak-YYYYMMDD-HHMMSS); the draft stays until
    // the file is written, so a refused or failed write loses nothing
    function apply() {
        if (staged === null)
            return;
        writeCustom(staged, true, "");
    }

    function discard() {
        staged = null;
        removed = [];
        importStaged = false;
    }


    // ======== Export and import (Keybinds tab > Share keybinds) ========================================================
    // Export writes a small Lua file of hl.bind lines (a header comment, one bind per line, the form of sleepybinds.lua) to a file the
    // user picked in the window's FolderBrowser: "my" binds (the ones of sleepybinds.lua) or "all" (every bind of every file Hyprland
    // loads, for sharing or a backup; a bind that does not run a command is a comment line there). Import reads a file with
    // `hyprconf.py parse-binds` (read-only, the file is never run: only hl.bind lines that run a command, or a .conf's bind = lines),
    // sorts each bind into new / already there / conflict, and shows that as a preview. Nothing is written by the preview. "Add" puts the
    // chosen binds into the staged list (the same draft as a bind added by hand), and Apply writes sleepybinds.lua, after a backup.
    property bool exportAll: false
    property string exportMessage: ""
    property bool exportFailed: false
    property string exportPath: ""
    // the file an export would replace, while the tab asks about it ("" otherwise)
    property string exportAsk: ""
    // the import: the file asked for, the plan built from it (null: no preview), a failure line, the line after "Add"
    property string importPath: ""
    // "defaults": the Hyprland example's binds shipped in data/hyprland-default-binds.lua, their @terminal@-style variables filled from programs.lua
    property bool importDefaults: false
    property var importPlan: null
    property string importError: ""
    property string importMessage: ""
    property bool importStaged: false
    readonly property bool importBusy: parseProc.running
    // the keybinds file is being written (the tab reports it as busy)
    readonly property bool busy: bindsProc.running
    // a write that needs the user's yes: {path, list, apply, sha, removed, added} (null otherwise); the tab asks
    property var customAsk: null
    // the last write that failed, in plain words ("" when fine)
    property string writeError: ""

    function flagsOf(b) {
        return (b.flags ?? []).filter(f => ["locked", "repeating", "release"].includes(f));
    }

    // one command bind in the form of sleepybinds.lua
    function luaLine(combo, run, flags) {
        const f = (flags ?? []).filter(x => ["locked", "repeating", "release"].includes(x));
        return "hl.bind(" + luaString(combo) + ", hl.dsp.exec_cmd(" + luaString(run) + ")" + (f.length > 0 ? ", { " + f.map(x => x + " = true").join(", ") + " }" : "") + ")";
    }

    function exportHeader(everything, count) {
        return ["-- sleepyshell keybinds export (" + (everything ? "all keybinds, for sharing or a backup" : "keybinds added in Sleepysettings") + ")",
            "-- exported " + Qt.formatDateTime(new Date(), "yyyy-MM-dd HH:mm") + ", " + count + (count === 1 ? " keybind" : " keybinds"),
            "-- Import it in Sleepysettings > Keybinds > Import. Only hl.bind lines that run a command are imported; they are checked, never run.",
            ""];
    }

    // the text of an export: "my" binds as sleepybinds.lua holds them (the line of a file bind, a fresh line for one still unapplied), or
    // "all": every row grouped by file, command binds as importable lines and the rest as comments
    function exportText(everything) {
        const lines = [];
        let count = 0;
        if (!everything) {
            for (const b of custom) {
                if (b.src && b.alone && /^\s*hl\.bind\(/.test(b.src)) {
                    lines.push(b.src.trim());
                    count++;
                } else if (b.lua || b.run !== "") {
                    lines.push(b.lua ? b.lua : luaLine(b.combo, b.run, b.flags));
                    count++;
                } else {
                    lines.push("-- not a command keybind, not exported: " + b.combo + " (" + b.action + ")");
                }
            }
        } else {
            const files = [];
            for (const b of root.all) {
                let g = files.find(x => x.file === b.file);
                if (!g) {
                    g = { file: b.file, rows: [] };
                    files.push(g);
                }
                g.rows.push(b);
            }
            for (const g of files) {
                lines.push("-- " + Settings.tilde(g.file));
                for (const b of g.rows) {
                    if (b.run !== "" && !b.combo.includes("…")) {
                        lines.push(luaLine(b.combo, b.run, b.flags));
                        count++;
                    } else {
                        lines.push("-- " + b.combo + "  " + b.action);
                    }
                }
                lines.push("");
            }
        }
        return exportHeader(everything, count).concat(lines).join("\n").replace(/\s*$/, "\n");
    }

    // write an export to `path` (the browser's choice) through hyprconf.py export-binds; the result is a line for the tab.
    // A file that exists is not replaced: the script refuses, `exportAsk` names it and the tab asks; its yes runs this
    // again with `replace` (the script keeps a backup).
    function exportTo(path, replace) {
        exportPath = path;
        exportMessage = "";
        exportFailed = false;
        exportAsk = "";
        exportProc.text = exportText(exportAll);
        exportProc.command = ["python3", "-I", HyprConfig.script, "export-binds", path].concat(replace ? ["--replace"] : []);
        exportProc.stdinEnabled = true;
        exportProc.running = true;
    }

    // ask the window's browser (save mode: a file name, existing or new) and export there
    function chooseExport(folders) {
        if (!folders)
            return;
        folders.openFile(Quickshell.env("HOME"), p => root.exportTo(p, false), { title: "Save keybinds as", filters: ["*.lua"], newFile: true, create: false, fileName: exportAll ? "all-keybinds.lua" : "my-keybinds.lua" });
    }

    function chooseImport(folders) {
        if (!folders)
            return;
        folders.openFile(Quickshell.env("HOME"), p => root.importFrom(p), { title: "Choose: keybinds to import", filters: ["*.lua", "*.conf"] });
    }

    function importDefaultBinds() {
        importDefaults = true;
        importStart(Quickshell.shellPath("data/hyprland-default-binds.lua"));
    }
    function importFrom(path) {
        importDefaults = false;
        importStart(path);
    }
    function importStart(path) {
        importPlan = null;
        importError = "";
        importMessage = "";
        if (!Deps.has("python3")) {
            importError = "Importing needs python3, which is not installed.";
            return;
        }
        importPath = path;
        parseProc.running = false;
        parseProc.running = true;
    }

    function takeImport(text) {
        let d = null;
        try {
            d = JSON.parse(text);
        } catch (e) {
            d = null;
        }
        if (!d) {
            importError = "The file could not be read.";
            return;
        }
        if (d.error) {
            importError = d.error;
            return;
        }
        importPlan = plan(d);
    }
    // the resolved variables of the defaults, for the preview line ("terminal = kitty, menu = walker")
    property var importVars: ({})

    // sort the parsed binds: new, same (the same keys run the same command already), conflict (the same keys, another action: a bind
    // of sleepybinds.lua can be replaced, a built-in one cannot, it is changed in its own file), repeated (the file binds the keys twice)
    function plan(d) {
        const items = [];
        const errors = d.errors.slice();
        importVars = d.variables ?? ({});
        const seen = new Map();
        for (const b of d.binds) {
            const k = keysOf(b.combo)[0];
            if (seen.has(k)) {
                const first = seen.get(k);
                if (first.run === b.run && first.action === b.action)
                    items.push({ status: "repeat", line: b.line, combo: b.combo, run: b.run, action: b.action, flags: b.flags, lua: b.lua, note: "Repeated: line " + first.line + " binds the same keys to the same command." });
                else
                    errors.push({ line: b.line, raw: b.raw, reason: "These keys are already used by line " + first.line + " of this file, which is kept. Remove one of them in the file." });
                continue;
            }
            seen.set(k, b);
            const ex = conflict(b.combo);
            // every keybind of the custom file on these keys: "Take imported" removes all of them, so the preview names them all
            const mine = custom.filter(c => uses(c, b.combo));
            const it = { status: "new", line: b.line, combo: b.combo, run: b.run, action: b.action, flags: b.flags, lua: b.lua, choice: "mine", builtin: false, existing: "", note: "", replaces: mine.map(rowName) };
            if (ex) {
                it.existing = ex.action;
                // a bind of the custom file that can cover more keys, or has other code on its line, cannot be replaced from here either
                it.builtin = !ex.custom || mine.some(c => !c.oneKey || (c.src !== "" && !c.alone));
                it.existingFile = ex.file;
                if (ex.run === b.run && (b.run !== "" || sameAction(ex.action, b.action))) {
                    it.status = "same";
                    it.note = (b.run !== "" ? "Already bound to the same command" : "Already bound to the same action") + (ex.custom ? "" : " in " + fileName(ex.file)) + ".";
                } else {
                    it.status = "conflict";
                    it.note = ex.custom ? "Yours: " + mine.map(c => c.action).join("; ") : "Built-in" + (ex.file ? " (" + fileName(ex.file) + ")" : "") + ": " + ex.action;
                }
            }
            items.push(it);
        }
        errors.sort((a, b) => a.line - b.line);
        return { path: importPath, defaults: importDefaults, format: d.format, items: items, errors: errors, ignored: d.ignored ?? 0 };
    }

    // which custom bind a row is: its place in the file, or what it does when it is not written yet
    function rowName(b) {
        return b.id !== "" ? b.id : [b.combo, b.run, b.action].join("\n");
    }

    function fileName(path) {
        return String(path).replace(/^.*\//, "");
    }

    // the same action text; a built-in loop row says "Workspace 1…10", which covers "Workspace 4"
    function sameAction(have, want) {
        if (have === want)
            return true;
        if (!have.includes("…"))
            return false;
        const ranges = (have.match(/\d+…\d+/g) ?? []).map(r => r.split("…").map(Number));
        const re = new RegExp("^" + have.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/\d+…\d+/g, "(\\d+)") + "$");
        const m = re.exec(want);
        return m !== null && ranges.every((r, i) => Number(m[i + 1]) >= r[0] && Number(m[i + 1]) <= r[1]);
    }

    function chooseConflict(i, choice) {
        if (!importPlan || !importPlan.items[i] || importPlan.items[i].status !== "conflict" || importPlan.items[i].builtin)
            return;
        const next = Object.assign({}, importPlan);
        next.items = importPlan.items.map((it, j) => j === i ? Object.assign({}, it, { choice: choice }) : it);
        importPlan = next;
    }
    function setAllConflicts(choice) {
        if (!importPlan)
            return;
        const next = Object.assign({}, importPlan);
        next.items = importPlan.items.map(it => it.status === "conflict" && !it.builtin ? Object.assign({}, it, { choice: choice }) : it);
        importPlan = next;
    }

    function planCounts() {
        const c = { new: 0, same: 0, repeat: 0, conflict: 0, take: 0, builtin: 0, errors: 0 };
        if (!importPlan)
            return c;
        for (const it of importPlan.items) {
            c[it.status]++;
            if (it.status === "conflict" && it.builtin)
                c.builtin++;
            if (it.status === "conflict" && !it.builtin && it.choice === "theirs")
                c.take++;
        }
        c.errors = importPlan.errors.length;
        c.add = c.new + c.take;
        return c;
    }

    // Add: stage the new binds, and the imported ones chosen over a bind of sleepybinds.lua (the lines of the binds the preview named go). Writes nothing.
    function confirmImport() {
        if (!importPlan)
            return 0;
        let list = current();
        let n = 0;
        for (const it of importPlan.items) {
            const imported = { combo: it.combo, run: it.run, src: "", lua: it.lua, flags: it.flags, action: it.action };
            if (it.status === "new") {
                list.push(imported);
                n++;
            } else if (it.status === "conflict" && !it.builtin && it.choice === "theirs") {
                // only what the preview named: the file can have changed since
                list = list.filter(b => !it.replaces.includes(rowName(b)));
                list.push(imported);
                n++;
            }
        }
        const refused = settle(list);
        if (refused !== "") {
            importError = refused;
            return 0;
        }
        importError = "";
        importPlan = null;
        if (n === 0) {
            importMessage = "Nothing to add.";
            return 0;
        }
        importStaged = staged !== null;
        importMessage = n + (n === 1 ? " keybind" : " keybinds") + " added to the list below. Apply saves them.";
        return n;
    }

    function cancelImport() {
        importPlan = null;
        importError = "";
        importMessage = "";
    }

    Process {
        id: parseProc
        command: ["python3", "-I", HyprConfig.script, "parse-binds", root.importPath].concat(root.importDefaults ? ["--resolve", HyprConfig.dir] : [])
        stdout: StdioCollector {
            onStreamFinished: root.takeImport(text)
        }
    }

    Process {
        id: exportProc
        property string text: ""
        // the text goes in on stdin and stdin is closed at once, so the script reads all of it
        onStarted: {
            write(text);
            stdinEnabled = false;
        }
        stdout: StdioCollector {
            id: exportOut
        }
        onExited: code => {
            let r = null;
            try {
                r = JSON.parse(exportOut.text);
            } catch (e) {}
            if (code === 3 && r && r.exists) {
                // the file first: whatever reacts to the message finds it named
                root.exportAsk = root.exportPath;
                root.exportFailed = false;
                root.exportMessage = Settings.tilde(root.exportPath) + " already exists; nothing was written yet.";
            } else if (code === 0 && r && r.ok) {
                root.exportFailed = false;
                root.exportMessage = "Saved to " + Settings.tilde(root.exportPath) + "." + (r.backup ? " The old file is kept as " + r.backup.split("/").pop() + "." : "");
            } else {
                root.exportFailed = true;
                root.exportMessage = "The file could not be written: " + Settings.tilde(root.exportPath) + ".";
            }
        }
    }

    Process {
        id: bindsProc
        property var list: []
        property bool apply: false
        property string text: ""
        // the text goes in on stdin and stdin is closed at once, so the script reads all of it
        onStarted: {
            write(text);
            stdinEnabled = false;
        }
        stdout: StdioCollector {
            id: bindsOut
        }
        onExited: code => {
            let r = null;
            try {
                r = JSON.parse(bindsOut.text);
            } catch (e) {}
            if (code === 3 && r && r.foreign) {
                root.customAsk = { path: r.path, list: bindsProc.list, apply: bindsProc.apply, sha: r.sha, removed: r.removed, added: r.added };
                return;
            }
            if (code === 0 && r && r.ok) {
                if (bindsProc.apply) {
                    root.staged = null;
                    root.removed = [];
                    root.importStaged = false;
                }
                root.customText = bindsProc.text;
                customFile.reload();
                return;
            }
            root.writeError = (r && r.message ? r.message : "The keybinds file could not be written.") + " Your changes are still there to apply.";
        }
    }
    // ====================================================================================================================================

    // The editor and the file manager are the desktop's defaults, chosen in the Apps tab (services/DefaultApps.qml;
    // every launch goes through it).
    readonly property string editorProgram: DefaultApps.editorProgram
    readonly property string openerProgram: DefaultApps.openerProgram
    Component.onCompleted: DefaultApps.ensure()

    // open a file in the editor (the Keybinds tab, the System tab's Files, the Apply bar's file chips)
    function openFile(path) {
        if (!Deps.has(root.editorProgram))
            return;
        DefaultApps.openInEditor(path);
    }

    // show a file in the file manager: its folder goes to the desktop's opener, so the
    // system's handler for folders decides which file manager. `self`: the path is itself a folder (the
    // wallpaper folder) and is shown as it is, not its parent
    function reveal(path, self) {
        if (!Deps.has(root.openerProgram))
            return;
        const full = path.replace(/^~(?=\/|$)/, Quickshell.env("HOME"));
        const dir = self ? full : full.replace(/\/[^\/]*$/, "") || "/";
        DefaultApps.revealDir(dir);
    }
    function revealFile(path) {
        root.reveal(path, false);
    }
    function revealDir(path) {
        root.reveal(path, true);
    }

    // the first file the built-in binds came from (the old "Open binds.lua")
    function openBindsFile() {
        root.openFile(root.bindFiles.length > 0 ? root.bindFiles[0] : root.fallbackBindsPath);
    }

    function refresh() {
        HyprConfig.refresh();
        bindsFile.reload();
        programsFile.reload();
        customFile.reload();
        mainFile.reload();
    }

    // pathBinds (the old "Main keybinds" location) is gone: a stored file that the config does not load is carried
    // over into the extra keybind files, then the old key is cleared. Waits for the discovery, so the usual binds.lua is not "extra".
    function migrate() {
        // the custom keybinds file was called custombinds.lua before: a stored value that is the old usual place becomes the new one
        if (Settings.expand(String(Settings.stored("pathCustombinds"))) === Settings.expand("~/.config/hypr/modules/custombinds.lua"))
            Settings.setNow("pathCustombinds", Settings.schema.pathCustombinds.def);
        const legacy = Settings.legacyPathBinds;
        if (legacy === "" || !HyprConfig.ready || !HyprConfig.ok)
            return;
        const known = HyprConfig.loadedPaths.includes(legacy) || Settings.keybindExtraFiles.includes(legacy);
        if (!known)
            Settings.setNow("keybindExtraFiles", Settings.asList(Settings.stored("keybindExtraFiles")).concat([Settings.tilde(legacy)]));
        Settings.setNow("pathBinds", "");
    }

    Connections {
        target: HyprConfig
        function onGenerationChanged() {
            root.migrate();
        }
    }
    Connections {
        target: Settings
        function onLegacyPathBindsChanged() {
            // not inside the binding that changed: migrate writes the settings
            Qt.callLater(root.migrate);
        }
    }

    FileView {
        id: bindsFile
        path: root.fallbackBindsPath
        watchChanges: true
        onFileChanged: reload()
        onLoaded: root.bindsText = text()
    }

    FileView {
        id: programsFile
        path: HyprMain.part("programs") // qmllint disable unqualified
        watchChanges: true
        onFileChanged: reload()
        onLoaded: root.programsText = text()
    }

    FileView {
        id: customFile
        path: root.customPath
        watchChanges: true
        // in place, so Hyprland's watch on the file sees a plain modification
        atomicWrites: false
        printErrors: false
        onFileChanged: reload()
        onLoaded: root.customText = text()
        // the file went away: nothing of it is left to edit in place (the next write starts it again, with its header)
        onLoadFailed: root.customText = ""
    }

    FileView {
        id: mainFile
        path: root.mainPath
        watchChanges: true
        onFileChanged: reload()
        onLoaded: root.mainText = text()
    }
}
