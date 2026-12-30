#!/usr/bin/env -S python3 -I
"""Palette from a wallpaper (matugen), settings from sleepyshell's Theme tab.

  theme.py              a random wallpaper from the folder, and its palette
  theme.py PATH         that wallpaper and its palette
  theme.py --palette    a new palette for the main monitor's wallpaper, which stays
  theme.py --preset FAMILY[:VARIANT]   a fixed palette from ../themes (no matugen, wallpaper untouched)
  theme.py --list-presets              the presets as JSON
  theme.py --preset ... --dry-run      render into a temp dir and print the paths, change nothing
  theme.py --auto                      the automatic wallpaper changer's step: the next wallpaper by the Theme tab's order
                                       (random or by name), never the one on screen; does nothing while the session is locked
  theme.py --write-palette FILE        the palette on stdin (JSON, {"role": "#rrggbb"}) into FILE's [palette] section,
                                       every other byte kept; nothing calls it yet

With a community theme chosen (settings key themePreset, "family:variant"; "" is Sleepytheme) a new
wallpaper only sets the wallpaper and renders the preset again; matugen is not run. `--palette` always
means a new matugen palette (the Theme tab shows its Shuffle button only for Sleepytheme).

Settings come from sleepysettings.toml beside this folder (read by settingsfile.py): wallpaper
folder, matugen scheme, dark/light mode, contrast, and whether the seed colour is pulled into cool
hues. A missing file or key falls back to the defaults. Python only, standard library (so sleepyshell
needs no fish); it runs magick,
matugen and awww (or swww, its old name: whichever is installed).

A preset skips matugen: the script reads matugen's config (templates, [config.custom] and the
"custom" table of its import_json_files), replaces {{colors.<role>.default.hex}} and
{{custom.<key>}} in every template itself and writes each output_path atomically (a link is written through: the
link stays and the file it points to is replaced). The variant defaults to the first one of the Theme tab's
dark/light mode. An unknown placeholder, or an output_path that is a link to a missing file, stops the run before
anything is written. The shell's palette goes to the file the shell reads (settings key pathColors), from a built-in list
of roles when no template writes that file. A pathColors other than the default must be a full path to a palette file
or to no file yet, else nothing is written. THEME_SETTINGS (a .toml, or a .json by its suffix) and THEME_MATUGEN_CONFIG point it at other files (tests).
A settings file that exists but does not parse stops every theme run but --list-presets (exit 9, with a notification
saying why): the wallpaper and the colours would otherwise come from the defaults.
"""
import colorsys
import contextlib
import fcntl
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import settingsfile  # noqa: E402
import xdgdirs  # noqa: E402
from settingsfile import SettingsBroken  # noqa: E402

SETTINGS = Path(os.environ.get("THEME_SETTINGS") or Path(__file__).resolve().parent.parent / "sleepysettings.toml")
PRESETS = Path(__file__).resolve().parent.parent / "themes"
# the file matugen itself reads, so a preset renders the same templates a matugen run does
MATUGEN_CONFIG = Path(os.environ.get("THEME_MATUGEN_CONFIG") or xdgdirs.config_home() / "matugen" / "config.toml").expanduser()
LAST = xdgdirs.cache_home() / "theme-last-source"
IMAGES = {".png", ".jpg", ".jpeg", ".webp"}
# a settings file that does not parse: nothing is changed (the defaults would be applied)
EXIT_BROKEN = 9
# the other failures with a known cause; services/ThemeFailure.js says each in plain words
EXIT_NO_PICTURES = 3    # none in the wallpaper folder, nor Hyprland's own
EXIT_NO_WALLPAPER = 4   # --palette with no wallpaper on screen
EXIT_UNREADABLE = 5     # no such picture, or no colours in it
EXIT_ANIMATED = 6       # an animated WebP; this script notifies the user itself
EXIT_MATUGEN = 7
EXIT_TEMPLATES = 10     # a preset met a template or an output file it cannot use
EXIT_NOT_SHOWN = 11     # the colours are made, but the wallpaper program did not take the picture
EXIT_LOCKED = 12        # --auto while the screen is locked: nothing was tried
EXIT_NO_ANSWER = 124    # matugen ran out of time
# seconds the outside programs get, generous for a slow computer: the point is that a hung one does not stay for ever
MAGICK_TIMEOUT = 120
QUERY_TIMEOUT = 15      # awww query
IMG_TIMEOUT = 60        # awww img
MATUGEN_TIMEOUT = 300   # matugen runs the user's post hooks too
# pictures in a row that awww may refuse before the changer's step gives up
SKIP_MAX = 10
# Hyprland's own wallpapers, used when the wallpaper folder has no images;
# installed with Hyprland, so they are there without shipping any here
FALLBACK = Path("/usr/share/hypr")
# the shell's palette file while pathColors is empty (Theme.qml, colorsPath)
COLORS_DEFAULT = settingsfile.DEFAULTS["pathColors"]


