# Security policy

sleepyshell is a desktop shell for Hyprland, written in Quickshell (QML) with Python helpers (started with `python3 -I`). It runs as the
logged-in user, holds no extra privileges and never asks for root (the installer, `install.sh`, uses sudo for
the steps named under "What the installer does"). Four processes share one folder: the bar
(`qs -c sleepyshell`, also the notification daemon and the polkit agent), the settings app (Sleepysettings),
the lock screen (Sleepylock) and the Keybinds window.

sleepyshell is a personal project, but issues are appreciated: bugs and ideas go to the public issue tracker,
security problems to a private report (below).

## Supported versions

| Version | Supported |
|---|---|
| The latest release and `main` | Yes: fixes land on `main` and go out with the next release |
| Older releases | No: update to the latest release |
| The `dev` branch and its development-only tools | Not a release; report what you find all the same |

## Reporting a vulnerability

Please report it privately: open the **Security** tab of this repository and choose **Report a
vulnerability**. Do not open a public issue for a security problem.

Useful details: what you sent to the shell (a notification, a tray menu, a socket message, a file), what you
saw, and the commit or release you tested.

What you can expect:

- The project is maintained by one person on a best-effort basis. A report gets a first answer as soon as it
  is seen, usually within a few days.
- The report stays private while it is worked on. You hear whether it is accepted, and if not, why.
- An accepted problem is fixed on `main` and released. The advisory is then published, with credit to you if
  you want it.
- There is no bug bounty.

The checks that run on changes to the shell are described in the
README's [Security](README.md#security) section.

## Trust model

The shell is a single-user desktop component. It trusts the user's own session: a process that already runs
as the same user can do anything the user can, and the shell does not try to stop it. What the shell does
defend against is being turned into a tool by text and files it did not write: notifications, tray menus,
device names, configuration files written by someone else.

## What reaches the shell from outside

