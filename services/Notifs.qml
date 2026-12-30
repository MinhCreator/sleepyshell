pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Io
import Quickshell.Services.Notifications
import "Lua.js" as Lua
import "LocalImage.js" as LocalImage
import "NotifText.js" as NotifText
import "NotifCap.js" as NotifCap
import "NotifGroups.js" as NotifGroups
import qs.services

// The bar is the notification daemon; it replaced swaync. Notifications arrive here, stay in `list` until dismissed, and new ones pop
// up as toasts (NotifPopups). The dropdown is sleepybar/widgets/notifications/Notifications.qml.
// Notifications carry no timestamp of their own, so the receive time is kept in a map by id.
// Do not disturb is a stored setting (Settings.dnd). Urgent ones (isUrgent) still pop up under it.
// Opening the bell's list sends the normal toasts into it (listOpen); one updated by its app (replaces_id) pops up again.
// Repeats (NotifGroups.js) show as one with a count. All of them stay tracked; the card shows and acts on the newest,
// and dismissing it dismisses them all. One with buttons is never grouped.
// A card with repeats offers to mute its program for muteMinutes: no toast, still listed. Urgent ones are never
// muted. A program is known by the names it sends (desktop entry and app name), which any program on the session
// bus can copy: muting a copy mutes the original too, and the dropdown names what is muted. Not saved: a restart
// or reload of the bar ends every mute.
Singleton {
    id: root

    // Urgent: critical, or from an app the user listed (Settings.urgentApps). An urgent one pops up under
    // do not disturb, stays until dismissed, keeps its toast slot and its place in the history, rings
    // (Chime) and is drawn apart (NotifCard). Matched on the desktop entry or the app name only: a browser
    // sends neither the site nor its address, so every site allowed to notify in a listed browser counts.
    function isUrgent(n) {
        if (!n)
            return false;
        if (n.urgency === NotificationUrgency.Critical)
            return true;
        const keys = root.urgentKeys;
        return keys.length > 0 && [n.desktopEntry, n.appName].some(k => k && keys.includes(String(k).toLowerCase()));
    }
    // the listed apps (desktop entry names, from the settings window's app list) and their display names:
    // some apps send only a name ("LibreWolf") and no desktop entry. Found in the list, not with byId, so
    // the names arrive once the list has filled after start
    readonly property var urgentKeys: {
        const out = [];
        const apps = DesktopEntries.applications.values;
        for (const id of Settings.urgentApps) {
            const low = id.toLowerCase();
            out.push(low);
            const name = apps.find(x => x.id.toLowerCase() === low)?.name ?? "";
            if (name !== "")
                out.push(name.toLowerCase());
        }
        return out;
    }
    // The Urgent look (Settings.urgentLook): a preset name, or its parts written out in sleepysettings.toml,
    // e.g. "tint 30, edge 6, chip". tint: how strongly the card is coloured red, 0-100 (55 without a number);
    // edge: the red edge's width in pixels, 0-12 (0 hides it); chip: the "Urgent" label. A value with no
    // known part reads as the "full" preset, so a typo never hides what is urgent.
    readonly property var urgentLooks: ({
            full: "tint 55, edge 4, chip",
            tint: "tint 55, edge 4",
            chip: "edge 3, chip",
            edge: "edge 3"
        })
    function lookParts(s) {
        const name = String(s ?? "").trim().toLowerCase();
        // own keys only: a typed "toString" must not find the object's built-in function
        const spec = Object.prototype.hasOwnProperty.call(root.urgentLooks, name) ? root.urgentLooks[name] : name;
        const out = { tint: 0, edge: 0, chip: false };
        let known = false;
        for (const part of spec.split(",")) {
            const [k, v] = part.trim().toLowerCase().split(/\s+/);
            const n = v === undefined ? NaN : Number(v);
            if (k === "tint")
                out.tint = isFinite(n) ? Math.max(0, Math.min(100, n)) : 55;
            else if (k === "edge")
                out.edge = isFinite(n) ? Math.max(0, Math.min(12, Math.round(n))) : 4;
            else if (k === "chip")
                out.chip = true;
            else
                continue;
            known = true;
        }
        return known ? out : root.lookParts("full");
    }
    readonly property var urgentStyle: lookParts(Settings.urgentLook)
    readonly property var list: server.trackedNotifications.values.slice().reverse()
    readonly property int count: server.trackedNotifications.values.length
    // Built once for each notification and kept: built on every comparison, a flood took the square of its size.
    readonly property var keyCache: ({ byId: {} })
    // up on every change to a notification that is part of a key, so the bindings read it again
    property int keyRevision: 0
    // One with buttons is a group of its own: each is a question waiting for its answer (two requests to approve
    // something), and a card that stands for two would answer one and dismiss the other.
    function groupKey(n) {
        root.keyRevision; // qmllint disable confusing-expression-statement
        const urgent = root.isUrgent(n);
        const kept = root.keyCache.byId[n.id];
        if (kept !== undefined && kept.urgent === urgent)
            return kept.key;
        // the texts as a card would show them, so a key is no longer than they are
        const key = root.buttonsOf(n).length > 0 ? "id " + n.id : NotifGroups.key(NotifText.name(n.desktopEntry),
            NotifText.name(n.appName), NotifText.title(n.summary), NotifText.body(n.body), root.pictureOf(n), urgent);
        root.keyCache.byId[n.id] = { key: key, urgent: urgent };
        return key;
    }
    // what it shows, as sent: a file, an icon name, or a picture held in memory, whose address is each
    // notification's own, so two with picture data are never taken for the same
    function pictureOf(n) {
        return JSON.stringify([String(n.image ?? "").slice(0, 4096), String(n.appIcon ?? "").slice(0, 4096)]);
    }
    // every group by its key, newest first: read by each card for its count
    readonly property var groups: {
        const out = new Map();
        for (const n of root.list) {
            const k = root.groupKey(n);
            if (out.has(k))
                out.get(k).push(n);
            else
                out.set(k, [n]);
        }
        // only what is still listed keeps its key: one that is closing was asked for again on its way out
        const kept = {};
        for (const n of root.list)
            kept[n.id] = root.keyCache.byId[n.id];
        root.keyCache.byId = kept;
        return out;
    }
    // the list as it is shown: the newest of each group
    readonly property var groupedList: Array.from(groups.values(), g => g[0])
    function sameGroup(a, b) {
        return !!a && !!b && root.groupKey(a) === root.groupKey(b);
    }
    // n and its repeats, newest first
    function membersOf(n) {
        if (!n)
            return [];
        return root.groups.get(root.groupKey(n)) ?? [n];
    }
    function newestOf(n) {
        return n ? root.membersOf(n)[0] : null;
    }
    function countOf(n) {
        return root.membersOf(n).length;
    }
    // ---- mute ----
    readonly property int muteMinutes: 10
    // a test sets its own
    property var clock: () => Date.now()
    property var mutes: ({})
    // for the dropdown: [{ program, name, until }]
    readonly property var mutedList: Object.keys(mutes).map(p => ({ program: p, name: mutes[p].name, until: mutes[p].until }))
    function programOf(n) {
        return n ? NotifGroups.program(NotifText.name(n.desktopEntry), NotifText.name(n.appName)) : "";
    }
    function programName(n) {
        return (NotifGroups.shown(root.appLabel(n)) || NotifGroups.shown(n?.desktopEntry)).slice(0, 40);
    }
    function isMuted(n) {
        return NotifGroups.muted(root.mutes, root.programOf(n), root.clock());
    }
    function canMute(n) {
        return root.programOf(n) !== "" && !root.isUrgent(n) && !root.isMuted(n);
    }
    // its toasts go at once; urgent ones stay
    function mute(n) {
        if (!canMute(n))
            return;
        const program = programOf(n);
        mutes = NotifGroups.withMute(mutes, program, programName(n), clock() + muteMinutes * 60000);
        for (const p of popups.filter(p => !isUrgent(p) && programOf(p) === program))
            unpop(p);
    }
    function unmute(program) {
        mutes = NotifGroups.without(mutes, program);
    }
    // drops the ended ones from the dropdown; a mute ends on time without this (isMuted reads the clock)
    function pruneMutes() {
        mutes = NotifGroups.running(mutes, clock());
    }
    // ticks against the clock, not one long wait: that would run late after a suspend
    Timer {
        interval: 5000
        repeat: true
        running: root.mutedList.length > 0
        onTriggered: root.pruneMutes()
    }

    // stored in Settings
    readonly property bool dnd: Settings.dnd
    // notifications currently shown as toasts, newest first, one for each group of repeats. A repeat does not
    // replace the one here (the toast would slide in again): its toast shows the newest of its group.
    property var popups: []
    // by id: the toasts whose time a repeat has started again. Only the first does: a program that repeats
    // without end would else hold its toast up for ever.
    readonly property var restarted: ({})
    property var times: ({})
    // bumped every 30 s so ago() labels refresh
    property int tick: 0
    // "Clear all" in the dropdown: the dropdown sends the cards out one at a time from the top on a
    // steady beat (swipeOne), each is removed as it leaves and the rest slide up behind it, so every
    // card visibly goes (earlier tries
    // swiped only the cards on screen, then cleared the rest unseen, or let new cards slide in
    // between waves).
    property bool clearing: false
    // what was in the list when Clear all was clicked: only these go. One that arrives while the cards
    // swipe out stays (it was swept along with the rest, unseen). The clear ends when the last of them is gone.
    property var clearSet: []
    function inClear(n) {
        return clearing && clearSet.includes(n);
    }
    // ids of the cards that took their turn (a card far down may have no delegate to take it)
    property var swipeTaken: ({})
    signal swipeOne(var n)
    // marked and read here: written from a card as Notifs.swipeTaken[id] the mark was lost (a var
    // property read from another file can come back as a copy), so no card ever took its turn
    function takeSwipe(id) {
        swipeTaken[id] = true;
    }
    function swipeWasTaken(id) {
        return swipeTaken[id] === true;
    }
    function startClear() {
        if (count === 0)
            return;
        swipeTaken = {};
        clearSet = server.trackedNotifications.values.slice();
        clearing = true;
    }
    onCountChanged: {
        if (count === 0) {
            clearing = false;
            clearSet = [];
        }
    }

    NotificationServer {
        id: server
        // a reload of the bar must not drop what is waiting
        keepOnReload: true
        bodySupported: true
        bodyMarkupSupported: false
        actionsSupported: true
        imageSupported: true
        persistenceSupported: true

        onNotification: n => {
            // A reload of the bar hands every kept notification (keepOnReload) to this handler
            // again, flagged lastGeneration: it goes back in the list but gets no toast and no new
            // time. Popped again with a fresh stamp, old ones came back as toasts after every
            // reload. Its age is unknown after a reload, so ago() is "".
            if (!n.lastGeneration)
                root.times[n.id] = Date.now();     // stamp first: the delegates read it at once
            // a kept one's PID is long stale: its caller is named, its parents are not read
            root.noteCaller(n, !n.lastGeneration);
            // untracked notifications are dropped
            n.tracked = true;
            n.closed.connect(() => root.forget(n));
            root.capHistory(n);
            if (n.lastGeneration)
                root.rung[n.id] = root.isUrgent(n);     // rang before the reload
            // kept ones too: an update to one after a reload pops it like any other
            root.watchReplace(n);
            root.refreshImages(n);
            if (n.lastGeneration)
                return;
            root.ring(n, root.pop(n));
        }
    }

    // by notification id: was it urgent when it last came?
    readonly property var rung: ({})
    // Rings for one that is urgent now and was not before, new or updated. Under do not disturb too, since urgent is
    // what must not be missed (urgentSound silences it); an app's own "no sound" hint is kept
    function ring(n, urgent) {
        if (urgent && !root.rung[n.id] && n.hints?.["suppress-sound"] !== true)
            Chime.play();
        root.rung[n.id] = urgent;
    }

    // A toast for n, unless do not disturb or a mute holds it back or the list is open (it shows there
    // already); urgent ones pop up under all three. Returns whether n is urgent.
    function pop(n) {
        const urgent = root.isUrgent(n);
        if (!urgent && (root.dnd || root.listOpen || root.isMuted(n)))
            return urgent;
        const others = root.popups.filter(p => p !== n);
        const shown = others.find(p => root.sameGroup(p, n));
        if (!shown) {
            root.popups = [n, ...others];
            return urgent;
        }
        root.popups = others;
        if (!root.restarted[shown.id]) {
            root.restarted[shown.id] = true;
            root.replaced(shown);
        }
        return urgent;
    }

    // The bell's list is open. Opening it sends the normal toasts into it: the user sees them there, and a
    // toast held back while the list was open came back once it closed and ran out its time, long after
    // it was read (as other desktops do, a banner the open list has shown is not shown again). Urgent toasts
    // stay until dismissed, so they come back.
    readonly property bool listOpen: Popouts.current !== null && Popouts.current.name === "notifications"
    onListOpenChanged: {
        if (listOpen)
            popups = popups.filter(p => isUrgent(p));
    }

    // a new or updated notification may name a path seen before whose content has changed
    function refreshImages(n) {
        ImageGate.refresh(ImageGate.local(n.image, "image"));
        ImageGate.refresh(ImageGate.local(n.appIcon, "appIcon"));
    }

    // replaces_id: an app that updates its notification (a download's progress, a chat's new message) sends
    // it again with the old id. The server then updates the same object and does not hand it to
    // onNotification again, so it showed no toast, and one still up timed out on its first timer. A change
    // of what it says pops it again with a fresh time; the toast's timer starts over (`replaced`).
    // The properties change together in one update, so the signals are gathered and handled once.
    signal replaced(var n)
    property var replacedQueue: []
    function watchReplace(n) {
        const f = () => {
            if (!root.replacedQueue.includes(n))
                root.replacedQueue = root.replacedQueue.concat([n]);
            Qt.callLater(root.flushReplaced);
        };
        for (const s of [n.summaryChanged, n.bodyChanged, n.imageChanged, n.appIconChanged, n.hintsChanged, n.actionsChanged, n.urgencyChanged])
            s.connect(f);
        // what was counted of its texts, and its group, are no longer true. A new label on an old button is told
        // by the button only
        const stale = () => {
            delete root.weights[n.id];
            delete root.keyCache.byId[n.id];
            root.keyRevision++;
        };
        const watchLabels = () => {
            for (const a of n.actions) {
                a.textChanged.disconnect(stale);    // a button that stayed is not connected twice
                a.textChanged.connect(stale);
            }
        };
        for (const s of [n.summaryChanged, n.bodyChanged, n.imageChanged, n.appIconChanged, n.hintsChanged, n.actionsChanged, n.appNameChanged, n.desktopEntryChanged])
            s.connect(stale);
        n.actionsChanged.connect(watchLabels);
        watchLabels();
        // an update may name another reader of a secret, or none
        for (const s of [n.appNameChanged, n.bodyChanged])
            s.connect(() => root.noteCaller(n, true));
    }
    function flushReplaced() {
        const all = server.trackedNotifications.values;
        const queue = root.replacedQueue.filter(n => all.includes(n));
        root.replacedQueue = [];
        for (const n of queue) {
            root.refreshImages(n);
            root.times[n.id] = Date.now();
            root.ring(n, root.pop(n));
            root.replaced(n);
        }
        // an update can bring a picture or a long text as well
        root.capHistory(null);
    }

    // The history is capped at the newest `maxHistory` notifications (SECURITY.md finding #40: an app that sends
    // notifications in a loop grew the list, the popups and the bell without limit). When a new one arrives and the list is over the cap,
    // the oldest are dismissed, silently: no popup, no sound, the sending app is only told the notification closed. An urgent
    // notification that is still a popup on screen is skipped; the next oldest goes instead. Only past `maxHeld` do those go too
    // (NotifCap.js): any program may call itself urgent.
    readonly property int maxHistory: 100
    readonly property int maxHeld: 200
    // of these, the ones that hold a picture in memory (sent as image data, not as a file) or a very long text
    readonly property int maxPictures: 30
    readonly property int maxTexts: 3
    // by notification id: the length of all its texts, counted once until an update changes one (watchReplace). Counted
    // for the whole history at each arrival, a few with thousands of hints held up every later one
    readonly property var weights: ({})
    // every text of it is kept, not only what the card shows; a hint can also be bytes or a list of texts
    function weight(n) {
        const size = v => typeof v === "string" ? v.length : v?.byteLength ?? (v?.length ? Array.from(v, size).reduce((sum, l) => sum + l, 0) : 0);
        if (root.weights[n.id] === undefined)
            root.weights[n.id] = size([n.summary, n.body, n.appName, n.appIcon, n.image, Object.entries(n.hints ?? {}),
                Array.from(n.actions, a => a.identifier + a.text)]);
        return root.weights[n.id];
    }
    // `arriving` is the one that triggered the cap: it is never the one dismissed (it is not yet a popup, so the
    // urgent exemption cannot see it; dismissed here it would still be added to the popups as a closed object)
    function capHistory(arriving) {
        const all = server.trackedNotifications.values.slice();
        const held = n => root.isUrgent(n) && root.popups.includes(n);
        for (const n of NotifCap.leaving(all, root.maxHistory, root.maxHeld, arriving, held, n => String(n.appName ?? "")))
            n.dismiss();
        const left = server.trackedNotifications.values.slice();
        for (const n of new Set([...NotifCap.heavy(left, root.maxPictures, arriving, n => String(n.image ?? "").startsWith("image://qsimage/")),
            ...NotifCap.heavy(left, root.maxTexts, arriving, n => root.weight(n) > 65536)]))
            n.dismiss();
    }

    Timer {
        interval: 30000
        repeat: true
        running: root.count > 0
        onTriggered: root.tick++
    }

    function forget(n) {
        delete root.times[n.id];
        delete root.rung[n.id];
        delete root.weights[n.id];
        root.dropCaller(n.id);
        // a toast whose own notification goes while repeats remain (history cap, its app) passes to the next
        if (root.popups.includes(n)) {
            const next = root.membersOf(n).find(o => o !== n);
            if (next && !root.popups.includes(next)) {
                root.restarted[next.id] = root.restarted[n.id];
                root.popups = root.popups.map(p => p === n ? next : p);
            } else {
                root.popups = root.popups.filter(p => p !== n);
            }
        }
        delete root.restarted[n.id];
        // the last card of a Clear all gone: the clear is over, though newer ones may still be listed
        if (root.clearing && root.clearSet.includes(n)) {
            root.clearSet = root.clearSet.filter(x => x !== n);
            if (root.clearSet.length === 0)
                root.clearing = false;
        }
    }

    function toggleDnd() {
        // the bell and the tile act at once: this key alone is written, leaving any unapplied
        // change in the settings window (its own process) as it is
        Settings.commitValues({
            dnd: !Settings.dnd
        });
    }

    // everything at once; during a Clear all only what it started with (clearSet), still there
    function clearAll() {
        const all = server.trackedNotifications.values.slice();
        const gone = clearing ? all.filter(n => clearSet.includes(n)) : all;
        clearing = false;
        clearSet = [];
        // a group that goes whole loses its toast first, so it is not passed on from one to the next
        popups = popups.filter(p => !membersOf(p).every(o => gone.includes(o)));
        for (const n of gone)
            n.dismiss();
    }

    // a card's close button: every repeat with it
    function dismiss(n) {
        const all = membersOf(n);
        unpop(n);
        for (const o of all)
            o.dismiss();
    }

    // the Clear all's turn for a card: its repeats too, but none that arrived after the click
    function dismissSwiped(n) {
        for (const o of membersOf(n).filter(x => clearSet.includes(x)))
            o.dismiss();
    }

    // After a click on n, which takes the newest: its repeats go too, unless n is resident (it stays after use,
    // and so do they). Returns a function, to call once n has been used.
    function repeatsGoWith(n) {
        const others = n.resident ? [] : membersOf(n).filter(o => o !== n);
        return () => {
            popups = popups.filter(p => !others.includes(p));
            for (const o of others)
                o.dismiss();
        };
    }

    // Click on a card leads to where it came from: the app's "default" action if it sent one (kitty's
    // raises the exact window), else the app's window found by its class, else the image file a
    // notification points at (Hyprshot sends the screenshot as its icon). Then it is removed
    // unless resident.
    // A screenshot's card copies the image instead; the card shows "Copied" and dismisses itself (NotifCard), and keeps
    // Open / Show in folder buttons for the old click.
    function activate(n) {
        // without wl-copy (wl-clipboard) the click falls back to opening the image, as before
        const shot = Deps.has("wl-copy") ? screenshotPath(n) : "";
        if (shot !== "") {
            copyImage(shot);
            return;
        }
        const a = n.actions.find(x => x.identifier === "default");
        const done = repeatsGoWith(n);
        if (!n.resident)
            unpop(n);
        // an app cannot raise its own window from the default action: Hyprland needs an activation token
        // the notification never carries (and focus_on_activate is off by default), so the click focused
        // nothing and the card just went; the window is focused here first, then the action still runs
        // (it may open the chat or tab the notification is about)
        const focused = focusApp(n);
        if (a)
            a.invoke();   // invoking an action closes a non-resident notification by itself
        else if (!focused)
            openImage(n);
        // a second close on one already closed by its action logs "Cannot close destroyed notification"
        if (!a && !n.resident)
            n.dismiss();
        done();
    }

    // the most recently used window whose class is the notification's desktop entry or app name
    function focusApp(n) {
        const keys = [n.desktopEntry, n.appName].filter(k => k).map(k => k.toLowerCase());
        const match = c => keys.some(k => c === k || c.endsWith("." + k) || k.endsWith("." + c));
        const wins = Hyprland.toplevels.values.filter(t => match((t.wayland?.appId ?? t.lastIpcObject?.class ?? "").toLowerCase()));
        if (wins.length === 0)
            return false;
        wins.sort((x, y) => (x.lastIpcObject?.focusHistoryID ?? 99) - (y.lastIpcObject?.focusHistoryID ?? 99));
        const addr = wins[0].address.startsWith("0x") ? wins[0].address : "0x" + wins[0].address;
        // Lua dispatch under the Hyprland Lua config (checked with hyprctl)
        Hyprland.dispatch("hl.dsp.focus({ window = " + Lua.str("address:" + addr) + " })");
        return true;
    }

    function openImage(n) {
        const path = imagePath(n);
        if (path)
            DefaultApps.openImage(path);
    }

    // a file:// URL for an absolute local path, else ""
    function fileUrl(p) {
        return LocalImage.fileUrl(p);
    }

    // The icons a card can show, best first, each a local source: the notification's image, then
    // the app's icon. A file among them is the checked copy (ImageGate); while one is being checked the
    // list ends there with null, so nothing worse shows for that moment.
    // The card moves to the next when one fails to load, and shows the bell when none is left.
    function iconUrls(n) {
        if (!n)
            return [];
        // a KeePassXC card shows the app that read the secret, then KeePassXC's own icon
        const sources = [root.callers[n.id]?.icon, ImageGate.local(n.image, "image"), ImageGate.local(n.appIcon, "appIcon")];
        const shown = [];
        for (const s of sources) {
            const ok = ImageGate.url(s);
            if (ok === null) {
                shown.push(null);
                break;
            }
            if (ok !== "" && !shown.includes(ok))
                shown.push(ok);
        }
        return shown;
    }

    function iconUrl(n) {
        return iconUrls(n)[0] ?? "";
    }

    // the image file of a screenshot notification (Hyprshot, or a file in a Screenshots folder), or
    // "": other apps name their icon or an avatar as an image file too
    function screenshotPath(n) {
        const p = imagePath(n);
        return p !== "" && ((n?.appName ?? "").toLowerCase() === "hyprshot" || p.includes("/Screenshots/")) ? p : "";
    }

    // the image itself onto the clipboard; the script checks the file's first bytes, so a name that only
    // ends in .png copies nothing, and the path is an argument, never part of a script
    function copyImage(p) {
        Quickshell.execDetached(["sh", Quickshell.shellPath("scripts/copyimage.sh"), p]);
    }

    // the folder holding a file, in the default file manager
    function revealFile(p) {
        DefaultApps.revealDir(p.slice(0, p.lastIndexOf("/")) || "/");
    }

    // the local image file a notification points at, or "": also the card's large preview
    function imagePath(n) {
        if (!n)
            return "";
        const hint = n.hints?.["image-path"] ?? "";
        const local = x => {
            const s = String(x ?? "");   // a hint can be of any type
            if (!s.startsWith("file://"))
                return s;
            try {
                return decodeURIComponent(s.slice(7));
            } catch (e) {
                return s.slice(7);
            }
        };
        // only an image file: the app names these paths, and xdg-open would hand a .desktop or
        // script file to its handler just the same (review 4). No control characters: a decoded %00 would
        // end the name early for whatever opens it, before the extension this looked at
        const isImage = x => x.startsWith("/") && !/[\x00-\x1f\x7f]/.test(x) && /\.(png|jpe?g|gif|webp|bmp|svg|avif)$/i.test(x);
        return [n.image, n.appIcon, hint].map(local).find(isImage) ?? "";
    }

    // takes the toast of n's group off the screen; they all stay in the list
    function unpop(n) {
        if (!n)
            return;
        for (const p of popups.filter(p => p === n || sameGroup(p, n)))
            delete restarted[p.id];
        popups = popups.filter(p => p !== n && !sameGroup(p, n));
    }

    function togglePanel() {
        Popouts.toggle("notifications");
    }

    // The app name shown on a card: empty for notify-send, which sends its own name when a script does not pass
    // one (-a), and that name tells the reader nothing about who sent it
    function appLabel(n) {
        const a = NotifText.name(n?.appName);
        return a.toLowerCase() === "notify-send" ? "" : a;
    }

    // the app name with the number of repeats next to it: "KeePassXC ×3". The name is cut so that it cannot push
    // the count off the card
    function countLabel(n) {
        const c = root.countOf(n);
        return [NotifText.line(root.appLabel(n), 40), c > 1 ? "×" + c : ""].filter(t => t !== "").join(" ");
    }

    // The title a card shows: the app that read the secret for a KeePassXC notification, else the summary.
    // KeePassXC stays on the small line (appLabel).
    function titleOf(n) {
        const caller = n ? root.callers[n.id] : undefined;
        return NotifText.title(caller ? caller.label : n?.summary);
    }

    // the rest of what a card says (NotifText.js): the app's own strings reach no card any other way
    function bodyOf(n) {
        return NotifText.body(n?.body);
    }
    function buttonsOf(n) {
        return NotifText.buttons(n?.actions);
    }
    function actionLabel(a) {
        return NotifText.action(a?.text);
    }

    // ---- KeePassXC: which app read the secret ----
    // KeePassXC (Secret Service) names the reader only in the body: 'Entry "X" from database "Y" was used by
    // <command> (PID: n)', or '1 entry was used by /usr/bin/secret-tool' or '2 entries were used by …' (KeePassXC 2.8 sends these, with no PID,
    // so the PID is optional: without it the parents cannot be read). The card shows that app's icon
    // before KeePassXC's own (iconUrls), and its name is the card's title (titleOf). The English text is matched: under another
    // language the card stays as KeePassXC sent it.
    // A helper that only fetches for someone else (secret-tool, mostly run from a shell) is looked through:
    // the names of its parent processes are read from /proc, and the first that is neither a helper nor a
    // shell is shown as "<app> (via secret-tool)". That works only while the helper still runs; it has
    // usually exited by the time the notification arrives, and then the helper's own name is shown.
    readonly property var secretHelpers: ["secret-tool"]
    readonly property var shells: ["sh", "bash", "dash", "zsh", "fish", "ksh", "tcsh", "csh"]
    // by notification id: { label, icon }; replaced whole on every change so the cards' bindings see it
    property var callers: ({})
    // lookups waiting for the one /proc reader, oldest first; capped, the oldest dropped
    property var callerQueue: []
    // by notification id: the caller's { cmd, pid }, for the reader's answer
    property var callerPending: ({})

    // pure: the command and PID in a KeePassXC notification, { cmd, pid }, else null. The command is cut to
    // its file name (KeePassXC may give a path).
    function keepassCaller(appName, body) {
        if (String(appName ?? "").toLowerCase() !== "keepassxc")
            return null;
        // the last one: the caller ends the text, and an entry's name could hold the same words
        const text = String(body ?? "");
        const at = Math.max(text.lastIndexOf("was used by "), text.lastIndexOf("were used by "));
        // no longer than a path and a PID can be: the pattern takes the square of a long run of spaces
        const m = at < 0 || text.length - at > 4200 ? null : /^(?:was|were) used by (.+?)(?: \(PID: (\d{1,10})\))?\s*$/.exec(text.slice(at));
        if (!m)
            return null;
        const cmd = m[1].trim().split("/").pop();
        return cmd === "" ? null : { cmd: cmd, pid: m[2] === undefined ? null : Number(m[2]) };
    }

    // pure: which name the card shows for a caller and which app's icon it looks up, given the names of the
    // caller's process and its parents from /proc ([] when not read). The names count only when the first is
    // the caller's own (/proc cuts a name to 15 characters): a PID used again names some other process.
    function callerApp(cmd, chain) {
        if (!root.secretHelpers.includes(cmd))
            return { app: cmd, via: "" };
        const own = Array.isArray(chain) && chain.length > 0 && chain[0] === cmd.slice(0, 15);
        const up = own ? chain.slice(1).find(x => x !== "" && !root.shells.includes(x) && !root.secretHelpers.includes(x)) : undefined;
        return up ? { app: up, via: cmd } : { app: cmd, via: "" };
    }

    // the card's { label, icon } for an app: its desktop entry's name and icon, else the command itself and
    // the terminal icon
    function callerCard(who) {
        const e = DesktopEntries.byId(who.app) ?? DesktopEntries.heuristicLookup(who.app);
        const name = e?.name || who.app;
        return {
            label: who.via ? name + " (via " + who.via + ")" : name,
            icon: ImageGate.local(e?.icon, "appIcon") || ImageGate.local("utilities-terminal", "appIcon")
        };
    }

    function setCaller(id, card) {
        root.callers = Object.assign({}, root.callers, { [id]: card });
    }

    function dropCaller(id) {
        if (root.callers[id] !== undefined) {
            const rest = Object.assign({}, root.callers);
            delete rest[id];
            root.callers = rest;
        }
        if (root.callerPending[id] !== undefined) {
            const waiting = Object.assign({}, root.callerPending);
            delete waiting[id];
            root.callerPending = waiting;
        }
        root.callerQueue = root.callerQueue.filter(job => job.id !== id);
    }

    function noteCaller(n, lookUp) {
        root.dropCaller(n.id);
        const c = root.keepassCaller(n.appName, n.body);
        if (!c)
            return;
        root.setCaller(n.id, root.callerCard(root.callerApp(c.cmd, [])));
        if (!lookUp || !root.secretHelpers.includes(c.cmd) || c.pid === null || c.pid <= 1)
            return;
        root.callerPending = Object.assign({}, root.callerPending, { [n.id]: { cmd: c.cmd, pid: c.pid } });
        root.callerQueue = root.callerQueue.concat([{ id: n.id, pid: c.pid }]).slice(-8);
        root.nextCaller();
    }

    function nextCaller() {
        if (chainReader.running || root.callerQueue.length === 0)
            return;
        const job = root.callerQueue[0];
        root.callerQueue = root.callerQueue.slice(1);
        // the PID comes back with the answer: one for a process looked up before an update is not taken
        chainReader.command = ["awk", "-v", "id=" + job.id + " " + job.pid, "-v", "p=" + job.pid, root.chainScript];
        chainReader.running = true;
    }

    // The reader's answer: the notification id and the PID asked for, then the names from the caller up to 6 processes, one a line
    // (/proc escapes a newline in a name). A notification gone meanwhile is ignored.
    function gotChain(text) {
        const lines = String(text).slice(0, 2048).split("\n");
        const [id, pid] = lines[0].split(" ").map(Number);
        const asked = root.callerPending[id];
        if (asked === undefined || asked.pid !== pid)
            return;
        const rest = Object.assign({}, root.callerPending);
        delete rest[id];
        root.callerPending = rest;
        if (root.callers[id] !== undefined)
            root.setCaller(id, root.callerCard(root.callerApp(asked.cmd, lines.slice(1, 7))));
    }

    // prints id (and the PID after it), then Name: of /proc/<p>/status and each parent's, until PID 1, a missing process or 6 names
    readonly property string chainScript: 'BEGIN { print id; for (i = 0; i < 6 && p > 1; i++) { f = "/proc/" p "/status"; n = ""; q = 0; ' +
        'while ((getline l < f) > 0) { if (l ~ /^Name:/) { sub(/^Name:[ \\t]*/, "", l); n = l } else if (l ~ /^PPid:/) { sub(/^PPid:[ \\t]*/, "", l); q = l + 0 } } ' +
        'close(f); if (n == "") exit; print n; p = q } }'

    // the one /proc reader: one lookup at a time, the next started when it exits (also when awk is missing
    // or fails, so the queue never stalls; the card then keeps the caller's own name)
    Process {
        id: chainReader
        stdout: StdioCollector {
            onStreamFinished: root.gotChain(text)
        }
        onExited: Qt.callLater(root.nextCaller)
    }

    // "now", "3 min", "2 h", "yesterday", "4 d"
    function ago(n) {
        tick;
        if (!n)
            return "";
        const t = times[n.id];
        if (t === undefined)
            return "";
        const m = Math.floor((Date.now() - t) / 60000);
        if (m < 1)
            return "now";
        if (m < 60)
            return m + " min";
        const h = Math.floor(m / 60);
        if (h < 24)
            return h + " h";
        const d = Math.floor(h / 24);
        return d === 1 ? "yesterday" : d + " d";
    }
}