def broken_text(why):
    """What a refused run tells the user, in plain words."""
    m = re.search(r"line (\d+)", why)
    at = f" on line {m.group(1)}" if m else ""
    return (f"The wallpaper and theme weren't changed: your settings file has a mistake{at}, and the default settings "
            "would have been used instead. Fix the file, then try again.")


def raw_settings():
    """The settings as one flat dict (appearance.py imports it)."""
    return settingsfile.read(SETTINGS)


def settings():
    d = raw_settings()
    return {
        # "" is Sleepytheme (matugen); "family:variant" is a community theme from ../themes
        "preset": d["themePreset"],
        "order": d["wallpaperOrder"],
        "dir": Path(os.path.expanduser(d["wallpaperDir"])),
        "scheme": d["themeScheme"],
        "mode": d["themeMode"],
        "contrast": d["themeContrast"],
        "cool": d["themeCoolHues"],
        "main": d["mainMonitor"],
        "colors": shell_path(d["pathColors"] or COLORS_DEFAULT),
    }


def shell_path(value):
    """A path of the settings as the shell reads it (Settings.expand): only a leading ~ alone is the home folder."""
    return Path(re.sub(r"^~(?=/|$)", lambda _: str(Path.home()), str(value)))


def wallpaper_daemon():
    """The wallpaper client that is installed: `awww`, or `swww` (its old name; distributions differ), else None."""
    return shutil.which("awww") or shutil.which("swww")


def on_screen(main=""):
    """The image awww shows on the main monitor, or None. The main monitor is the settings key
    mainMonitor when awww lists that output, else the first output; an output showing a plain
    colour counts as empty, and the first output with an image takes over."""
    daemon = wallpaper_daemon()
    if not daemon:
        return None
    try:
        out = subprocess.run([daemon, "query"], capture_output=True, text=True, errors="surrogateescape",
                             timeout=QUERY_TIMEOUT).stdout
    except subprocess.TimeoutExpired:
        print(f"theme: the wallpaper daemon gave no answer in {QUERY_TIMEOUT} s", file=sys.stderr)
        return None
    # one line per output: ": HDMI-A-1: 2560x1440, scale: 1, currently displaying: image: /path"
    outputs = []
    for line in out.splitlines():
        m = re.match(r"\s*:?\s*([^:]+?):\s.*?currently displaying:\s*(.*)$", line)
        if m:
            img = re.match(r"image:\s*(.+)$", m.group(2))
            outputs.append((m.group(1).strip(), img.group(1) if img else None))
    pick = next((o for o in outputs if main and o[0] == main), None) or (outputs[0] if outputs else None)
    if pick and pick[1]:
        return pick[1]
    return next((img for _, img in outputs if img), None)


def wallpaper_files(folder):
    """The images of the wallpaper folder sorted by name, else Hyprland's own wallpapers. An animated WebP is left out:
    the changer would stop at it."""
    found = [p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in IMAGES
             and not animated_webp(p)] if folder.is_dir() else []
    if not found:
        found = list(FALLBACK.glob("wall*.png"))
    return sorted(found, key=lambda p: (p.name.lower(), str(p)))


def random_wallpaper(folder, avoid=None):
    """A random image of the folder, never the one on screen (`avoid`) unless it is the only one."""
    found = wallpaper_files(folder)
    # links resolved: awww names the picture itself, also when the folder of the settings is a link
    others = [p for p in found if avoid is None or os.path.realpath(p) != os.path.realpath(avoid)]
    pool = others or found
    return str(random.choice(pool)) if pool else None