| Input | Where it comes from | How it is handled |
|---|---|---|
| Notifications: summary, app name, body, action labels, an image or icon path | Any D-Bus client, including a browser relaying a web page | Rendered as plain text (`Text.PlainText`), never as markup; `<b>`, `<i>`, `<u>` are stripped from the body; the server reports `bodyMarkupSupported: false`. Summary, body, app name and action labels are cut to 300, 2000, 100 and 60 characters, a card shows at most 6 actions and one line of title, and control characters and bidirectional overrides are removed (`services/NotifText.js`). The history keeps the newest 100, of these at most 30 with a picture sent as image data and 3 with more than 65,536 characters in their texts, icon names, actions and hints (names, texts, lists of texts and bytes; a hint of a nested type is not measured), because each can be tens of megabytes. An image or icon loads only from a local source: a file, the icon theme, or image data the app sent over D-Bus. A remote URL (`http`, `https` or any other scheme) is never fetched; the card falls back to the app's icon, else to the bell. A file (also a tray or tray menu icon) is never opened by the shell itself: `scripts/imagegate.py` takes a regular file of an image type, at most 64 MB, a JPEG only with at most 100 scans (each one draws the whole picture again), a PNG with at most 8 MB of unzipped text, an SVG only when it refers to no other file (a style sheet line above the drawing counts, and a picture inside it must be a real PNG or JPEG by its bytes, all of them together at most 32 million pixels), holds no font of its own and does not ask for more than a fixed amount of drawing (references are followed, and the points of paths, the steps of filters and the dashes of lines are counted, so a small file cannot keep Qt busy for minutes; the slowest ones measured take about 0.4 seconds as the 40-pixel icon of a card and 3 seconds on a screen at 200%) or for buffers of more than 100 times the area of the picture (filters, masks, patterns and groups with an opacity need them); the check itself gets 5 seconds a file and 1 GB of memory, and the shell loads a private copy in `XDG_RUNTIME_DIR`, so a FIFO cannot freeze it and the file cannot be swapped after the check. A card and a toast decode that copy beside the thread that draws, so a slow picture does not freeze the Bar. Not covered: a file on a mount that hangs in the kernel can still hold up all later images, one Notification with tens of thousands of actions blocks the Bar for seconds inside Quickshell, and Qt decodes up to 256 MB for one picture, with as much again or more while it unpacks a progressive JPEG. A click opens a named file only when `scripts/copyimage.sh` finds PNG, JPEG, GIF or WebP bytes in a regular file, and a path with a control character is not taken; the opener reads the file afterwards, so a sender that swaps it in between is not caught. |
| Urgency of a notification: its critical hint, desktop entry and app name | Any D-Bus client; both names are the sender's own claim | An urgent one (critical, or an app named in the `urgentApps` setting) pops up under do not disturb, stays until dismissed and plays the sound. Any client can claim critical or a listed app's name, so it can keep toasts on screen and ring. The toast limit bounds what shows (the rest wait behind the "+N more" pill), but urgent ones still waiting to be seen are exempt from the history cap of 100. At 200 they go too (`services/NotifCap.js`): the sender with the most loses its oldest first, so a flood pushes out itself first. A flood that uses many names can still push out a real one. At most one sound plays at a time (a chime asked for while one plays is dropped, so a flood rings once per chime length) and a player that hangs is stopped after 10 s. The sound is always the file from the `urgentSoundFile` setting: a notification's own `sound-file` or `sound-name` hint is ignored. A browser does not name the website, so listing a browser makes every site allowed to notify in it urgent. |
| The reader named in a KeePassXC notification ("was used by <command> (PID: n)") | Any D-Bus client: the app name "KeePassXC" and the body are the sender's own claim | Shown as plain text with that app's icon from its desktop entry; only the last "was used by" counts, so an entry's name cannot stand in for the reader. For secret-tool, the names of up to 6 parent processes are read from `/proc/<pid>/status` by one `awk` run at a time (the PID is digits only, passed as an argument, never in a script; at most 8 lookups wait, the oldest dropped). They are used only when the first name is secret-tool's own, so a PID now held by another process is not trusted. A fake KeePassXC notification can make the card name any process the user can see in `/proc`, which every local app can already read. The card is a hint, not proof of who read a secret. |
| A click on a notification | The notification's own data | Goes to the app's default action, else its window found by class (app id, never title), else the image file it names, and only if that is an absolute local path with an image extension (`file://` decoded first). |
| Screenshot preview on a card | A sender named "hyprshot" or a path containing `/Screenshots/` | Decodes the local image for display only, at most 400 by 720 pixels; nothing is sent anywhere. An SVG shows as the icon only, never as a preview. Any app can ask for a preview of an image the user can read; turn it off with the `shotPreview` setting. |
| System tray items: labels, icons, menu structure | Tray clients | Plain text. A menu label is one line of at most 200 characters without control characters and bidirectional overrides, and a menu shows at most 200 entries. The Bar shows at most 30 items. Icons load only from the icon theme, image data the app sent, or a file in an absolute icon folder; a remote URL is never fetched. |
| Wi-Fi and Bluetooth names | Nearby access points and devices | Plain text, one line of at most 100 characters without control characters and bidirectional overrides. A Bluetooth device is marked trusted only after pairing has succeeded. |
| PipeWire application names, EDID monitor names, polkit request text, package names, QML error text | PipeWire, the monitors, the polkit helper, pacman and paru, Quickshell | Plain text, everywhere. |
| A keybind file imported in the Keybinds tab | Often written by someone else | Parsed as text, never evaluated: no `load`, `require`, variables, concatenation or function calls. Only `hl.bind("KEYS", hl.dsp.<action>(<literal>)[, { option = true }])` lines are accepted, with the action and the options from closed lists; the line written to `sleepybinds.lua` is rebuilt from the parsed values. A `.conf` file's bind lines are read the same way; a line longer than 8000 characters once its `$variables` are filled in is refused, and so is the rest of a file whose lines grow past 2 million characters together. A command with a control, invisible or direction-changing character, or one that looks blank, is refused, and the preview shows each command in full and names the keybind's options, first of all that it also works while the screen is locked. Everything else is refused and listed with its line number. The file must be text and at most 256 KB. Nothing is written until Add and Apply, and the previous file is backed up first. |
| The user's Hyprland files | `~/.config/hypr` | Read as text for keybind discovery and the Config tab checks; never evaluated. |
| Voxtype's config | `~/.config/voxtype/config.toml` (the Config tab can name another file), only while the Voxtype language badge is switched on or Voxtype has a tray icon | Read only, never written: only the `[whisper]` table is cut out of the text and parsed by `Toml.js` (the rest of Voxtype's file is never parsed), and only `whisper.language` is used, and only the values `en` and `sr` show. A `[whisper]` table that does not parse or is named twice, a list of languages, a dotted key outside the table or any other value shows no badge and no selected language in the tray menu. Picking the other language in that menu runs `python3 -I ptt.py lang` with the `ptt.py` that lies in the same folder as that config file, started directly with no shell, on a click only; the language rows are not shown when that file is missing. The shell does not write or check the script. |
| How hypridle is started | The user's own running `hypridle` process (`/proc`; processes of other users, and ones not readable as the user's, are ignored), a launch in the Hyprland files, `hypridle.service` | Read only to find the `-c` file hypridle reads. Before writing, `idle.py` resolves the file once and, while holding its lock, refuses it (nothing written) unless the folder holding its name and the folder holding the real file (a symlink's target) both lie inside the home or config folder (links resolved; an empty or relative `XDG_CONFIG_HOME` counts as unset), belong to the user and are writable by no one else (group write only for the user's own private group), and the file and the link belong to the user. Create checks the place before it makes any folder. The backup and the temporary file are made beside the real file, never through a name that already exists. The lock is in `$XDG_RUNTIME_DIR` (else a per-user name in the temporary folder), opened without following links and refused if it is not the user's. Create and Replace pass the path and the real file the user confirmed; anything else at write time writes nothing. |
| `sleepysettings.toml` | The shell's own settings file | Parsed by the shell's own `Toml.js`. The theme and idle scripts and the Installer read it through `scripts/settingsfile.py`, which gives them the same values. Numbers are clamped to their ranges on read. A file that does not parse names the line, keeps the last good values and is not written until it parses again: Apply answers that nothing was saved and why, and the change stays unapplied. A value that is saved at once, without Apply (the bell's do not disturb), works until the file is read again or the shell restarts. While Sleepysettings is open, the damaged text is copied to `sleepysettings.toml.broken`. A save reads the file first, so an edit made a moment before is kept. A `[palette]` section is copied as it is; a role in it counts only as `#rrggbb`, any other value falls back to the older colour, so it cannot keep the lock screen from showing. The file can hold commands (lid and battery actions, custom tools, apps that start on a workspace), the terminal's program name and the paths the shell writes to: treat one from someone else like a script from them. |
| Calendar events: title, place | khal, so also invitations and subscribed calendars | Plain text, one line of at most 300 characters each. |
| Wallpaper files | The folder set in the settings, often filled from the internet | The picker lists only regular files with the first bytes of PNG, JPEG or WebP (`scripts/pictures.py`); Qt decodes them in the Bar. `scripts/theme.py` refuses an animated WebP, which awww and ImageMagick would unpack whole. The lock shows the wallpaper that awww reports, without this check. |
| Community themes | `themes/*.toml` | Only values of the form `#rrggbb` or `#rrggbbaa` are accepted; they are pasted into the files the matugen templates name, so anything else stops the run with nothing written. |
| Keybind reports | Hyprland, from the shell's `data/keyreport.lua`, which `hyprland.lua` loads | Only while the keybind overlay is on: the modifier mask and key name of a keybind that fired, as a custom event; a key that is not a keybind (typing) is never reported. Shown as plain text in the overlay's pill, kept only until the next one. The click circles get only "left" or "right" from their own pass-through binds and ask Hyprland for the pointer's place. Any program running as the user can read Hyprland's event socket, as for every other event; while the overlay is on, that includes which keybind was used. |
| Clipboard contents | Never read | The clipboard button only starts the optional walker launcher in its clipboard mode. |
| Window titles and media players | Not used | The bar shows workspaces only and has no media widget. |

## What the shell can run

Every command the shell starts is an argument array: text from outside is never part of a script or of a command
line a shell reads; where a program needs it, it is an argument of its own. The few `sh -c` uses take fixed
strings, with a path or a log line as a positional argument (the user's own commands, below, are the exception). The commands that do come from the user's own input
run with the same trust as a bind typed by hand:

- the editor, file manager and terminal chosen in the Apps tab;
- commands typed into the Keybinds tab, and the custom control-centre tools (an app's desktop entry, a
  command through `sh -c`, or a link through `xdg-open`), on a click only;
- apps or commands set to start on a workspace at login, written to Hyprland as escaped Lua string literals (a
  blank row starts nothing);
- the custom commands for "When lid closes" and "Action at critical level" (`cmd:<command>` in
  `sleepysettings.toml`, one line of at most 300 characters). They run through `sh -c` in one place, only when
  the lid closes or the 60 s critical countdown ends, never while typed, staged or received.

The keybind overlay and the click circles switch Hyprland's side on and off through `hyprctl eval` with fixed Lua
code (a flag, and two pass-through click binds kept in a table and removed through their own handles, so a bind of
the user's is never touched); both are cleared when the bar starts and when it ends.

Install hints for a missing program are shown with a copy button and never run. Whether a program exists is
probed with `command -v` and the name as an argument; whether a package exists is asked of the local package
database, read only. "Update now" opens a terminal running `scripts/update.sh` (`paru -Syu`); the password
prompt belongs to that terminal and the shell never sees it. The update check syncs a private copy of the
package databases under `$XDG_RUNTIME_DIR` (without it, in a fresh `mktemp -d` folder removed after the check); a lock there keeps
two checks from running at once, and a query that fails is never counted as "nothing pending".
The shell itself makes no network connections.

## Boundaries between the parts

**IPC and Hyprland events.** Anything running as the same user can call the shell's IPC and send its custom
events through Hyprland's socket. This is Quickshell's and Hyprland's normal model. None of these return data or
run a command of the caller's choosing.

- The bar (target `sleepybar`): `toggle(name)` opens or closes a popup, `sleepylock()` starts the lock screen,
  `clearNotifications()` clears the notification list, and `recording(on)` shows or hides the right island's
  recording dot. The dot is only what a recorder says: any caller can show it, or hide it while a recording runs.
- Sleepysettings, while it runs (target `sleepysettings`): `close()`, `tab(name)`, `stage(key,
  value)` and `discard()`. `stage` takes plain settings only (a number is clamped to its range; lists and tables
  are refused) and only stages them: the bar previews them, and nothing is written until the user presses Apply.
- The Keybinds window, while it runs (target `sleepykeys`): `close()`.
- Custom events through Hyprland's socket: `sleepyshell:toggle:<name>`, `sleepyshell:sleepylock`,
  `sleepyshell:capslock`, `sleepyshell:keybinds`, `sleepyshell:keys`, `sleepyshell:clicks`,
  `sleepyshell:lid:closed|open` and `sleepyshell:dim|undim`. They open a popup, start the lock screen, re-read
  the Caps Lock LED, open or close the Keybinds window, switch the keybind overlay or the click circles, or dim the
  bar. The shell takes the lid over from logind only while a
  switch bind for that event is in the Hyprland config and the running Hyprland has it too, one that also works with
  the screen locked, and logind gets it back when the shell ends or crashes. `sleepyshell:lid:closed` runs the lid action the user chose (suspend, hibernate, lock, or their own
  custom command) on a laptop, so any caller can trigger that action.
- The optional demo tool in `tools/showoff` is its own Quickshell instance with its own target (`showoff`):
  while it runs, `record()` starts or stops a screen recording.

**The settings socket.** Sleepysettings and the bar talk over a Unix socket at
`$XDG_RUNTIME_DIR/sleepyshell-settings-<hash>.sock`, where the hash comes from the shell's folder (links
resolved): each copy of the shell has its own socket, so a second copy (a test copy) never reaches the running
bar. The code does not authenticate the peer; the protection is the runtime directory, which the
system makes per user and mode 0700. Before either end opens the socket, the shell checks that directory: it
refuses one that is unset, relative or one of the shared folders by name, and then one that, with links resolved,
is not a directory owned by the user with no rights for group or others (or lies in one of the shared folders
after all). The socket is opened under the resolved path. A check that cannot run refuses too. The directory's
parents are not checked, and the check is made once, when the process starts. The
messages only stage, commit or toggle: `preview`, `commit` (the bar writes `sleepysettings.toml`) and `toggle`
(open a popup), plus `chime` (play the urgent-notification sound file chosen in the settings, for the Play button). No message can run a command or write a Hyprland file; a commit may store a custom lid or
battery command, which runs on that event, never on receipt. Every `preview` and `commit` is checked against the
settings schema before anything is applied: an unknown key or a value of the wrong kind refuses the whole
message, and numbers are clamped to their range. Any process that can open the socket can change the shell's
settings, which is why it must stay in the private runtime directory: if `XDG_RUNTIME_DIR` fails the check
above, neither end opens the socket; the bar logs one line, Sleepysettings says it has no link to the
bar and saves the file itself on Apply, without a live preview. The
lock's flock file has no such fallback: it is used only inside a runtime directory the user owns, and without
one the lock starts without it rather than not at all. A flock file that cannot be opened does not stop the lock either.

**Passwords.** Sleepylock checks the password with PAM directly, using the `login` service, so `pam_faillock`
counts wrong attempts like a TTY login. PAM is answered with the password as it was when the check started, so
Escape or more typing during the check never changes it. A check that takes longer than 30 seconds is stopped
and the lock says so; the field then takes a new password. When PAM says why it refused (an account
blocked after too many wrong passwords), the lock shows that text as plain text, without control characters and
with a bounded length. The polkit prompt answers through Quickshell's polkit
agent flow; Escape cancels it at any time, also while PAM is checking, and a check that takes longer than 30
seconds is cancelled with a notification. A Wi-Fi key goes to NetworkManager over D-Bus. No password is put on
a command line or in a log line. The lock keeps the typed password only in memory, never in the state it keeps
across a reload (that is only whether it is locked), and empties it when a check ends or is stopped. The lock's field takes
typing only: no undo (it would bring an erased password back) and no paste, by key or middle click.

**The lock.** Sleepylock is its own process, so a crash or reload of the bar can never unlock a session. Its own
process does not reload either: files changed in the shell folder while locked take effect at the next lock. It
listens to logind's `Lock` and `Unlock` only for its own session (it asks logind for the session's object path
and fails closed until it has it), so another session being unlocked leaves it locked. A flock allows one lock
process at a time. If the compositor does not confirm the lock within 8 s, a watchdog gives up and the lock exits with
an error. Hyprland hides the session as soon as it is asked and confirms within 5 s, so the session can then be hidden
without a password field: a new lock (SUPER+L) takes it over. Killing the lock process by hand leaves the compositor's lock in place; a new lock
process can take it over, and `loginctl unlock-session` from a TTY is the supported way out. When hypridle runs
as a systemd service, its `lock_cmd` starts the lock in a systemd scope of its own (`systemd-run --user
--scope`), so a restart of `hypridle.service` (the bar does one when the charger is plugged in or out and the timers differ) does not stop the lock
with it. A lock that does not start says so in a notification, from each of the two launchers. The bar clears systemd's
count of starts before that restart: systemd refuses a sixth start within 10 s, and without hypridle nothing locks
before sleep. A hypridle that failed is started again, one the user stopped is not, and a restart that fails is told.
Without a battery the bar never rewrites `hypridle.conf`; a file with an older version's lock command is only
reported, once at each start, until Apply.

## What the shell writes

A file the user owns is changed only after a question that shows exactly what will change, with a backup
kept; everything else is written on Apply or on an explicit action. The one thing written in the background is
named under `hypridle.conf`.

- Its own files: `sleepysettings.toml` beside the shell; the colours in
  `~/.local/state/quickshell/colors.json` (`XDG_STATE_HOME` is not read) or in the file the settings key
  `pathColors` names (a community theme writes it also when no matugen template does; a path other than the default
  must then be a full path to a palette file or to no file yet); the folder-icon overlay under
  `$XDG_DATA_HOME/icons`; hidden desktop entries for the web mail services chosen in the Apps tab; the last seed
  colour and previews in the cache folder.
- The Hyprland files it owns: `monitors.lua`, `nightlight.lua` with `nightlight.frag`, and `sleepybinds.lua`. Apply
  keeps a dated backup of `monitors.lua` and `sleepybinds.lua` before it changes them, and `monitors.lua` is written
  only while it still holds the text the window read; the countdown's revert writes without another copy. They are written in place
  (Hyprland's file watcher needs a plain modification), from values the shell formatted or escaped itself (`\`, `"`, newline, carriage return and
  every other control character in Lua strings, one escaper for every Lua writer and Hyprland dispatch; numbers
  through `toFixed`, clamped).
- The main `hyprland.lua`, only through the Config tab's "Set up", after a question that shows the exact line.
  `scripts/hyprconf.py add-require` adds one `require` or `source` line after the last existing one (in Lua
  between two statements and before the file's `return`), keeps a dated backup, writes atomically, is
  idempotent, refuses a file it cannot read, write or parse or where no place for the line is certain, and puts the
  file back if the config does not load afterwards. For the keybind overlay, `hyprconf.py add-keyreport` adds the
  one line that loads `data/keyreport.lua` above the first statement (it must load before the binds), only when
  the line is the one the question showed (its hash), with the same backup, atomic write and checks; a
  `hyprland.conf` is refused.
- `modules/programs.lua`, only after the Apps tab's question shows the exact changed lines; existing entries
  only, a dated backup, an atomic write, and the file is put back when the values do not read back as asked.
- The matugen config, only through the Theme tab's folder-icon "Set up", after a question that shows every
  line it adds; a dated backup is kept, and the script writes nothing if the lines differ from the ones shown.
- The keybinds file, when the Config tab points it at a file Sleepysettings did not create: the Keybinds tab's
  Apply shows every line it would remove and add and asks first; after the yes the file is marked as managed by
  Sleepysettings (a header line), backed up and written, and later Applies write it with a backup. The script
  writes nothing unless the change is the one that was shown.
- A keybind export, to the file the user picks. A file that already exists is replaced only after a question
  that names it, with a dated backup beside it, written atomically.
- `hypridle.conf` from the idle settings (`scripts/idle.py`): the file hypridle reads, found from how it is
  started (the `-c` of the running hypridle, of a launch in `hyprland.lua` or a file it requires, or of
  `hypridle.service`; else `~/.config/hypr/hypridle.conf`), unless the Config tab names another. The shell
  never creates it on its own: when it is missing, Create in Sleepysettings shows the path and the content and
  asks first. The shell's own file starts with `idle.py`'s header line; on a machine with a battery the bar
  rewrites that file in the background at start and on every charger change (the plugged-in or the on-battery
  timers), and only that file. A file the shell did not write is replaced only by the Idle tab's Apply, after it
  asks, with a dated backup beside it (`hypridle.conf.bak-YYYYMMDD-HHMMSS`). The shell never changes how
  hypridle is started. While `sleepysettings.toml` does not parse, nothing is written from it: `idle.py`,
  `theme.py` and `appearance.py` refuse to run on the default values, and the bar and Sleepysettings say why.
- On Apply, the desktop's own settings the user chose: default apps in `mimeapps.list` through `xdg-mime` and
  `xdg-settings` (Apps tab), and the icon theme, interface font and light or dark style through `gsettings`
  (Theme tab). The Apply bar names these before anything is written.
- Theming writes the colour files the user's own matugen config lists as outputs: matugen does this for the
  wallpaper's colours, and for a community theme the shell renders the same templates into the same files. A community theme
  also writes the shell's palette to the file the shell reads (`pathColors`) when no template does; a path other than
  the default only when it is a full path to a palette file or to no file yet.
- Over DDC/CI, only VCP codes on an allow-list (brightness, contrast, colour preset, input source) and only
  values the monitor lists in its capabilities. Factory reset and power mode are refused twice, once when asked
  and once before the write leaves the queue (`services/MonitorQueue.qml`). The udev rule that grants access to the
  display buses is shown for the user to install and never installed by the shell.

## What the installer does

`install.sh` runs as the user, from the clone, and refuses to start as root, outside a Hyprland 0.55+ session
with `hyprland.lua`, or on a system that is not Arch-based. It asks every question first, shows a summary of
everything it will install, create, change and enable, and does nothing before a yes to that summary (`--dry-run`
stops there). The one step before the summary is installing Python 3 when it is missing, after its own question:
the installer's helpers need it.

- **Packages:** `sudo pacman -S --needed` for the repository packages of the parts picked; AUR packages only
  through an AUR helper the user already has, or through paru built from the AUR (`paru-bin`, `makepkg`) after a
  question that says what will be downloaded and built, and a second one (default No) after every file of the
  repository was shown, with control characters and anything beyond ASCII written out. The clone ignores the git
  config and hooks. Which packages are in the repositories is read from
  pacman's local database; the AUR is never queried.
- **One download of its own:** when no font named "IBM 3270" is installed (the clocks' font; no Arch package
  has it under that name), the 3270font project's release archive is fetched over HTTPS from GitHub, used only
  if its SHA-256 is the one fixed in `install.sh`, and only its three font files are copied into
  `~/.local/share/fonts` (an existing file there is left alone). The summary names the download first.
- **System changes, each after its own question (default No; hypridle's starts on Yes, because only it locks
  the screen before sleep):** enabling NetworkManager, bluetooth,
  power-profiles-daemon (system units, through sudo) and hypridle (a user unit); NetworkManager is not offered
  while iwd, systemd-networkd or connman runs, nor power-profiles-daemon while TLP, tuned or auto-cpufreq does.
  The i2c-dev module is loaded at boot only through a new `/etc/modules-load.d/i2c-dev.conf` after a question; an
  existing file there is left alone. The udev rule for the display buses is not installed.
- **Another polkit agent:** when one runs (or is set to start), the installer asks whether the shell's prompt or
  the user's agent answers password prompts, default the user's. Keeping it turns the shell's prompt off in a
  newly copied settings file (Apps tab, "Answer password prompts"); choosing the shell's disables the agent's
  user service. A line in the Hyprland config that starts the agent is named in the report, never edited.
- **New files of its own:** the link `~/.config/quickshell/sleepyshell` to the clone; `sleepysettings.toml` from
  `data/default-settings.toml` when there is no settings file (an old `settings.json` is left for the shell to
  migrate); `~/.config/hypr/modules/sleepyshell.lua` (starts the shell, its window and layer rules, and the
  shell's keys where they are free); `sleepybinds.lua` and `hypridle.conf` when they do not exist; matugen's
  `config.toml` when there is none.
- **Files of the user's, each only after a question that shows the change, with a copy kept first:** an
  existing `~/.config/quickshell/sleepyshell` (moved aside, never deleted); a `sleepyshell.lua` the installer did
  not write (replaced); `hyprland.lua` (one `require` line, through `hyprconf.py add-require`); the matugen config
  (the colours template's lines appended); and the first theme run, which rewrites every file the matugen config
  lists, named in the question. A file that changed between the question and the write is not written. The
  installer's own module is rewritten on a later run when its text changes, with a copy kept.
- **Not changed:** other bars, notification daemons, polkit agents or wallpaper programs the config starts, and
  keys the config already binds; the final report names them instead.
- **The record:** every package installed (explicit or a dependency, repository or AUR), service enabled, link,
  file created, moved or changed, with the copies, goes into `$XDG_STATE_HOME/sleepyshell/install/manifest.tsv`;
  the copies are under `backups/<run>/` beside it, and each run's report is kept there. That folder is for the
  user alone (mode 0700).

## Known limitations

- Same-user processes are trusted: they can call the IPC, connect to the settings socket, and read or write the
  shell's files. The shell is not a sandbox boundary.
- An IPC `toggle` with a name that is not a popup changes nothing; the bar logs one line naming the popups it knows.
- The shell relies on trusted companions: Hyprland, matugen, ImageMagick, awww or swww, and the user's own
  launcher, terminal, file manager, editor and mixer. Their security is out of scope.
- The microphone, camera and screen-share indicator is a convenience, not a control: it reads what each program says
  about its own stream. A recorder that calls its stream "monitor" or "peak detect", sets `stream.monitor` or
  `stream.capture.sink`, or names itself "cava" or like Easy Effects is left out. A real level meter records the
  microphone just as a recorder does, so the two cannot be told apart.
