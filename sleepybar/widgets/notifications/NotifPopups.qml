pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Wayland
import qs
import qs.services
import "ToastSlots.js" as ToastSlots

// Toasts for new notifications at the top right, under the bar: newest on top or at the bottom and
// up to Settings.toastMax full cards at once (the Notifications tab of the settings window). Past that they get
// smaller: one-line rows, then pills, then only a number in the pill at the end (ToastSlots.small).
// A layer surface on the overlay layer (namespace sleepyshell-popup, which has the blur rule); only
// the column takes input. Hidden while the notifications dropdown is open. Toasts time out into
// the list (Notifs.unpop); hovering one holds its timer.
// Every screen's bar has one of these, but only the one on the toast screen (MonitorPolicy) admits
// toasts and runs their timers; the others hold none. With a set of timers on every screen a hidden
// copy timed out a toast the pointer held on the shown one.
PanelWindow {
    id: root
    required property var bar
    readonly property bool dropdownOpen: Popouts.current !== null && Popouts.current.name === "notifications"
    readonly property bool active: MonitorPolicy.isToastScreen(bar.screen)
    // a screen that stops being the toast screen lets its toasts go; the new one takes up the waiting
    // ones (their own timers start over there)
    onActiveChanged: {
        if (active) {
            if (Notifs.popups.length > 0 && !admit.running)
                admit.start();
            return;
        }
        admit.stop();
        admitted = [];
        pushedOut = [];
        held = [];
        holdQueue = [];
        smallHover = null;
    }
    function isUrgent(n) {
        return Notifs.isUrgent(n);
    }
    // still a toast: not timed out, dismissed or opened
    function isToast(n) {
        return Notifs.popups.includes(n);
    }
    // Toasts are let in one at a time, oldest first, so several that arrive together stack one
    // after another instead of appearing at once. `admitted` is newest first like Notifs.popups; one that
    // leaves Notifs.popups (timed out, dismissed) leaves here at once.
    property var admitted: []
    // the newest Settings.toastMax (4 by default); "New toasts" puts the newest on top (default) or at the bottom
    readonly property bool newestOnTop: Settings.toastStack !== "bottom"
    readonly property int maxShown: Math.max(1, Settings.toastMax)
    // which toasts have a slot, and why: ToastSlots.js; `kept` stays in admitted order (newest first)
    // Toasts under the pointer are held too: they keep their slot ahead of newer normal ones.
    // Updated a tick later: a hover change can reshuffle `kept`, which destroys or creates cards,
    // whose hover changes again; done at once that was a binding loop on `kept`.
    property var held: []
    // the small toast under the pointer holds the chain as well; one that left no longer does
    property var smallHover: null
    readonly property bool frozen: active && (held.length > 0 || (smallHover !== null && isToast(smallHover)))
    // Arrivals while the chain is frozen join its far end small, oldest first; when the pointer leaves they come in as
    // full toasts one by one.
    readonly property var arrivals: frozen ? Notifs.popups.filter(n => !admitted.includes(n)).reverse() : []
    readonly property int maxRows: 3
    readonly property int maxPills: 3
    readonly property var small: ToastSlots.small(admitted, kept, arrivals, maxRows, maxPills, isUrgent)
    // every toast on screen, in any size
    readonly property var visibleToasts: [...kept, ...small.rows, ...small.pills]
    function leftSmall(n) {
        if (smallHover === n)
            smallHover = null;
    }
    property var holdQueue: []
    function hold(n, on) {
        holdQueue = holdQueue.concat([[n, on]]);
        Qt.callLater(applyHolds);
    }
    function applyHolds() {
        let h = held;
        for (const [n, on] of holdQueue)
            h = on ? h.concat(h.includes(n) ? [] : [n]) : h.filter(x => x !== n);
        holdQueue = [];
        held = h.filter(n => root.isToast(n));
    }
    readonly property var kept: ToastSlots.kept(admitted, maxShown, held, isUrgent)
    readonly property var shownList: newestOnTop ? kept : kept.slice().reverse()
    // One pill at the end of the chain for everything not on screen: "+3 more · 2 urgent"
    // (one merged pill when normal and urgent overflow meet, instead of two)
    readonly property int moreNormal: pushedOut.length + small.over.filter(n => !isUrgent(n)).length
    readonly property int moreUrgent: small.over.filter(isUrgent).length

    Connections {
        target: Notifs
        function onListChanged() {
            root.countPushedOut([]);
        }
        function onPopupsChanged() {
            root.admitted = root.admitted.filter(n => root.isToast(n));
            root.held = root.held.filter(n => root.isToast(n));
            root.countPushedOut([]);
            if (root.active && Notifs.popups.some(n => !root.admitted.includes(n)) && !admit.running)
                admit.start();
        }
    }

    Timer {
        id: admit
        interval: 380
        repeat: true
        triggeredOnStart: true
        onTriggered: {
            if (!root.active) {
                stop();
                return;
            }
            // While a toast is under the pointer the stack holds still: a new arrival pushed the
            // hovered card from under the pointer, its hover ended and it timed out
            // (seen with notifications arriving mid-hover). They wait their turn.
            if (root.frozen)
                return;
            // A normal toast whose moment has passed goes to the list instead, without using up a
            // turn: after a reload of the bar the queue starts empty and re-admitted old toasts one
            // by one ahead of new ones.
            let waiting = Notifs.popups.filter(n => !root.admitted.includes(n));
            while (waiting.length > 0) {
                const next = waiting[waiting.length - 1];
                const age = Date.now() - (Notifs.times[Notifs.newestOf(next).id] ?? Date.now());
                if (root.isUrgent(next) || age <= 10000) {
                    root.admitted = [next, ...root.admitted];
                    root.trim();
                    return;
                }
                Notifs.unpop(next);
                waiting = waiting.slice(0, -1);
            }
            stop();
        }
    }

    // a normal toast pushed past the limit leaves the toast stack (it stays in the bell's list)
    function trim() {
        const gone = ToastSlots.leaving(admitted, visibleToasts, held, isUrgent);
        for (const n of gone)
            Notifs.unpop(n);
        countPushedOut(gone);
    }
    // the pill counts them until the last toast leaves or the bell's list opens, which shows them
    property var pushedOut: []
    function countPushedOut(gone) {
        if (visibleToasts === undefined) // while the window is being built its handlers already run
            return;
        const out = active && !dropdownOpen ? ToastSlots.pushedOut(pushedOut, gone, Notifs.list, visibleToasts) : [];
        // repeats count once, and not while their group has a toast again
        pushedOut = out.filter((n, i) => !visibleToasts.some(k => Notifs.sameGroup(k, n)) && out.findIndex(o => Notifs.sameGroup(o, n)) === i);
    }
    onDropdownOpenChanged: countPushedOut([])
    onMaxShownChanged: trim()

    // One timer per toast, not per card: a toast that gets smaller is a new item, and its time would start again.
    Instantiator {
        model: ScriptModel {
            values: root.admitted
        }

        Timer {
            id: expiry
            required property var modelData
            // expireTimeout is in milliseconds as the app sent it (`notify-send --expire-time=3000`
            // arrives as 3000; read as seconds, Hyprshot's 5000 kept its
            // toast up for 83 minutes); <= 0 means no time given, so 5 s. Urgent ones stay
            // until dismissed. The notification turns null a moment before a dismissed one goes.
            interval: (modelData?.expireTimeout ?? 0) > 0 ? modelData.expireTimeout : 5000
            // every toast's timer waits while any toast is hovered: one timing out above
            // the hovered card moved it up the chain
            running: !!modelData && !root.isUrgent(modelData) && !root.frozen
            onTriggered: Notifs.unpop(modelData)
            // its app updated it (replaces_id): a full time again for what it says now
            readonly property Connections updates: Connections {
                target: Notifs
                function onReplaced(n) {
                    if (n === expiry.modelData && expiry.running)
                        expiry.restart();
                }
            }
        }
    }

    screen: bar.screen
    // only on the focused monitor (the main one when the focused one has no bar)
    readonly property bool wanted: active && shownList.length > 0 && !dropdownOpen
    // Shown at once, hidden a beat late: the toasts are taken off the surface first (the stack's
    // opacity) and the surface unmaps once the compositor has that empty frame. Unmapped at once, the
    // compositor kept the last frame, toasts and all, on screen over the opening dropdown for a moment.
    property bool mapped: false
    onWantedChanged: {
        if (wanted) {
            unmap.stop();
            mapped = true;
        } else {
            unmap.restart();
        }
    }
    Component.onCompleted: mapped = wanted
    Timer {
        id: unmap
        interval: 150
        onTriggered: root.mapped = root.wanted
    }
    visible: mapped
    color: "transparent"
    anchors.top: true
    anchors.right: true
    // the surface is `pad` larger on every side than the cards, so a hovered card's lift and
    // shadow are not cut off square at the window edge; the cards keep their
    // place 6 px under the bar and from the screen edge
    readonly property int pad: 12
    margins.top: Theme.exclusive + 6 - pad
    margins.right: 6 - pad
    exclusionMode: ExclusionMode.Ignore
    implicitWidth: 420 + 2 * pad
    implicitHeight: Math.max(1, stack.implicitHeight + 2 * pad)
    WlrLayershell.namespace: "sleepyshell-popup"
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
    mask: Region {
        item: stack
    }

    // A Column with transitions, not a ColumnLayout with a per-card Translate: Lift owns each
    // card's transform (its tilt), so the Translate never moved and only the fade showed; and a
    // plain array model rebuilt every card on each change, so they all faded in again.
    // ScriptModel keeps the
    // cards that stay; a new one slides down from under the bar and the others glide down.
    Column {
        id: stack
        x: root.pad
        y: root.pad
        // off the surface at once when the dropdown opens (see `mapped`)
        opacity: root.dropdownOpen ? 0 : 1
        // the window's set width, not its live one: that reads 0 while the surface is hidden or
        // being shown again, and the merged pill centred itself off the left edge (logged x -88)
        width: root.implicitWidth - 2 * root.pad
        spacing: 6

        // about twice the first timings
        // a new toast comes down from under the bar when it goes on top, up into place when it
        // goes at the bottom
        add: Transition {
            NumberAnimation {
                property: "y"
                from: root.newestOnTop ? -60 : ViewTransition.destination.y + 40
                duration: 520
                easing.type: Easing.OutCubic
            }
            NumberAnimation {
                property: "opacity"
                from: 0
                to: 1
                duration: 400
            }
        }
        move: Transition {
            NumberAnimation {
                property: "y"
                duration: 500
                easing.type: Easing.OutCubic
            }
        }

        // the pill sits where the waiting (older) ones would be: above when the newest go at the
        // bottom, below when they go on top
        Repeater {
            model: ScriptModel {
                values: root.shownList
            }

            NotifCard {
                id: card
                // the toast's place in Notifs.popups; the card shows the newest of its repeats
                required property var modelData
                width: stack.width
                // the toasts lean less again than the dropdown's cards
                tiltMax: 2
                notif: Notifs.newestOf(modelData)
                // the panels' fill, so the island opacity setting (barOpacity, Bar tab) covers the toasts too
                color: Theme.popupBg

                onHoveredChanged: root.hold(card.modelData, hovered)

                onActivated: Notifs.unpop(card.modelData)
            }
        }

        // the small toasts; their own Column, so the stack's add transition (which flies a new
        // toast in from the top) does not apply to them
        Column {
            id: smallCol
            width: stack.width
            spacing: 4
            visible: root.small.rows.length > 0

            add: Transition {
                NumberAnimation {
                    property: "opacity"
                    from: 0
                    to: 1
                    duration: 300
                }
            }

            Repeater {
                model: ScriptModel {
                    values: root.small.rows
                }

                CompactToast {
                    required property var modelData
                    width: smallCol.width
                    notif: Notifs.newestOf(modelData)
                    onHoveredChanged: hovered ? root.smallHover = modelData : root.leftSmall(modelData)
                    // one that goes away under the pointer never reports the hover ending (on a reload the window is gone first)
                    Component.onDestruction: if (hovered && root) Qt.callLater(root.leftSmall, modelData)
                }
            }

            Row {
                id: pillRow
                spacing: 4
                visible: root.small.pills.length > 0

                Repeater {
                    model: ScriptModel {
                        values: root.small.pills
                    }

                    CompactToast {
                        required property var modelData
                        pill: true
                        width: Math.floor((smallCol.width - (root.maxPills - 1) * pillRow.spacing) / root.maxPills)
                        notif: Notifs.newestOf(modelData)
                        onHoveredChanged: hovered ? root.smallHover = modelData : root.leftSmall(modelData)
                        // one that goes away under the pointer never reports the hover ending (on a reload the window is gone first)
                        Component.onDestruction: if (hovered && root) Qt.callLater(root.leftSmall, modelData)
                    }
                }
            }
        }

        MorePill {
            visible: root.moreNormal + root.moreUrgent > 0
            count: root.moreNormal
            urgentCount: root.moreUrgent
            x: Math.round((stack.width - width) / 2)
        }
    }
}
