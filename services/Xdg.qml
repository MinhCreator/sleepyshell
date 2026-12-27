pragma Singleton
import QtQuick
import Quickshell

// The XDG base folders: $XDG_CONFIG_HOME, $XDG_DATA_HOME, $XDG_STATE_HOME and $XDG_CACHE_HOME when they hold an
// absolute path, else ~/.config, ~/.local/share, ~/.local/state and ~/.cache. The XDG Base Directory spec counts a
// relative value as invalid and to be ignored, like an empty one. scripts/xdgdirs.py is the same rule for the scripts,
// so a file the shell reads is the one a script writes.
Singleton {
    id: root

    readonly property string configHome: root.base("XDG_CONFIG_HOME", "/.config")
    readonly property string dataHome: root.base("XDG_DATA_HOME", "/.local/share")
    readonly property string stateHome: root.base("XDG_STATE_HOME", "/.local/state")
    readonly property string cacheHome: root.base("XDG_CACHE_HOME", "/.cache")

    function base(name, fallback) {
        const v = String(Quickshell.env(name) ?? "");
        return v.startsWith("/") ? (v.replace(/\/+$/, "") || "/") : Quickshell.env("HOME") + fallback;
    }
}
