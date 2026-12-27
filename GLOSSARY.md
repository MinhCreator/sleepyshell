# sleepyshell

The shared words for talking about sleepyshell, a desktop shell for Hyprland: what each thing on screen and
behind it is called, so the user and Claude mean the same thing when they name it.

## On screen

**Bar**:
The three **Islands** along the top edge of one monitor, seen as a whole. Each monitor has its own **Bar**.
_Also said_: Sleepybar (same thing)
_Avoid_: panel, top bar (when the whole program is meant, say **Shell**)

**Island**:
One of the three floating shapes that make up the **Bar**: the **Left island**, the **Centre island** or the
**Right island**.
_Avoid_: module, section, pill

**Left island**:
The **Island** on the left that holds the **Workspace indicators**.

**Workspace indicator**:
The mark for one workspace on the **Left island**. Its look depends on the style: a filled circle for a
workspace with windows, a ring for an empty one.
_Avoid_: dot (only one of its looks)

**Special workspace**:
The hidden workspace **Hyprland** shows on top when it is toggled. While it is open, the **Left island**
extends to the right and shows it with a **Workspace indicator**, as if it were one more workspace.
_Also said_: hidden workspace
_Avoid_: magic (only its default name)

**Centre island**:
The **Island** in the middle with the clock and other readouts; it is the one that expands.
_Also said_: middle island, clock island (same thing)

**Right island**:
The **Island** on the right that holds the **Widgets** and the **Tray**.

**Tray**:
The place on the **Right island** where other apps put their own icons. Those icons belong to the apps, so
they are not **Widgets**; an icon's menu is a **Dropdown**.
_Also said_: system tray

**Widget**:
One item sitting on an **Island**, from a full control to a small icon that only indicates something. A
**Widget** can have a **Dropdown**, which is then part of it.
_Avoid_: indicator, applet, module

**Dropdown**:
A part of a **Widget** that animates down out of its **Island** and stays attached to it, opened by a left or
right click: the notification list under the bell, the apps using the microphone, a tray app's menu. What
makes it a **Dropdown** is the drop-down motion and the attachment, not the kind of click. The **Centre
island** expanding is not a **Dropdown**.
_Avoid_: popout, panel, flyout, context menu

**Popup**:
Something that appears on its own on top of everything, not attached to an **Island**, usually floating,
sometimes fixed in the middle of the screen; what it is for depends on the context, so name the kind
(**Notification**, **Prompt popup**) when it matters. The bubble that shows the volume or brightness level
while it changes is a **Popup** too.
_Avoid_: overlay, OSD, bubble

**Notification**:
A **Popup** that shows a message from an app or the system and goes away by itself. The bell on the **Right
island** is a **Widget**; the list it opens is its **Dropdown**.
_Avoid_: toast

**Prompt popup**:
A **Popup** that asks the user for something and waits for the answer, such as the password prompt when an
app needs admin rights.
_Avoid_: dialog

**Mini app**:
A self-contained tool the **Shell** shows, with enough features of its own that it is neither a **Widget**
nor a **Popup**, such as the on-screen keyboard (and, planned, the Wi-Fi and Bluetooth apps).

**Power menu**:
The menu for locking, logging out, restarting or shutting down. A kind of its own: it is not a **Prompt
popup**.
_Also said_: session menu (same thing)

**Calendar**:
The calendar window. A placeholder for now, meant to grow into a **Mini app**.

**Control centre**:
The **Centre island** in its expanded state, gathering **Cards**, **Island shortcuts**, system readouts and
the audio and brightness controls. The user picks and orders what it holds.

**Card**:
A bigger item in the **Control centre** with an on/off state and a status line, some of which open a list
under them, such as Wi-Fi or night light. (Name still being tried out.)
_Avoid_: tile, toggle

**Island shortcut**:
A small button in the **Control centre** that opens or does one thing, such as the colour picker,
**Sleepysettings** or one the user added. (Name still being tried out.)
_Avoid_: tool, action, plain "shortcut" (it means a key combination)

