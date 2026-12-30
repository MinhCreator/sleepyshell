.pragma library

// Which Notifications are repeats of each other, for Notifs. No state: Notifs works the groups out of its
// list, which is capped, so nothing here grows.

// The same: from the same program, saying the same. The program is its desktop entry AND its app name: a
// sender that fakes only one of them does not join another program's group. Urgent and normal ones stay apart,
// and so do those that show different pictures (two screenshots, or two images sent as data, with one text).
function key(desktopEntry, appName, summary, body, image, urgent) {
    return JSON.stringify([desktopEntry, appName, summary, body, image, urgent].map(v => String(v ?? "")));
}
