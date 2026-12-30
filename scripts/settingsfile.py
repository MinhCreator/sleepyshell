"""sleepysettings.toml for the other scripts and the Installer: the values the Shell uses. Python standard library only.

read(path): every setting of DEFAULTS, as services/Settings.qml reads it (loadText, coerce and clamp). A key counts in
whatever section it sits except [palette], the first one wins; a value of the wrong kind or a missing key is the default; a number stays
within LIMITS. Keys these scripts do not use are in there as the file has them. While sleepysettings.toml does not
exist, the Shell's old settings.json beside it is read. No file at all: the defaults.
SettingsBroken: the file exists but does not parse or cannot be read, so the defaults would be used in its place.

  settingsfile.py FILE   print those values as JSON (tests/settings_readers.py holds them against the Shell's)
"""
import json
import re
import sys
import tomllib
from pathlib import Path

# the settings the scripts use, as in the schema of services/Settings.qml
DEFAULTS = {
    "idleDim": True, "idleDimMin": 5,
    "idleLock": True, "idleLockMin": 10,
    "idleSuspend": False, "idleSuspendMin": 30,
    "lockBeforeSleep": True,
    "idleBatDim": True, "idleBatDimMin": 2,
    "idleBatLock": True, "idleBatLockMin": 5,
    "idleBatSuspend": True, "idleBatSuspendMin": 15,
    "themeScheme": "scheme-vibrant", "themeMode": "dark", "themeContrast": 0, "themeCoolHues": True,
    "themePreset": "", "wallpaperDir": "~/Pictures/Wallpapers", "wallpaperOrder": "random",
    "iconTheme": "", "gtkFont": "", "gtkFontSize": 11, "folderColours": False,
    "mainMonitor": "",
    "pathHypridle": "",
    "pathColors": "~/.local/state/quickshell/colors.json",
    "pathCustombinds": "~/.config/hypr/modules/sleepybinds.lua",
}
# (min, max) of the whole numbers: a hand-edited 0 or 0.5 minutes never writes timeout = 0
LIMITS = {
    "idleDimMin": (1, 60), "idleLockMin": (1, 120), "idleSuspendMin": (5, 240),
    "idleBatDimMin": (1, 60), "idleBatLockMin": (1, 120), "idleBatSuspendMin": (5, 240),
    "gtkFontSize": (8, 24),
}
# a number in quotes, as JavaScript reads it (float() also takes 1_0 and the digits of other scripts)
NUMBER = re.compile(r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


class SettingsBroken(Exception):
    """The settings file exists but does not parse: a run would use the defaults, so nothing is written."""


def found(path):
    """Every key of the file as one flat dict."""
    path = Path(path)
    if path.suffix == ".toml" and not path.exists():
        path = path.with_name("settings.json")
    try:
        # a byte order mark is skipped and a damaged character replaced, as the Shell does
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        data = json.loads(text) if path.suffix == ".json" else tomllib.loads(text)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, RecursionError) as exc:
        raise SettingsBroken(str(exc)) from None
    if path.suffix == ".json":
        return data if isinstance(data, dict) else {}
    flat = {k: v for k, v in data.items() if not isinstance(v, dict)}
    for name, section in data.items():
        # [palette] holds the theme's colours, not settings
        if isinstance(section, dict) and name != "palette":
            for k, v in section.items():
                flat.setdefault(k, v)
    return flat


def value(key, v):
    """v in the kind the default of `key` has, else that default."""
    default = DEFAULTS[key]
    if isinstance(default, bool):
        return v if isinstance(v, bool) else {"true": True, "false": False}.get(v if isinstance(v, str) else "", default)
    if isinstance(default, str):
        if isinstance(v, bool):
            return "true" if v else "false"
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        return str(v) if isinstance(v, (str, int, float)) else default
    if isinstance(v, str) and NUMBER.fullmatch(v.strip()):
        v = float(v)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or v in (float("inf"), float("-inf")):
        return default
    if key in LIMITS:
        lo, hi = LIMITS[key]
        return max(lo, min(hi, int(v)))
    return v


def read(path):
    flat = found(path)
    return flat | {k: value(k, flat[k]) if k in flat else default for k, default in DEFAULTS.items()}


if __name__ == "__main__":
    try:
        print(json.dumps(read(sys.argv[1]), default=str))
    except SettingsBroken as exc:
        sys.exit(f"does not parse: {exc}")