**Wallpaper picker**:
The grid of wallpapers to choose from. Still being reworked, so it is deliberately not called a **Popup**,
**Dropdown** or **Mini app** yet.

**Live preview**:
A setting changed in **Sleepysettings** that already shows on the **Bar**, changing in front of the user's
eyes, before it is applied; closing without applying takes it back.
_Also said_: live view
_Avoid_: draft, staged, pending

**Recommended settings**:
The settings sleepyshell ships with, taken from the user's own setup. A new install starts from them, and
anyone who breaks their settings can always go back to them.
_Avoid_: defaults (when the user's own values are meant)

**Still frame**:
A surface at rest that draws nothing new: it only redraws while it animates or its content changes. Every
**Island**, **Popup**, **Mini app** and window is meant to be a **Still frame** when nothing is happening.

## Apps

**Sleepysettings**:
The settings app for the **Shell**. A separate window, but it comes with the **Shell** and cannot be
installed without it.
_Also said_: Settings, settings window (same thing)

**System tab**:
The read-only page in **Sleepysettings** that shows what this machine is (system, hardware, versions) and
which sleepyshell version is running, on **Main** or on **Dev**.

**Sleepylock**:
The lock screen, a full app of its own that works without the **Shell** and is meant to be installable
without it.
_Avoid_: lock (for the app; "lock" is what it does)

**Sleepykeys**:
The user's own set of keybinds that sleepyshell sets up in **Hyprland**.
_Avoid_: keybinds window (that is the **Keybinds cheat sheet**)

**Keybinds cheat sheet**:
The read-only window that lists every keybind, like the key cheat sheet most desktops have.
_Avoid_: Sleepykeys (that is the keybind set)

## Behind the screen

**Installer**:
The one-command, full-screen terminal install of sleepyshell, mainly for setting up the user's own machines
again; the user picks which **Components** to install.

**Component**:
One part of sleepyshell the **Installer** offers to install, with what it needs; the **Shell** itself is always
installed, the rest can be left out, and a feature whose **Component** is missing is greyed out or hidden.
_Avoid_: part, module

**Shell**:
The program that runs for the whole session and draws every **Bar**, along with everything else that is not
a separate window.
_Avoid_: bar (for the program)

**Main**:
The stable version of sleepyshell, the one releases come from.
_Also said_: stable

**Dev**:
The unstable version: every feature lands here first and all of it later reaches **Main**; nothing stays on
**Dev** only.
_Also said_: unstable

**Smart zone**:
The first 150k tokens of an agent's context, where it still works well. Every issue is cut to fit in one
**Smart zone**; one that does not is split.

**Two-way door**:
A change that can be walked back: reverting it puts everything as it was, because it changes none of the user's
files and nothing that outlives the code. Claude may merge a **Two-way door** PR itself once its tests pass.
_Avoid_: safe change, low-risk change

**One-way door**:
A change that cannot be fully walked back by reverting it: it rewrites, moves or deletes the user's files, or
makes a decision later work is built on. Only the user approves a **One-way door** PR.
_Avoid_: breaking change (a **One-way door** need not break anything)

**Blast radius**:
What a change can reach if it goes wrong: the code paths and the user's files it touches. Every PR says whether
it is a **Two-way door** or a **One-way door** and names its **Blast radius**.

**Hang**:
A test or program that stops making progress but neither ends nor fails: no new output, no result, it waits
for ever. Unlike a failure, it says nothing about what went wrong, so a **Hang** is first run alone under a
time limit, then compared with the same run on **Dev**.
_Also said_: stuck
_Avoid_: freeze (a frozen screen, which the user sees), crash (the program ends)

**Palette**:
The colour roles the **Shell** and every app draw with (surface, primary, outline and the rest), made by the
theme from the wallpaper or a preset with matugen.
_Avoid_: colours, colour scheme (for the set of roles), colors.json (only the file it used to live in)

**Hyprland**:
The compositor sleepyshell is made for, and the only one it will ever support; its config rules are followed
as Hyprland defines them.
_Avoid_: the compositor, the WM
