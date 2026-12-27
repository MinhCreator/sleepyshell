"""The XDG base folders and the shell's own folder, for the other scripts (imported, never run). Python standard library only.

config_home(), data_home(), state_home(), cache_home(): $XDG_CONFIG_HOME, $XDG_DATA_HOME, $XDG_STATE_HOME and
$XDG_CACHE_HOME when they hold an absolute path, else ~/.config, ~/.local/share, ~/.local/state and ~/.cache (~ is
$HOME). The XDG Base Directory spec counts a relative value as invalid and to be ignored, like an empty one; used as
it is, it would make the path depend on the folder the script was started in. services/Xdg.qml is the same rule for
the QML side.

shell_dir(script): the shell's folder, for paths written into files that outlive the run (hypridle.conf,
hyprland.lua, the matugen config, a .desktop file). The installer links $XDG_CONFIG_HOME/quickshell/sleepyshell to
the clone, so a path through that link stays right when the clone moves and the link follows it, while the clone's
own path would not. It is, in order: the folder the script was started from, when it lies under
$XDG_CONFIG_HOME/quickshell and leads to the same place; an entry of $XDG_CONFIG_HOME/quickshell that leads to the
same folder (sleepyshell first); else the folder itself, links resolved.
"""
import os
from pathlib import Path


def base(name, fallback):
    v = os.environ.get(name) or ""
    return Path(v) if os.path.isabs(v) else Path.home() / fallback


def config_home():
    return base("XDG_CONFIG_HOME", ".config")


def data_home():
    return base("XDG_DATA_HOME", ".local/share")


def state_home():
    return base("XDG_STATE_HOME", ".local/state")


def cache_home():
    return base("XDG_CACHE_HOME", ".cache")


def shell_dir(script):
    """The shell folder of a script in its scripts/ folder, spelt through the config folder's link when there is one."""
    real = str(Path(script).resolve().parent.parent)
    qs = Path(os.path.normpath(config_home() / "quickshell"))
    started = Path(os.path.abspath(script)).parent.parent
    found = [started] if qs in started.parents else []
    try:
        found += sorted(qs.iterdir(), key=lambda p: (p.name != "sleepyshell", p.name))
    except OSError:
        pass
    for p in found:
        if os.path.realpath(p) == real:
            return p
    return Path(real)