def next_wallpaper(folder, current):
    """The image after `current` by name (wrapping), the first one when current is not in the folder."""
    found = wallpaper_files(folder)
    if not found:
        return None
    # links resolved, as in random_wallpaper, and each picture once: two names of one picture would keep the order there
    names = list(dict.fromkeys(os.path.realpath(p) for p in found))
    try:
        return names[(names.index(os.path.realpath(current or "")) + 1) % len(names)]
    except ValueError:
        return names[0]


def set_wallpaper(daemon, wall):
    """Has awww show wall: True when it does, False when it refuses the picture, None when it gives no answer."""
    try:
        code = subprocess.run([daemon, "img", wall, "-t", "fade", "--transition-duration", "0.6",
                               "--transition-fps", "60"], timeout=IMG_TIMEOUT).returncode
    except subprocess.TimeoutExpired:
        print(f"theme: the wallpaper was not set: no answer in {IMG_TIMEOUT} s", file=sys.stderr)
        return None
    if code:
        print(f"theme: the wallpaper was not set: {os.path.basename(daemon)} failed ({code}) for {wall}", file=sys.stderr)
    return code == 0


def session_locked():
    """True while this user's lock screen (sleepylock: `qs ... sleepylock.qml`) runs. Looks at the process list itself (no pgrep);
    THEME_PROC points it at another /proc (tests)."""
    root = Path(os.environ.get("THEME_PROC") or "/proc")
    me = str(os.getpid())
    try:
        entries = list(root.iterdir())
    except OSError:
        return False
    for e in entries:
        if not e.name.isdigit() or e.name == me:
            continue
        try:
            if e.stat().st_uid != os.getuid():
                continue
            argv = (e / "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        if argv and os.path.basename(argv[0].decode(errors="replace")) == "qs" and any(
                a.decode(errors="replace").endswith("sleepylock.qml") for a in argv[1:]):
            return True
    return False


def image_format(head):
    """The ImageMagick name of the raster format a file's first bytes show, else None."""
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if head.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    return None


def animated_webp(path):
    """True for a WebP with more than one picture in it: awww and ImageMagick unpack them all, gigabytes from a small file.
    Decoders go by the same flag of the first chunk."""
    try:
        with open(path, "rb") as f:
            head = f.read(21)
    except OSError:
        return False
    return image_format(head) == "webp" and head[12:16] == b"VP8X" and len(head) == 21 and bool(head[20] & 2)


def seed_source(wall):
    """One of the wallpaper's 16 main colours, never the previous pick, so a shuffle always
    changes the palette. -resize before -colors: quantising a 4K image took seconds, a 400 px
    copy takes 0.07 s and the histogram is the same in practice.
    ImageMagick picks a decoder by a file's content, whatever its name, so a downloaded "wallpaper" could reach SVG, MSL
    or an outside program: only the formats of image_format are read, with that decoder named. The file goes in on stdin,
    so no character of its name ([, *, %, @) means anything, and the bytes checked are the bytes read. Only the first
    picture of the file is read ([0]): a small animated file can hold thousands, and each costs the full memory."""
    try:
        with open(wall, "rb") as f:
            fmt = image_format(f.read(12))
            if fmt is None:
                print(f"theme: not a PNG, JPEG, WebP or GIF image: {wall}", file=sys.stderr)
                return None
            os.lseek(f.fileno(), 0, os.SEEK_SET)
            # limits against a picture made to exhaust memory or the disk; the time limit is generous for a slow computer
            out = subprocess.run(["magick", "-limit", "width", "32KP", "-limit", "height", "32KP",
                                  "-limit", "memory", "1GiB", "-limit", "map", "2GiB", "-limit", "disk", "2GiB",
                                  f"{fmt}:-[0]", "-resize", "400x400", "-colors", "16", "-depth", "8",
                                  "-format", "%c", "histogram:info:"],
                                 stdin=f, capture_output=True, text=True, errors="replace",
                                 timeout=MAGICK_TIMEOUT).stdout
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"theme: cannot read {wall}: {exc}", file=sys.stderr)
        return None
    colours = re.findall(r"#[0-9A-Fa-f]{6}", out)
    if not colours:
        return None
    try:
        rest = [c for c in colours if c != LAST.read_text().strip()]
    except OSError:
        rest = []
    src = random.choice(rest or colours)
    LAST.parent.mkdir(parents=True, exist_ok=True)
    LAST.write_text(src + "\n")
    return src


