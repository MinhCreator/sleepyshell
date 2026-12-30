.pragma library

// Which Notifications are repeats of each other, for Notifs. No state: Notifs works the groups out of its
// list, which is capped, so nothing here grows.

// The same: from the same program, saying the same. The program is its desktop entry AND its app name: a
// sender that fakes only one of them does not join another program's group. Urgent and normal ones stay apart,
// and so do those that show different pictures (two screenshots, or two images sent as data, with one text).
function key(desktopEntry, appName, summary, body, image, urgent) {
    return JSON.stringify([desktopEntry, appName, summary, body, image, urgent].map(v => String(v ?? "")));
}

// ---- mute ----
// `mutes` is { program: { name, until } }, replaced whole on every change. Times are in milliseconds.

// a name as it shows: spaces, controls and invisible characters around it are none of it
function shown(s) {
    const blank = "[\\s\\x00-\\x1f\\x7f-\\x9f\\u200b-\\u200f\\u202a-\\u202e\\u2060-\\u2069\\ufeff]+";
    return String(s ?? "").slice(0, 200).replace(new RegExp(blank, "g"), " ").trim();
}

// The program a mute holds for, or "" when the sender does not name itself: notify-send alone is every
// script's name. Both names, as in key(), so faking one of them does not get another program muted.
function program(desktopEntry, appName) {
    const entry = String(desktopEntry ?? "");
    const name = String(appName ?? "");
    const said = shown(name).toLowerCase();
    if (shown(entry) === "" && (said === "" || said === "notify-send"))
        return "";
    return JSON.stringify([entry, name]);
}

function muted(mutes, program, now) {
    return program !== "" && Object.prototype.hasOwnProperty.call(mutes, program) && now < mutes[program].until;
}

function withMute(mutes, program, name, until) {
    return Object.assign({}, mutes, { [program]: { name: name, until: until } });
}

function without(mutes, program) {
    const out = Object.assign({}, mutes);
    delete out[program];
    return out;
}

// the mutes still running: the same object when none has ended
function running(mutes, now) {
    return Object.keys(mutes).reduce((out, p) => now < mutes[p].until ? out : without(out, p), mutes);
}
