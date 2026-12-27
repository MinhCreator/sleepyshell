import QtQuick
import QtQuick.Shapes
import QtQuick.Effects
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import Quickshell.Hyprland
import qs
import qs.components
import qs.services

// The on-screen keyboard for the desktop, opened from the control centre's Keyboard tool (or
// `qs ipc call sleepybar toggle keyboard`), for using the desktop with the pointer alone: a US full-size keyboard laid
// out like the user's Redragon K557 (staggered rows, both Shifts, Ctrl, Super, Alt, Fn and Menu, the Ins/Home/PgUp block
// and the arrows apart on the right, then the numpad under the lock lights). It floats and never takes keyboard focus, so a click on a key leaves the focus on the
// window being typed into, and the key reaches it through Osk (wtype). Drag it anywhere between the keys to move it;
// a right click there opens its own menu (size, minimise, close). The lock has its own keyboard
// (sleepylock/LockKeyboard.qml): the shell must not import the lock's files.
PanelWindow {
    id: root
    required property var bar
    readonly property string name: "keyboard"
    property bool open: false
    // shrunk to a small button that stays on screen (the menu's Minimise), instead of closing
    property bool mini: false
    // where the keyboard was when minimised: it opens there again, wherever the small button was moved to
    property real restX: 0
    property real restY: 0
    onMiniChanged: {
        menuOpen = false;
        helpOpen = false;
        if (mini) {
            restX = kb.x;
            restY = kb.y;
        } else {
            kb.x = restX;
            kb.y = restY;
        }
    }

    // Shift, Ctrl, Alt, Super and Fn act on the next key only (a second click lets go); Caps Lock stays until clicked
    // again
    property bool shifted: false
    property bool caps: false
    property bool ctrl: false
    property bool alt: false
    property bool logo: false
    property bool fn: false
    // the numpad's Num Lock (on at start, as most systems start it) and Scroll Lock, shown by the lock lights; they
    // are the keyboard's own, not read from the system
    property bool numLock: true
    property bool scrollLock: false

    // three sizes, chosen in the menu (S / M / L); one key's width and height
    readonly property var sizes: [48, 60, 72]
    property int sizeIndex: 1
    readonly property int unit: sizes[sizeIndex]
    readonly property real textScale: unit / 48
    readonly property int gap: Theme.gap
    readonly property int pad: Theme.panelPad
    // the function row: as tall as the other rows, as on the user's keyboard
    readonly property int topH: unit
    // how far a key stands up from its base; a pressed or held one sinks to it
    readonly property int depth: Math.max(3, Math.round(4 * textScale))
    // a full-size keyboard as the K557: the main block 15 units wide, a half-unit gap, the navigation block 3 units wide,
    // a half-unit gap, the numpad 4 units wide
    readonly property int rowW: 23 * (unit + gap) - gap

    // [name, units, rows]; a name that is one character types it, with its shifted sign in `shiftOf`; "" is a gap.
    // rows (2 for the numpad's + and Enter) makes a key reach down over the row below, which leaves a gap for it.
    // Over the navigation block the function row has PrtSc, ScrLk and Pause, and over the numpad the lock lights, as
    // on the K557.
    readonly property var fRow: [["esc", 1], ["", 1], ["f1", 1], ["f2", 1], ["f3", 1], ["f4", 1], ["", 0.5],
        ["f5", 1], ["f6", 1], ["f7", 1], ["f8", 1], ["", 0.5], ["f9", 1], ["f10", 1], ["f11", 1], ["f12", 1],
        ["", 0.5], ["print", 1], ["scrolllock", 1], ["pause", 1], ["", 0.5]]
    readonly property var layout: [
        [["`", 1], ["1", 1], ["2", 1], ["3", 1], ["4", 1], ["5", 1], ["6", 1], ["7", 1], ["8", 1], ["9", 1], ["0", 1], ["-", 1], ["=", 1], ["backspace", 2],
            ["", 0.5], ["insert", 1], ["home", 1], ["pgup", 1], ["", 0.5], ["numlock", 1], ["kpdivide", 1], ["kpmultiply", 1], ["kpminus", 1]],
        [["tab", 1.5], ["q", 1], ["w", 1], ["e", 1], ["r", 1], ["t", 1], ["y", 1], ["u", 1], ["i", 1], ["o", 1], ["p", 1], ["[", 1], ["]", 1], ["\\", 1.5],
            ["", 0.5], ["delete", 1], ["end", 1], ["pgdn", 1], ["", 0.5], ["kp7", 1], ["kp8", 1], ["kp9", 1], ["kpplus", 1, 2]],
        [["caps", 1.75], ["a", 1], ["s", 1], ["d", 1], ["f", 1], ["g", 1], ["h", 1], ["j", 1], ["k", 1], ["l", 1], [";", 1], ["'", 1], ["enter", 2.25],
            ["", 4], ["kp4", 1], ["kp5", 1], ["kp6", 1]],
        [["shift", 2.25], ["z", 1], ["x", 1], ["c", 1], ["v", 1], ["b", 1], ["n", 1], ["m", 1], [",", 1], [".", 1], ["/", 1], ["rshift", 2.75],
            ["", 1.5], ["up", 1], ["", 1.5], ["kp1", 1], ["kp2", 1], ["kp3", 1], ["kpenter", 1, 2]],
        [["ctrl", 1.25], ["logo", 1.25], ["alt", 1.25], ["space", 6.25], ["ralt", 1.25], ["fn", 1.25], ["menu", 1.25], ["rctrl", 1.25],
            ["", 0.5], ["left", 1], ["down", 1], ["right", 1], ["", 0.5], ["kp0", 2], ["kpdecimal", 1]]
    ]
    // the numpad: its keys with Num Lock on, and the navigation keys 7, 8, 9, 4, 5, 6, 1, 2, 3, 0 and . are with it off
    readonly property var kpKeysyms: ({
            kpdivide: "KP_Divide", kpmultiply: "KP_Multiply", kpminus: "KP_Subtract", kpplus: "KP_Add", kpenter: "KP_Enter",
            kp0: "KP_0", kp1: "KP_1", kp2: "KP_2", kp3: "KP_3", kp4: "KP_4", kp5: "KP_5", kp6: "KP_6", kp7: "KP_7",
            kp8: "KP_8", kp9: "KP_9", kpdecimal: "KP_Decimal"
        })
    readonly property var kpNavKeysyms: ({
            kp7: "KP_Home", kp8: "KP_Up", kp9: "KP_Prior", kp4: "KP_Left", kp5: "KP_Begin", kp6: "KP_Right",
            kp1: "KP_End", kp2: "KP_Down", kp3: "KP_Next", kp0: "KP_Insert", kpdecimal: "KP_Delete"
        })
    readonly property var shiftOf: ({
            "`": "~", "1": "!", "2": "@", "3": "#", "4": "$", "5": "%", "6": "^", "7": "&", "8": "*", "9": "(", "0": ")",
            "-": "_", "=": "+", "[": "{", "]": "}", "\\": "|", ";": ":", "'": "\"", ",": "<", ".": ">", "/": "?"
        })
    // keys that are not text: their XKB name, label or Nerd Font icon
    readonly property var keysyms: ({
            esc: "Escape", tab: "Tab", backspace: "BackSpace", enter: "Return", space: "space",
            left: "Left", up: "Up", down: "Down", right: "Right",
            insert: "Insert", delete: "Delete", home: "Home", end: "End", pgup: "Page_Up", pgdn: "Page_Down",
            print: "Print", scrolllock: "Scroll_Lock", pause: "Pause",
            f1: "F1", f2: "F2", f3: "F3", f4: "F4", f5: "F5", f6: "F6", f7: "F7", f8: "F8", f9: "F9", f10: "F10",
            f11: "F11", f12: "F12"
        })
    // Fn turns the F keys into what is printed on the user's keyboard (Redragon K557 KALA, its manual): media player,
    // volume down / up, mute, stop, previous, play/pause, next, mail, browser home, calculator, search. Hyprland binds
    // the volume and mute keys (wpctl), the others reach the focused window.
    readonly property var fnKeysyms: ({
            f1: "XF86AudioMedia", f2: "XF86AudioLowerVolume", f3: "XF86AudioRaiseVolume", f4: "XF86AudioMute",
            f5: "XF86AudioStop", f6: "XF86AudioPrev", f7: "XF86AudioPlay", f8: "XF86AudioNext",
            f9: "XF86Mail", f10: "XF86HomePage", f11: "XF86Calculator", f12: "XF86Search"
        })
    // md-music, volume_minus, volume_plus, volume_off, stop, skip_previous, play_pause, skip_next, email, home,
    // calculator, magnify
    readonly property var fnIcons: ({
            f1: 0xF075A, f2: 0xF075E, f3: 0xF075D, f4: 0xF0581, f5: 0xF04DB, f6: 0xF04AE, f7: 0xF040E, f8: 0xF04AD,
            f9: 0xF01EE, f10: 0xF02DC, f11: 0xF00EC, f12: 0xF0349
        })
    // Fn with keys the K557 leaves free runs the shell's own tools (fnAction): S the settings, W the wallpaper picker,
    // P a new palette from the wallpaper, R a random wallpaper, Space the next size, Esc closes the keyboard. Of its own
    // Fn keys, Ins, Home, PgUp and Del set the backlight's effect (lightKeys); the others (PgDn, the arrows, Win) are left
    // alone. The tools' icons show while Fn is on: md-cog, image, palette, shuffle_variant, close.
    readonly property var fnTools: ({
            s: 0xF0493, w: 0xF02E9, p: 0xF03D8, r: 0xF049D, esc: 0xF0156, space: 0
        })
    readonly property var labels: ({
            esc: "Esc", tab: "Tab", caps: "Caps", enter: "Enter", shift: "Shift", rshift: "Shift",
            ctrl: "Ctrl", rctrl: "Ctrl", alt: "Alt", ralt: "Alt", logo: "Super", space: "", fn: "Fn",
            insert: "Ins", delete: "Del", home: "Home", end: "End", pgup: "PgUp", pgdn: "PgDn",
            print: "PrtSc", scrolllock: "ScrLk", pause: "Pause",
            f1: "F1", f2: "F2", f3: "F3", f4: "F4", f5: "F5", f6: "F6", f7: "F7", f8: "F8", f9: "F9", f10: "F10",
            f11: "F11", f12: "F12",
            numlock: "Num", kpdivide: "/", kpmultiply: "*", kpminus: "-", kpplus: "+", kpdecimal: ".",
            kp0: "0", kp1: "1", kp2: "2", kp3: "3", kp4: "4", kp5: "5", kp6: "6", kp7: "7", kp8: "8", kp9: "9"
        })
    // menu: md-menu, the lines printed on the K557's Menu key (its little pointer is drawn over them in Key); logo:
    // the Arch Linux logo (nf-linux-archlinux) where the K557 has Windows'. Backspace, both Enters and the arrow keys
    // have drawn arrows instead (Key's `arrow`), all of one line width.
    readonly property var icons: ({
            menu: 0xF035C, logo: 0xF303
        })
    // the cap's own words where they differ from `labels`, as printed on the K557
    readonly property var capLabels: ({
            caps: "CapsLk", scrolllock: "ScLk"
        })
    // a numpad key's second legend, what it is with Num Lock off (dim while Num Lock is on)
    readonly property var kpNavLabels: ({
            kp7: "Home", kp8: "↑", kp9: "PgUp", kp4: "←", kp6: "→", kp1: "End", kp2: "↓", kp3: "PgDn",
            kp0: "Ins", kpdecimal: "Del"
        })
    // the K557's lighting marks under some legends (its Fn uses them for the backlight, which the on-screen keyboard
    // leaves alone): printed only, in a little box as the F keys' media marks
    readonly property var lightMarks: ({
            insert: "1", home: "2", pgup: "3", delete: "4", end: "5", pgdn: "6",
            "-": "▼", "=": "▲", left: "◀", right: "▶", up: "▲", down: "▼"
        })
    // legends printed at the top centre rather than the top left
    readonly property var centredKeys: ["insert", "home", "pgup", "delete", "end", "pgdn", "kpdivide", "kpmultiply",
        "kpminus", "up", "down", "left", "right", "menu"]

    // The legends' font, shipped with the keyboard (fonts/, SIL Open Font License) and used by nothing else: Russo One,
    // squarish with rounded corners as the K557's legends; already heavy, so it is not made bold. Until the file loads
    // (or if it is missing) the theme's font in bold stands in.
    FontLoader {
        id: capFontFile
        source: Qt.resolvedUrl("fonts/RussoOne-Regular.ttf")
    }
    readonly property bool capFontReady: capFontFile.status === FontLoader.Ready
    readonly property string capFont: capFontReady ? capFontFile.name : Theme.font
    readonly property bool capBold: !capFontReady
    // a word wider than its key (Pause; more of them with a larger font size) is drawn smaller, so it stays on the cap:
    // measured at 100 px, as a word's width follows its pixel size
    FontMetrics {
        id: capMetrics
        font.family: root.capFont
        font.bold: root.capBold
        font.pixelSize: 100
    }
    // a binding does not watch what advanceWidth() reads: reading the family too measures again when the font changes
    function fitPx(text, px, room) {
        const w = capMetrics.font.family !== "" ? capMetrics.advanceWidth(text) : 0;
        return w > 0 && room > 0 ? Math.max(1, Math.min(px, Math.floor(100 * room / w))) : px;
    }

    // the K557's backlight, which shows through the legends and glows around them, in the rainbow of its photo, row
    // by row from the function row down: red, green, green, blue, blue, pink. Each key's legends are lit in its row's
    // colour, dim (a sign Shift would not type, a numpad key's second legend with Num Lock on, the printed marks) at
    // half of it. Fixed, whatever the theme's colours. The lock lights are red, as on the K557.
    readonly property var rowLights: ["#ff4a4a", "#45ff70", "#45ff70", "#4a8cff", "#4a8cff", "#ff4a8a"]
    readonly property color legendLit: rowLights[0]
    // the backlight's effect, chosen as on the K557 with Fn and the keys marked 1 to 4 (lightKeys): 0 the rows above,
    // 1 a rainbow in rings spreading from L (as the user's keyboard lights), 2 all red, 3 a rainbow from left to
    // right. Still pictures: nothing moves.
    property int lightMode: 0
    readonly property var lightKeys: ({
            insert: 0, home: 1, pgup: 2, delete: 3
        })
    // a key's colour in the effect; row 0 is the function row, cx the key's middle in key widths from the left edge
    function lightOf(row, cx) {
        if (lightMode === 1) {
            // L's middle: CapsLk's 1.75 and eight keys, then half of L
            const d = Math.hypot(cx - 10.25, row - 3);
            return Qt.hsla((d * 0.075) % 1, 1, 0.62, 1);
        }
        if (lightMode === 2)
            return rowLights[0];
        if (lightMode === 3)
            return Qt.hsla(Math.min(cx / 23, 1) * 0.85, 1, 0.62, 1);
        return rowLights[row];
    }

    // what the cap shows; `label` is what a click types
    function capLabel(k) {
        if (capLabels[k] !== undefined)
            return capLabels[k];
        if (k.length === 1)
            return k.toUpperCase();
        return label(k);
    }
    readonly property var modifiers: ["shift", "rshift", "ctrl", "rctrl", "alt", "ralt", "logo", "caps", "fn", "numlock"]

    // A layer surface shows on every workspace of its monitor, so it stays through workspace changes by itself; to
    // follow a move to another monitor the open state is one for all screens (Osk.shown), shown by the focused
    // monitor's panel only.
    readonly property bool here: !Hyprland.focusedMonitor || Hyprland.focusedMonitor.name === bar.screen.name
    Connections {
        target: Osk
        function onShownChanged() {
            root.open = Osk.shown;
        }
    }

    // The surface covers the whole screen and never moves or resizes; the keyboard (`kb`) moves inside it and is
    // its only input region, the rest is click-through. Moving the surface itself by its margins lagged: pointer
    // positions stay relative to the old place until the compositor has moved it.
    screen: bar.screen
    visible: open && here
    color: "transparent"
    anchors {
        top: true
        bottom: true
        left: true
        right: true
    }
    exclusionMode: ExclusionMode.Ignore
    mask: Region {
        item: kb
        regions: (root.menuOpen ? [menuRegion] : []).concat(root.helpOpen ? [helpRegion] : [])
    }
    Region {
        id: menuRegion
        item: menu
    }
    Region {
        id: helpRegion
        item: help
    }
    WlrLayershell.namespace: "sleepyshell-osk"
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None

    Component.onCompleted: Popouts.register(name, root)
    Component.onDestruction: Popouts.unregister(name, root)
    // a closed keyboard comes back with nothing held
    onOpenChanged: {
        Osk.shown = open;
        if (!open) {
            mini = false;
            menuOpen = false;
            helpOpen = false;
            letGo();
        }
    }

    // Super, Ctrl and Alt only latch for the next key; they are never held down for real. A real hold (wtype -M) was
    // tried on 2026-12-09: Hyprland then took every click on the keyboard as Super+click, so the keyboard got stuck.

    function letGo() {
        shifted = false;
        ctrl = false;
        alt = false;
        logo = false;
        fn = false;
    }

    function held(k) {
        return k === "shift" || k === "rshift" ? shifted : k === "ctrl" || k === "rctrl" ? ctrl : k === "alt" || k === "ralt" ? alt
            : k === "logo" ? logo : k === "caps" ? caps : k === "fn" ? fn : false;
    }

    function label(k) {
        if (labels[k] !== undefined)
            return labels[k];
        if (k.length !== 1)
            return "";
        if (shiftOf[k] !== undefined)
            return shifted ? shiftOf[k] : k;
        return shifted !== caps ? k.toUpperCase() : k;
    }

    // withShift: a right click, which types the key as Shift and the key would; on a modifier or Caps it is a plain click
    function press(k, withShift) {
        if (fn && fnTools[k] !== undefined) {
            letGo();
            fnAction(k);
            return;
        }
        if (fn && lightKeys[k] !== undefined) {
            letGo();
            lightMode = lightKeys[k];
            return;
        }
        if (withShift && !modifiers.includes(k))
            shifted = true;
        if (k === "shift" || k === "rshift")
            shifted = !shifted;
        else if (k === "ctrl" || k === "rctrl")
            ctrl = !ctrl;
        else if (k === "alt" || k === "ralt")
            alt = !alt;
        else if (k === "logo")
            logo = !logo;
        else if (k === "caps")
            caps = !caps;
        else if (k === "fn")
            fn = !fn;
        else if (k === "numlock")
            numLock = !numLock;
        else {
            if (k === "scrolllock")
                scrollLock = !scrollLock;
            const mods = (ctrl ? ["ctrl"] : []).concat(alt ? ["alt"] : [], logo ? ["logo"] : []);
            if (fn && fnKeysyms[k])
                Osk.key(fnKeysyms[k], mods);
            else if (kpKeysyms[k])
                Osk.key(!numLock && kpNavKeysyms[k] ? kpNavKeysyms[k] : kpKeysyms[k], mods.concat(shifted ? ["shift"] : []));
            else if (keysyms[k])
                Osk.key(keysyms[k], mods.concat(shifted ? ["shift"] : []));
            else
                Osk.text(label(k), mods);
            letGo();
        }
    }

    function fnAction(k) {
        if (k === "esc")
            open = false;
        else if (k === "space")
            setSize((sizeIndex + 1) % sizes.length);
        else if (k === "s")
            Popouts.toggle("settings");
        else if (k === "w")
            Popouts.toggle("wallpaper");
        else if (Settings.okToRun("The wallpaper wasn't changed"))
            // scripts/theme.py as the control centre's Palette and Shuffle tools run it
            Quickshell.execDetached([Quickshell.shellPath("scripts/theme.py")].concat(k === "p" ? ["--palette"] : []));
    }

    function setSize(i) {
        sizeIndex = i;
        // a larger size keeps it on the screen; done here, not on every size change, so the surface's early sizes at
        // start do not pin it to a corner
        kb.x = Math.max(0, Math.min(kb.x, width - kb.width));
        kb.y = Math.max(0, Math.min(kb.y, height - kb.height));
    }

    // the keyboard's own menu, opened by a right click between the keys; a press anywhere on the keyboard closes it
    property bool menuOpen: false
    // the menu's Help card, over the keyboard; a click on it or a press on the keyboard closes it
    property bool helpOpen: false
    // what it lists: a key or click on the left, what it does on the right
    readonly property var helpRows: [
        "Fn", "on for the next key only, as Shift; click it again to let go",
        "Fn + F1 – F12", "media player, volume down, volume up, mute, stop, previous, play / pause, next, mail, browser home, calculator, search",
        "Fn + Ins / Home / PgUp / Del", "lighting: 1 rows, 2 rainbow rings from L, 3 all red, 4 rainbow left to right",
        "Fn + S", "settings",
        "Fn + W", "wallpaper picker",
        "Fn + P", "new palette from the wallpaper",
        "Fn + R", "random wallpaper",
        "Fn + Space", "next keyboard size",
        "Fn + Esc", "close the keyboard",
        "Shift, Ctrl, Alt, Super", "on for the next key only; click again to let go",
        "Super, Ctrl, Alt on", "held down for real (up to 30 s): Super + drag moves a window",
        "Caps Lock, Num Lock", "stay on until clicked again",
        "Right click on a key", "types it with Shift",
        "Menu", "held while pressed (push-to-talk)",
        "Drag between the keys", "moves the keyboard",
        "Right click between the keys", "this menu: size, help, minimise, close"
    ]
    property real menuX: 0
    property real menuY: 0
    function openMenu(px, py) {
        menuX = px;
        menuY = py;
        menuOpen = true;
    }

    // the keyboard; it first opens centred near the bottom, then stays where it was dragged
    Rectangle {
        id: kb
        objectName: "osk-panel"
        // minimised it is a round keyboard button, still draggable; a click on it brings the keyboard back
        width: root.mini ? 56 : root.rowW + 2 * root.pad
        height: root.mini ? 56 : root.topH + 5 * root.unit + 5 * root.gap + 2 * root.pad
        x: Math.round((root.width - width) / 2)
        y: root.height - height - 48
        radius: root.mini ? width / 2 : Theme.radiusXl
        color: Theme.popupBg
        border.width: drag.pressed ? 2 : 0
        border.color: Theme.accent

        Text {
            anchors.centerIn: parent
            visible: root.mini
            text: String.fromCodePoint(0xF030C)   // md-keyboard
            font.family: Theme.iconFont
            font.pixelSize: Theme.fontSize + 12
            color: Theme.fg
        }

        // a right click between the keys (or on the small button) opens the menu; the drag area above takes only the
        // left button, so the right one comes through to here
        MouseArea {
            anchors.fill: parent
            acceptedButtons: Qt.RightButton
            onClicked: mouse => root.openMenu(kb.x + mouse.x, kb.y + mouse.y)
        }

        // a drag between the keys moves it with the pointer, kept on the screen (a click there reaches nothing under it)
        MouseArea {
            id: drag
            anchors.fill: parent
            cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
            drag.target: kb
            drag.threshold: 0
            drag.minimumX: 0
            drag.minimumY: 0
            drag.maximumX: root.width - kb.width
            drag.maximumY: root.height - kb.height
            onPressed: {
                root.menuOpen = false;
                root.helpOpen = false;
            }
            // Qt sends no click after a drag, so moving the minimised button does not open it
            onClicked: if (root.mini)
                root.mini = false
        }
    }

    // A key is a cap standing `depth` above a darker base, as a real keycap shows its side; pressed, or held as a
    // modifier, the cap sinks onto the base. It moves only while that changes, so an idle keyboard draws nothing.
    component Key: Item {
        id: key
        property string name
        property real units: 1
        property int keyH: root.unit
        // 2: reaches down over the row below (the numpad's + and Enter)
        property int rows: 1
        // which row it is in, 0 the function row, and where along it: its backlight colour (lightOf)
        property int row: 0
        readonly property color lit: root.lightOf(row, (x + width / 2) / (root.unit + root.gap))
        readonly property color dim: Qt.alpha(lit, 0.5)
        readonly property bool on: root.held(name) || (name === "menu" && area.pressed)
        readonly property bool down: on || area.pressed
        readonly property int cp: root.icons[name] ?? 0
        // a number or sign key shows both its signs, as a real keycap does: side by side, the active one bright
        readonly property string upper: root.shiftOf[name] ?? ""
        // an F key with a media key under Fn shows its icon under the F number, filled while Fn is on
        readonly property int fnCp: root.fnIcons[name] ?? 0
        readonly property int toolCp: root.fnTools[name] ?? 0
        // "back" (Backspace), "enter" (both Enters) or an arrow key's direction: a drawn arrow instead of a legend
        readonly property string arrow: name === "backspace" ? "back" : name === "enter" || name === "kpenter" ? "enter"
            : ["left", "up", "down", "right"].includes(name) ? name : ""
        readonly property bool centred: root.centredKeys.includes(name)
        readonly property string lightMark: root.lightMarks[name] ?? ""
        // held down, it repeats like a real key
        readonly property bool repeats: name === "backspace" || name === "space" || name === "left" || name === "up"
            || name === "down" || name === "right" || name === "delete"

        objectName: name ? "osk-key-" + name : ""
        // a gap between key blocks: takes its room, draws and does nothing (clicks there drag the keyboard)
        opacity: name === "" ? 0 : 1
        enabled: name !== ""
        width: Math.round(units * (root.unit + root.gap) - root.gap)
        height: rows * keyH + (rows - 1) * root.gap

        // the side of the key: copies of the cap's outline from its base (bottom left) up to where the cap is now, one
        // pixel apart; pressed, the cap sinks onto the base and covers it all, so no side shows
        Repeater {
            model: root.depth + 1
            Rectangle {
                required property int index
                visible: index <= cap.x
                x: index
                y: root.depth - index
                width: cap.width
                height: cap.height
                radius: Theme.radiusSm
                // a shade of the cap, darker, so it stands out from the panel; opaque, so the overlapping copies do not
                // darken each other
                color: Qt.darker(Theme.containerHighest, 1.45)
            }
        }

        // the cap stands up and to the right of its base, so its side shows below and on the left; it sinks down-left
        Item {
            id: cap
            width: parent.width - root.depth
            height: parent.height - root.depth
            x: key.down ? 0 : root.depth
            y: key.down ? root.depth : 0
            Behavior on x {
                NumberAnimation {
                    duration: 70
                    easing.type: Easing.OutQuad
                }
            }
            Behavior on y {
                NumberAnimation {
                    duration: 70
                    easing.type: Easing.OutQuad
                }
            }

            // while Fn is on, a key that runs a shell tool shows its icon in the top right corner
            Text {
                visible: root.fn && !!key.toolCp
                z: face.z + 1
                anchors.top: parent.top
                anchors.right: parent.right
                anchors.margins: Math.round(4 * root.textScale)
                text: key.toolCp ? String.fromCodePoint(key.toolCp) : ""
                font.family: Theme.iconFont
                font.pixelSize: Math.round((Theme.fontSize - 2) * root.textScale)
                color: key.lit
            }

            Rectangle {
                id: face
                anchors.fill: parent
                radius: Theme.radiusSm
                // a held key is shown by its cap staying down, not by a colour
                color: Theme.containerHighest
                border.width: 1
                border.color: Theme.hoverBg

                Lift {
                    id: lift
                    radius: face.radius
                    shadow: false
                }
            }

            // The legends, printed at the top of the cap as on the K557, small and bold: words and letters at the top
            // left (letters always capitals; what is typed still follows Shift and Caps Lock), icons, arrows and the
            // navigation keys at the top centre.
            Item {
                id: legend
                anchors.fill: parent
                anchors.margins: Math.round(5 * root.textScale)
                anchors.topMargin: Math.round(4 * root.textScale)
                z: face.z   // the Lift raises the face while hovered

                // the backlight shining through the legends: they are red and glow (drawn once, redrawn only when a
                // legend changes)
                layer.enabled: true
                layer.effect: MultiEffect {
                    shadowEnabled: true
                    shadowColor: key.lit
                    shadowBlur: 0.8
                    shadowScale: 1.02
                    blurMax: Math.round(12 * root.textScale)
                    shadowHorizontalOffset: 0
                    shadowVerticalOffset: 0
                }

                // the space bar's short line, at the top as printed on the K557, lit as the legends
                Rectangle {
                    visible: key.name === "space"
                    width: Math.round(root.unit * 0.8)
                    height: Math.max(2, Math.round(2 * root.textScale))
                    radius: height / 2
                    x: Math.round((legend.width - width) / 2)
                    y: Math.round(Theme.fontSize * root.textScale / 2)
                    color: key.lit
                }

                // one legend, or a numpad key's two (7 over Home; 0 and Ins side by side)
                Grid {
                    id: main
                    visible: !key.upper && !key.fnCp && !key.arrow
                    x: key.centred ? Math.round((legend.width - width) / 2) : 0
                    columns: key.name === "kp0" || key.name === "kpdecimal" ? 2 : 1
                    columnSpacing: Math.round(5 * root.textScale)
                    verticalItemAlignment: Grid.AlignBottom
                    Text {
                        textFormat: Text.PlainText
                        text: key.cp ? String.fromCodePoint(key.cp) : root.capLabel(key.name)
                        font.family: key.cp ? Theme.iconFont : root.capFont
                        font.bold: !key.cp && root.capBold
                        font.pixelSize: key.cp ? Math.round((Theme.fontSize + 2) * root.textScale)
                            : root.fitPx(text, Math.round(Theme.fontSize * root.textScale), legend.width)
                        color: key.lit
                    }
                    Text {
                        visible: !!text
                        text: root.kpNavLabels[key.name] ?? ""
                        font.family: root.capFont
                        font.bold: root.capBold
                        // beside the point on the numpad's Del key it has about two thirds of the cap
                        font.pixelSize: root.fitPx(text, Math.round((Theme.fontSize - 4) * root.textScale), legend.width * (key.name === "kpdecimal" ? 0.65 : 1))
                        color: root.numLock ? key.dim : key.lit
                    }
                }

                // the Menu key's little mouse pointer, at the lower right of its lines (md-cursor_default)
                Text {
                    visible: key.name === "menu"
                    x: main.x + Math.round(main.width * 0.55)
                    y: main.y + Math.round(main.height * 0.4)
                    text: String.fromCodePoint(0xF01C0)
                    font.family: Theme.iconFont
                    font.pixelSize: Math.round((Theme.fontSize - 3) * root.textScale)
                    color: key.lit
                    style: Text.Outline
                    styleColor: Theme.containerHighest
                }

                // a number or sign key: the sign beside its shifted sign ("1 !"), the one that would be typed bright
                Row {
                    visible: !!key.upper
                    spacing: Math.round(5 * root.textScale)
                    Text {
                        textFormat: Text.PlainText
                        text: key.name
                        font.family: root.capFont
                        font.bold: root.capBold
                        font.pixelSize: Math.round(Theme.fontSize * root.textScale)
                        color: root.shifted ? key.dim : key.lit
                    }
                    Text {
                        textFormat: Text.PlainText
                        text: key.upper
                        font.family: root.capFont
                        font.bold: root.capBold
                        font.pixelSize: Math.round(Theme.fontSize * root.textScale)
                        color: root.shifted ? key.lit : key.dim
                    }
                }

                // an F key: its number, and under it what Fn makes it, in a little box (filled while Fn is on); both
                // centred on the cap
                Column {
                    id: fCol
                    visible: !!key.fnCp
                    x: Math.round((legend.width - width) / 2)
                    spacing: Math.round(3 * root.textScale)
                    Text {
                        x: Math.round((fCol.width - width) / 2)
                        textFormat: Text.PlainText
                        text: root.capLabel(key.name)
                        font.family: root.capFont
                        font.bold: root.capBold
                        font.pixelSize: Math.round(Theme.fontSize * root.textScale)
                        color: root.fn ? key.dim : key.lit
                    }
                    Rectangle {
                        x: Math.round((fCol.width - width) / 2)
                        width: Math.round((Theme.fontSize + 3) * root.textScale)
                        height: Math.round((Theme.fontSize - 1) * root.textScale)
                        radius: 2
                        color: root.fn ? key.lit : "transparent"
                        border.width: 1
                        border.color: root.fn ? key.lit : key.dim
                        Text {
                            anchors.centerIn: parent
                            text: key.fnCp ? String.fromCodePoint(key.fnCp) : ""
                            font.family: Theme.iconFont
                            font.pixelSize: Math.round((Theme.fontSize - 4) * root.textScale)
                            color: root.fn ? Theme.containerHighest : key.lit
                        }
                    }
                }

                // a lighting mark (Ins 1 ... PgDn 6, - and =, the arrows), in a little box under the legend
                Rectangle {
                    visible: !!key.lightMark
                    x: key.centred ? Math.round((legend.width - width) / 2) : 0
                    y: Math.round((Theme.fontSize + 6) * root.textScale)
                    width: Math.round((Theme.fontSize + 3) * root.textScale)
                    height: Math.round((Theme.fontSize - 1) * root.textScale)
                    radius: 2
                    color: "transparent"
                    border.width: 1
                    border.color: key.dim
                    Text {
                        anchors.centerIn: parent
                        text: key.lightMark
                        font.family: Theme.iconFont
                        font.bold: true
                        font.pixelSize: Math.round((Theme.fontSize - 5) * root.textScale)
                        color: key.dim
                    }
                }

                // Backspace's long thin arrow, Enter's hooked one and the arrow keys' short ones, all one line width: a
                // line from the arrow head on the left, rising at its right end for Enter; an arrow key's is turned to
                // point its way
                Shape {
                    id: arrowShape
                    visible: !!key.arrow
                    readonly property bool hook: key.arrow === "enter"
                    readonly property bool arrowKey: key.arrow !== "back" && !hook
                    readonly property bool upright: key.arrow === "up" || key.arrow === "down"
                    readonly property real sw: Math.max(2, Math.round(2 * root.textScale))
                    readonly property real hl: Math.round(7 * root.textScale)   // the head's length
                    readonly property real hh: Math.round(4 * root.textScale)   // half its height
                    readonly property real cy: hook ? Math.round(root.unit * 0.2) : hh
                    width: arrowKey ? Math.round((Theme.fontSize - 1) * root.textScale) : Math.round(root.unit * (hook ? 0.6 : 0.8))
                    height: cy + hh
                    x: Math.round((legend.width - width) / 2)
                    // turned upright it reaches from (width - height) / 2 above its place to as far below
                    y: Math.round(2 * root.textScale) + (upright ? Math.round((width - height) / 2) : 0)
                    rotation: key.arrow === "up" ? 90 : key.arrow === "right" ? 180 : key.arrow === "down" ? 270 : 0
                    preferredRendererType: Shape.CurveRenderer
                    ShapePath {
                        strokeColor: key.lit
                        strokeWidth: arrowShape.sw
                        fillColor: "transparent"
                        capStyle: ShapePath.FlatCap
                        joinStyle: ShapePath.MiterJoin
                        startX: arrowShape.hook ? arrowShape.width - arrowShape.sw / 2 : arrowShape.width
                        startY: arrowShape.hook ? 0 : arrowShape.cy
                        PathLine {
                            x: arrowShape.hook ? arrowShape.width - arrowShape.sw / 2 : arrowShape.width
                            y: arrowShape.cy
                        }
                        PathLine {
                            x: arrowShape.hl - 1
                            y: arrowShape.cy
                        }
                    }
                    ShapePath {
                        strokeWidth: -1
                        fillColor: key.lit
                        startX: 0
                        startY: arrowShape.cy
                        PathLine {
                            x: arrowShape.hl
                            y: arrowShape.cy - arrowShape.hh
                        }
                        PathLine {
                            x: arrowShape.hl
                            y: arrowShape.cy + arrowShape.hh
                        }
                        PathLine {
                            x: 0
                            y: arrowShape.cy
                        }
                    }
                }
            }
        }

        MouseArea {
            id: area
            anchors.fill: parent
            cursorShape: Qt.PointingHandCursor
            // a right click is a Shift click, for a capital or a sign without clicking Shift first
            acceptedButtons: Qt.LeftButton | Qt.RightButton
            readonly property bool rightHeld: (pressedButtons & Qt.RightButton) !== 0
            // this press ran a shell tool under Fn: acted on at once, no repeat and no click after it
            property bool fnUsed: false
            // a repeating key acts on the press (its repeats follow while held), the others on the click
            // Menu is held, not clicked: down while the button is (push-to-talk dictation)
            onPressed: mouse => {
                root.menuOpen = false;
                fnUsed = root.fn && (root.fnTools[key.name] !== undefined || root.lightKeys[key.name] !== undefined);
                if (fnUsed)
                    root.press(key.name, false);
                else if (key.name === "menu")
                    Osk.hold("Menu", true);
                else if (key.repeats)
                    root.press(key.name, mouse.button === Qt.RightButton);
            }
            onReleased: if (key.name === "menu")
                Osk.hold("Menu", false)
            onCanceled: if (key.name === "menu")
                Osk.hold("Menu", false)
            onClicked: mouse => {
                if (!fnUsed && !key.repeats && key.name !== "menu")
                    root.press(key.name, mouse.button === Qt.RightButton);
            }
        }

        // the first repeat after a pause, then quick ones, as a real key does
        Timer {
            interval: 400
            running: key.repeats && area.pressed && !area.fnUsed
            repeat: true
            onTriggered: {
                interval = 50;
                root.press(key.name, area.rightHeld);
            }
            onRunningChanged: if (!running)
                interval = 400
        }
    }

    // The backlight shining out from under each key onto the plate around it, in the key's colour: a soft glow the size of
    // the key, laid out as the keys are but drawn under all of them, so a key's glow never covers its neighbour.
    // Plain delegates, not an inline component: the live shell's hot reload refused a newly added inline component
    // ("Glow is not a type") and kept running the old config.
    Column {
        visible: !root.mini
        x: kb.x + root.pad
        y: kb.y + root.pad
        spacing: root.gap
        Row {
            spacing: root.gap
            Repeater {
                model: root.fRow
                Item {
                    id: fGlow
                    required property var modelData
                    width: Math.round(modelData[1] * (root.unit + root.gap) - root.gap)
                    height: root.topH
                    RectangularShadow {
                        visible: fGlow.modelData[0] !== ""
                        anchors.fill: parent
                        radius: Theme.radiusSm
                        blur: Math.round(9 * root.textScale)
                        spread: Math.round(1 * root.textScale)
                        color: Qt.alpha(root.lightOf(0, (fGlow.x + fGlow.width / 2) / (root.unit + root.gap)), 0.55)
                    }
                }
            }
        }
        Repeater {
            model: root.layout
            Row {
                id: glowLine
                required property var modelData
                required property int index
                height: root.unit
                spacing: root.gap
                Repeater {
                    model: glowLine.modelData
                    Item {
                        id: glow
                        required property var modelData
                        width: Math.round(modelData[1] * (root.unit + root.gap) - root.gap)
                        height: (modelData[2] ?? 1) * root.unit + ((modelData[2] ?? 1) - 1) * root.gap
                        RectangularShadow {
                            visible: glow.modelData[0] !== ""
                            anchors.fill: parent
                            radius: Theme.radiusSm
                            blur: Math.round(9 * root.textScale)
                            spread: Math.round(1 * root.textScale)
                            color: Qt.alpha(root.lightOf(glowLine.index + 1, (glow.x + glow.width / 2) / (root.unit + root.gap)), 0.55)
                        }
                    }
                }
            }
        }
    }

    Column {
        visible: !root.mini
        x: kb.x + root.pad
        y: kb.y + root.pad
        spacing: root.gap

        // Esc and F1-F12, then PrtSc, ScrLk and Pause over the navigation block
        Row {
            spacing: root.gap
            Repeater {
                model: root.fRow
                Key {
                    required property var modelData
                    name: modelData[0]
                    units: modelData[1]
                    keyH: root.topH
                }
            }

            // the lock lights over the numpad, as on the K557: Num Lock, Caps Lock, Scroll Lock (md-numeric_1_box_outline,
            // alpha_a_box_outline, arrow_vertical_lock), each with a small light under it
            Row {
                width: Math.round(4 * (root.unit + root.gap) - root.gap)
                height: root.topH
                Repeater {
                    model: [["num", 0xF03A6, root.numLock], ["caps", 0xF0BEB, root.caps], ["scroll", 0xF115C, root.scrollLock]]
                    Column {
                        id: led
                        required property var modelData
                        objectName: "osk-led-" + modelData[0]
                        width: parent.width / 3
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: Math.round(4 * root.textScale)
                        Text {
                            anchors.horizontalCenter: parent.horizontalCenter
                            text: String.fromCodePoint(led.modelData[1])
                            font.family: Theme.iconFont
                            font.pixelSize: Math.round(Theme.fontSize * root.textScale)
                            color: Theme.fgMuted
                        }
                        Rectangle {
                            anchors.horizontalCenter: parent.horizontalCenter
                            width: Math.max(4, Math.round(5 * root.textScale))
                            height: width
                            radius: width / 2
                            color: led.modelData[2] ? root.legendLit : Qt.alpha(Theme.fgMuted, 0.3)
                        }
                    }
                }
            }
        }

        Repeater {
            model: root.layout

            // as tall as one key, so a two-row key reaches over the next row instead of pushing it down
            Row {
                id: line
                required property var modelData
                required property int index
                height: root.unit
                spacing: root.gap

                Repeater {
                    model: line.modelData
                    Key {
                        required property var modelData
                        row: line.index + 1
                        name: modelData[0]
                        units: modelData[1]
                        rows: modelData[2] ?? 1
                    }
                }
            }
        }
    }

    // the menu: sizes, Minimise and Close, where the right click was (kept on the screen); the small button's menu has
    // Close only
    Rectangle {
        id: menu
        objectName: "osk-menu"
        visible: root.menuOpen
        width: 180
        height: menuCol.implicitHeight + 2 * 8
        x: Math.min(root.menuX, root.width - width)
        y: Math.min(root.menuY, root.height - height)
        radius: Theme.radiusLg
        color: Theme.popupBg
        border.width: 1
        border.color: Theme.hoverBg

        Column {
            id: menuCol
            x: 8
            y: 8
            width: parent.width - 16
            spacing: 2

            Row {
                visible: !root.mini
                width: parent.width
                spacing: 2
                Repeater {
                    model: ["S", "M", "L"]
                    MenuItem {
                        required property string modelData
                        required property int index
                        objectName: "osk-menu-size-" + modelData.toLowerCase()
                        width: (menuCol.width - 4) / 3
                        label: modelData
                        centred: true
                        selected: root.sizeIndex === index
                        onClicked: {
                            root.menuOpen = false;
                            root.setSize(index);
                        }
                    }
                }
            }
            MenuItem {
                objectName: "osk-menu-help"
                visible: !root.mini
                width: parent.width
                icon: 0xF0625   // md-help_circle_outline
                label: "Help"
                onClicked: {
                    root.menuOpen = false;
                    root.helpOpen = true;
                }
            }
            MenuItem {
                objectName: "osk-menu-minimize"
                visible: !root.mini
                width: parent.width
                icon: 0xF05B0   // md-window_minimize
                label: "Minimise"
                onClicked: root.mini = true
            }
            MenuItem {
                objectName: "osk-menu-close"
                width: parent.width
                icon: 0xF05AD   // md-window_close
                label: "Close"
                danger: true
                onClicked: root.open = false
            }
        }
    }

    // the Help card: centred over the keyboard, kept on the screen
    Rectangle {
        id: help
        objectName: "osk-help"
        visible: root.helpOpen
        width: helpCol.implicitWidth + 2 * root.pad
        height: helpCol.implicitHeight + 2 * root.pad
        x: Math.max(0, Math.min(kb.x + (kb.width - width) / 2, root.width - width))
        y: Math.max(0, Math.min(kb.y + (kb.height - height) / 2, root.height - height))
        radius: Theme.radiusLg
        color: Theme.popupBg
        border.width: 1
        border.color: Theme.hoverBg

        MouseArea {
            anchors.fill: parent
            onClicked: root.helpOpen = false
        }

        Column {
            id: helpCol
            x: root.pad
            y: root.pad
            spacing: Math.round(Theme.gap * 1.5)
            Text {
                text: "On-screen keyboard"
                font.family: Theme.font
                font.bold: true
                font.pixelSize: Theme.fontSize + 2
                color: Theme.fg
            }
            Grid {
                columns: 2
                columnSpacing: 2 * Theme.gap
                rowSpacing: Math.round(Theme.gap / 2)
                Repeater {
                    model: root.helpRows
                    Text {
                        required property string modelData
                        required property int index
                        // the keys in the keyboard's own font and red; what they do in the theme's
                        textFormat: Text.PlainText
                        text: modelData
                        width: index % 2 ? Math.min(implicitWidth, 520) : implicitWidth
                        wrapMode: Text.WordWrap
                        font.family: index % 2 ? Theme.font : root.capFont
                        font.bold: index % 2 ? false : root.capBold
                        font.pixelSize: Theme.fontSize
                        color: index % 2 ? Theme.fg : root.legendLit
                    }
                }
            }
            Text {
                text: "Click to close"
                font.family: Theme.font
                font.pixelSize: Theme.fontSize - 2
                color: Theme.fgMuted
            }
        }
    }
}