def fold_cool(hex_colour):
    """A hue outside 180-300 is folded into that range (blues, cyans, violets)."""
    h = hex_colour.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    hh, ll, ss = colorsys.rgb_to_hls(r, g, b)
    hue = hh * 360
    d = (hue - 300) % 360
    hue = hue if 180 <= hue <= 300 else 180 + (1 - d / 240) * 120
    nr, ng, nb = colorsys.hls_to_rgb(hue / 360, ll, ss)
    return "#%02X%02X%02X" % (round(nr * 255), round(ng * 255), round(nb * 255))


HEX_COLOUR = re.compile(r"#[0-9A-Fa-f]{6}(?:[0-9A-Fa-f]{2})?")


def load_presets():
    """{family: toml dict}, files that do not parse or whose variants are not tables are skipped."""
    found = {}
    for p in sorted(PRESETS.glob("*.toml")):
        try:
            d = tomllib.loads(p.read_text())
            variants = d.get("variants", {})
            if not isinstance(variants, dict) or not all(isinstance(v, dict) for v in variants.values()):
                raise ValueError("variants are not tables")
            found[p.stem] = d
        except (OSError, ValueError):
            print(f"theme: skipping unreadable preset {p.name}", file=sys.stderr)
    return found


def list_presets():
    keys = ("surface", "surface_container", "on_surface", "primary", "on_primary", "secondary", "tertiary", "error")
    out = []
    for fam, d in load_presets().items():
        out.append({
            # str: TOML also has dates, which JSON does not
            "id": fam, "name": str(d.get("name", fam)), "source": str(d.get("source", "")),
            "license": str(d.get("license", "")),
            "variants": [{"id": vk, "mode": str(v.get("mode", "dark")), "colors": {k: str(v.get(k, "")) for k in keys}}
                         for vk, v in d.get("variants", {}).items()],
        })
    return out


def pick_preset(spec, mode):
    """(family, variant, roles) for 'family' or 'family:variant'. Without a variant the first one
    whose mode matches the Theme tab's mode; none of that mode (Nord, Dracula) falls back to the
    first variant."""
    fam, _, var = spec.strip().lower().partition(":")
    presets = load_presets()
    if fam not in presets:
        raise SystemExit(f"theme: unknown preset '{fam}' (have: {', '.join(presets) or 'none'})")
    variants = presets[fam].get("variants", {})
    if var and var not in variants:
        raise SystemExit(f"theme: preset '{fam}' has no variant '{var}' (have: {', '.join(variants)})")
    if not var:
        var = next((k for k, v in variants.items() if v.get("mode") == mode), None)
        if not var:
            var = next(iter(variants), None)
            print(f"theme: {fam} has no {mode} variant, using {var}", file=sys.stderr)
        if not var:
            raise SystemExit(f"theme: preset '{fam}' has no variants")
    roles = {k: v for k, v in variants[var].items() if k not in ("mode", "derived")}
    # the values are pasted into the files the templates name, Lua among them: a theme gives colours and nothing else
    for k, v in roles.items():
        if not (isinstance(v, str) and HEX_COLOUR.fullmatch(v)):
            raise SystemExit(f"theme: preset '{fam}': '{k}' is not a colour like \"#1a2b3c\", so nothing was written")
    return fam, var, roles


# The colour roles the shell's palette file (colors.json) carries, listed once here; the template
# templates/quickshell/colors.json has the same names, and Theme.qml's defaultColours reads a part of them
# (keep the three in step). corner_radius is the one optional extra.
PALETTE_ROLES = (
    "surface", "surface_container", "surface_container_high", "surface_container_highest",
    "on_surface", "on_surface_variant", "outline", "outline_variant",
    "primary", "on_primary", "primary_container", "on_primary_container",
    "secondary_container", "on_secondary_container",
    "error", "error_container", "on_error_container",
)
PALETTE_OPTIONAL = ("corner_radius",)

PLACEHOLDER = re.compile(r"\{\{\s*(?:colors\.([A-Za-z0-9_]+)\.default\.hex|custom\.([A-Za-z0-9_]+))\s*\}\}")


def matugen_setup(config_path):
    """(templates, custom): [(name, input Path, output Path)] and the custom values, from
    matugen's config: [config.custom] and the "custom" table of each import_json_files entry
    (relative to the config's folder); [config.custom] wins."""
    try:
        conf = tomllib.loads(config_path.read_text())
    except OSError as e:
        raise SystemExit(f"theme: cannot read matugen config {config_path}: {e}")
    except ValueError as e:
        raise SystemExit(f"theme: bad matugen config {config_path}: {e}")
    custom = {}
    for f in conf.get("config", {}).get("import_json_files", []):
        try:
            data = json.loads((config_path.parent / os.path.expanduser(f)).read_text())
        except (OSError, ValueError) as e:
            raise SystemExit(f"theme: cannot read {f} named in the matugen config: {e}")
        if isinstance(data.get("custom"), dict):
            custom.update(data["custom"])
    custom.update(conf.get("config", {}).get("custom", {}))
    custom = {k: str(v) for k, v in custom.items()}
    templates = []
    for name, t in conf.get("templates", {}).items():
        if "input_path" not in t or "output_path" not in t:
            raise SystemExit(f"theme: template '{name}' needs input_path and output_path")
        templates.append((name, Path(os.path.expanduser(t["input_path"])),
                          Path(os.path.expanduser(t["output_path"]))))
    return templates, custom


def render(text, roles, custom, where):
    """text with every placeholder replaced; (result, [problems])."""
    problems = []

    def sub(m):
        if m.group(1) is not None:
            if m.group(1) in roles:
                return roles[m.group(1)]
            problems.append(f"{where}: no colour '{m.group(1)}' in the preset")
        else:
            if m.group(2) in custom:
                return custom[m.group(2)]
            problems.append(f"{where}: no custom value '{m.group(2)}' in the matugen config")
        return m.group(0)

    out = PLACEHOLDER.sub(sub, text)
    # whatever is still in braces is a form this script does not render (filters, other modes)
    for m in re.finditer(r"\{\{.*?\}\}|\{%.*?%\}|\{\{|\{%", out, re.S):
        problems.append(f"{where}: unsupported placeholder {m.group(0)[:40]!r}")
    return out, problems


def draw_folders(templates, roles, dest):
    """Every folder icon of `templates` in the colours of the palette `roles`, written into `dest`: {name: path}, without
    matugen. All are rendered before the first is written, so a palette that lacks a role writes nothing (ValueError)."""
    jobs, problems = {}, []
    for src in sorted(templates.glob("*.svg")):
        text, errs = render(src.read_text(), roles, {}, src.name)
        jobs[src.stem] = (dest / src.name, text)
        problems += errs
    if problems:
        raise ValueError("; ".join(problems))
    for path, text in jobs.values():
        if not path.is_file() or path.read_text() != text:
            write_atomic(path, text)
    return {name: str(path) for name, (path, _) in jobs.items()}


class LinkNowhere(OSError):
    """A write refused because its path is a link to a file that does not exist."""


def write_target(path):
    """The file an atomic write to path replaces (appearance.py and defaultapps.py write through write_atomic). A link is followed: a
    config kept as a link (into a dotfiles repository, say) stays a link and the file it points to gets the text, and
    the temporary file goes beside that file, the only folder where the rename is atomic. A link that leads nowhere
    raises LinkNowhere instead of making its file: where it points may be a repository that is not there."""
    path = Path(path)
    if os.path.islink(path) and not os.path.exists(path):
        raise LinkNowhere(f"{path} is a link to {os.path.realpath(path)}, which does not exist, so it was left alone")
    return Path(os.path.realpath(path))


def write_atomic(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    real = write_target(path)
    try:
        mode = real.stat().st_mode & 0o777
    except OSError:
        mode = 0o644
    fd, tmp = tempfile.mkstemp(dir=real.parent, prefix="." + real.name + ".")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(tmp, mode)
        os.replace(tmp, real)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def palette_or_free(path):
    """True when a palette written to path costs no other content: no file yet, an empty one or a palette."""
    if path.exists() and not path.is_file():
        return False
    try:
        text = path.read_text()
        if not text.strip():
            return True
        data = json.loads(text)
    except FileNotFoundError:
        return True
    except (OSError, ValueError):
        return False
    return isinstance(data, dict) and "surface" in data


def apply_preset(spec, cfg, dry):
    fam, var, roles = pick_preset(spec, cfg["mode"])
    templates, custom = matugen_setup(MATUGEN_CONFIG)
    if not templates:
        print(f"theme: no templates in {MATUGEN_CONFIG}", file=sys.stderr)
        return EXIT_TEMPLATES
    jobs, problems = [], []
    for name, src, dest in templates:
        try:
            text = src.read_text()
        except (OSError, UnicodeDecodeError) as e:
            problems.append(f"{name}: cannot read {src}: {e}")
            continue
        out, errs = render(text, roles, custom, f"{name} ({src})")
        problems += errs
        jobs.append((name, dest, out))
    # the palette file the shell reads is written even when the config has no template for it
    colors_path = cfg["colors"]
    if not any(os.path.realpath(d) == os.path.realpath(colors_path) for _, d, _ in jobs):
        # the settings may name any path: the default is the shell's own file, another one must not cost other content
        if colors_path != shell_path(COLORS_DEFAULT):
            if not colors_path.is_absolute():
                problems.append(f"pathColors: {colors_path} is not a full path")
            elif not palette_or_free(colors_path):
                problems.append(f"pathColors: {colors_path} is not a palette file, so it was left alone")
        body = {k: roles[k] for k in PALETTE_ROLES if k in roles}
        for k in PALETTE_OPTIONAL:
            if k in custom:
                body[k] = custom[k]
        jobs.append(("quickshell", colors_path, json.dumps(body, indent=2) + "\n"))
    # a link that leads nowhere stops the run before any file is written, not halfway through
    for name, dest, _ in jobs:
        try:
            write_target(dest)
        except LinkNowhere as exc:
            problems.append(f"{name}: {exc}")
    if problems:
        print("theme: nothing written:", file=sys.stderr)
        for p in problems:
            print("  " + p, file=sys.stderr)
        return EXIT_TEMPLATES
    print(f"preset: {fam}:{var} ({len(roles)} colours, {len(templates)} templates)")
    if dry:
        tmp = Path(tempfile.mkdtemp(prefix="theme-dry-"))
        for i, (name, dest, out) in enumerate(jobs):
            # a template's name may hold "/" or "..": numbered, and without "/", its folder stays inside tmp
            p = tmp / f"{i}-{name.replace('/', '-')}" / dest.name
            write_atomic(p, out)
            print(f"{name}\t{p}\t{dest}")
        return 0
    for name, dest, out in jobs:
        write_atomic(dest, out)
        print(f"wrote {dest}")
    return 0


# the line above a [palette] section the writer adds
PALETTE_NOTE = "# The theme's colours, written by sleepyshell: the next theme run replaces edits made by hand"


def with_palette(text, palette):
    """text with `palette` ({role: "#rrggbb"}) as its [palette] section, every other byte as it was. A `[` at the start of
    a line is always a header, as in Settings.paletteText. The section ends with its last colour: comments below that stay.
    The header line and the comment above it stay, so the note is never doubled."""
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = re.split(r"(?<=\n)", text)
    body = "".join(f'{role} = "{colour}"{nl}' for role, colour in palette.items())
    header = next((i for i, l in enumerate(lines) if re.match(r"\ufeff?\s*\[\s*palette\s*\]", l)), None)
    if header is None:
        if text and not text.endswith("\n"):
            text += nl
        return f"{text}{nl if text else ''}{PALETTE_NOTE}{nl}[palette]{nl}{body}"
    if not lines[header].endswith("\n"):
        lines[header] += nl
    end = next((i for i in range(header + 1, len(lines)) if re.match(r"\s*\[", lines[i])), None)
    end = len(lines) if end is None else end
    while end > header + 1 and re.match(r"\s*(#|$)", lines[end - 1]):
        end -= 1
    return "".join(lines[:header + 1]) + body + "".join(lines[end:])


def write_palette(path):
    """--write-palette: the palette on stdin into the [palette] section of this settings file. A file that is not there is
    not made: an old settings.json beside it would no longer be read."""
    def refuse(why):
        print(f"theme: palette not written: {why}", file=sys.stderr)
        return 1

    try:
        palette = json.loads(sys.stdin.buffer.read())
    except (ValueError, RecursionError):
        return refuse("the colours are not JSON")
    if not isinstance(palette, dict) or not palette:
        return refuse('the colours are not a list of roles like {"surface": "#1a2b3c"}')
    for role, colour in palette.items():
        if not re.fullmatch(r"[A-Za-z0-9_]+", role):
            return refuse(f"{role!r} is not a role name")
        if not (isinstance(colour, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", colour)):
            return refuse(f"'{role}' is not a colour like \"#1a2b3c\"")
    path = Path(path)
    try:
        # bytes, so that line ends and a byte order mark stay as they are
        text = path.read_bytes().decode()
        before = tomllib.loads(text.removeprefix("\ufeff"))
    except OSError as exc:
        return refuse(f"{path} cannot be read ({exc.strerror})")
    except (ValueError, RecursionError):
        return refuse(f"{path} does not parse")
    new = with_palette(text, palette)
    # the lines were found by their look: read the result and hold it against the file
    try:
        after = tomllib.loads(new.removeprefix("\ufeff"))
    except (ValueError, RecursionError):
        after = {}
    before.pop("palette", None)
    if after.pop("palette", None) != palette or after != before:
        return refuse(f"{path} would change outside [palette], or [palette] would not hold just these colours")
    try:
        write_atomic(path, new)
    except OSError as exc:
        return refuse(f"{path} cannot be written ({exc.strerror or exc})")
    return 0


def notify(title, text):
    if shutil.which("notify-send"):
        subprocess.run(["notify-send", "-a", "Sleepy Shell", title, text],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10, check=False)


def main(argv):
    if argv and argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    if len(argv) == 2 and argv[0] == "--write-palette":
        return write_palette(argv[1])
    if "--list-presets" in argv:
        print(json.dumps(list_presets(), indent=2, ensure_ascii=False))
        return 0
    try:
        return run(argv)
    except SettingsBroken as exc:
        # the bar and the settings window check the file first, so this run was started some other way (a keybind):
        # a notification says why nothing changed
        print(f"theme: {SETTINGS} does not parse ({exc}); nothing changed", file=sys.stderr)
        notify("Your settings file has a mistake", broken_text(str(exc)))
        return EXIT_BROKEN


@contextlib.contextmanager
def one_at_a_time():
    """Wait for the theme run before this one, so that the newest one writes last. The runtime folder is the user's own;
    without it the run goes on unguarded, as wrong colours are the worst that can come of it."""
    folder = os.environ.get("XDG_RUNTIME_DIR") or ""
    try:
        lock = open(os.path.join(folder, "sleepyshell-theme.lock"), "w") if os.path.isabs(folder) else None
    except OSError as exc:
        print(f"theme: no lock ({exc}); running without it", file=sys.stderr)
        lock = None
    with lock or contextlib.nullcontext():
        if lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def run(argv):
    dry = "--dry-run" in argv
    argv = [a for a in argv if a != "--dry-run"]
    preset = None
    if any(a == "--preset" or a.startswith("--preset=") for a in argv):
        if len(argv) == 2 and argv[0] == "--preset":
            preset = argv[1]
        elif len(argv) == 1 and argv[0].startswith("--preset="):
            preset = argv[0].split("=", 1)[1]
        else:
            print("theme: --preset FAMILY[:VARIANT] takes no other argument but --dry-run", file=sys.stderr)
            return 2
        if dry:
            return apply_preset(preset, settings(), True)
        before = settings()["preset"]
        with one_at_a_time():
            cfg = settings()
            # another theme was saved while this run waited: that one counts. Sleepytheme ("") needs a wallpaper, so
            # its own run makes it
            if cfg["preset"] != before:
                preset = cfg["preset"]
                if not preset:
                    print("theme: Sleepytheme was chosen meanwhile, nothing written")
                    return 0
            return apply_preset(preset, cfg, False)
    if dry:
        print("theme: --dry-run only goes with --preset", file=sys.stderr)
        return 2
    with one_at_a_time():
        return run_wallpaper(argv)


def run_wallpaper(argv):
    """Everything but a preset. The settings are read here, with the lock held: they may have changed during the wait."""
    cfg = settings()
    auto = bool(argv) and argv[0] == "--auto"
    keep = bool(argv) and argv[0] == "--palette"
    if auto:
        # the changer's step: never while locked (the screen is not seen, and the lock may hold the display)
        if session_locked():
            print("theme: locked, wallpaper not changed")
            return EXIT_LOCKED
        folder = cfg["dir"]
        now = on_screen(cfg["main"])
        wall = next_wallpaper(folder, now) if cfg["order"] == "name" else random_wallpaper(folder, now)
        if not wall:
            print(f"theme: no images in {folder}", file=sys.stderr)
            return EXIT_NO_PICTURES
    else:
        wall = on_screen(cfg["main"]) if keep else (argv[0] if argv else None)
    # absolute, so a file name starting with "-" never reaches magick or awww as an option
    wall = os.path.abspath(os.path.expanduser(wall)) if wall else None
    # --palette is for the wallpaper on screen; a random one would not match it
    if keep and not wall:
        print("theme: no wallpaper on screen", file=sys.stderr)
        return EXIT_NO_WALLPAPER
    if not wall:
        wall = random_wallpaper(cfg["dir"], on_screen(cfg["main"]))
    if not wall:
        print(f"theme: no images in {cfg['dir']}", file=sys.stderr)
        return EXIT_NO_PICTURES
    # checked before anything runs: a wrong path must not blank the wallpaper first
    if not os.path.isfile(wall):
        print(f"theme: no such file: {wall}", file=sys.stderr)
        return EXIT_UNREADABLE

    if animated_webp(wall):
        print(f"theme: an animated WebP cannot be the wallpaper: {wall}", file=sys.stderr)
        notify("The wallpaper wasn't changed", "An animated WebP can't be the wallpaper. Pick a still picture.")
        return EXIT_ANIMATED

    # wallpaper first, so the screen changes at once; the palette follows a moment later
    # (awww-daemon runs from autostart; the wallpaper picker and SUPER+SHIFT+W call this script)
    daemon = wallpaper_daemon()
    shown = 0
    if not keep and daemon:
        done = set_wallpaper(daemon, wall)
        if auto and cfg["order"] == "name" and now:
            # a picture awww refuses would be the next one again at every step, so the ones after it get their turn
            for _ in range(SKIP_MAX):
                if done is not False:
                    break
                wall = next_wallpaper(folder, wall)
                done = set_wallpaper(daemon, wall)
        # the colours do not need the daemon: they follow also when it failed, and the exit code tells
        shown = 0 if done else EXIT_NOT_SHOWN

    # a community theme keeps its colours when the wallpaper changes: render it again (the templates may
    # have changed) and leave matugen alone; --palette is the way back to matugen's colours
    if cfg["preset"] and not keep:
        print(f"wallpaper: {wall}")
        return apply_preset(cfg["preset"], cfg, False) or shown

    src = seed_source(wall)
    if not src:
        print(f"theme: no colours read from {wall}", file=sys.stderr)
        return EXIT_UNREADABLE
    seed = fold_cool(src) if cfg["cool"] else src.upper()

    print(f"wallpaper: {wall}")
    print(f"source: {src} -> seed: {seed} ({cfg['scheme']}, {cfg['mode']}, contrast {cfg['contrast']})")
    try:
        done = subprocess.run(["matugen", "--type", cfg["scheme"], "--mode", cfg["mode"],
                               f"--contrast={cfg['contrast']}", "color", "hex", seed], timeout=MATUGEN_TIMEOUT)
    except subprocess.TimeoutExpired:
        print(f"theme: matugen did not finish in {MATUGEN_TIMEOUT} s", file=sys.stderr)
        return EXIT_NO_ANSWER
    return EXIT_MATUGEN if done.returncode else shown


if __name__ == "__main__":
    # a file name that is not UTF-8 is printed with "?" instead of ending the run
    sys.stdout.reconfigure(errors="replace")
    sys.exit(main(sys.argv[1:]))
