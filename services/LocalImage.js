.pragma library

// Image sources built from what other programs send (notification icons and images, tray icons and
// tray menu icons). Quickshell's engine can load http(s) and other network URLs, so a notification
// could otherwise make the shell fetch an address of the sender's choosing (a read receipt, a leaked
// IP address). Only local sources pass: a file, the icon theme and Quickshell's own pixmap providers
// (image data an app sent over D-Bus). Anything else becomes "" and is never requested.
const allowed = ["file:///", "image://icon/", "image://qsimage/", "image://qspixmap/"];

function isLocal(url) {
    const s = String(url ?? "");
    return allowed.some(p => s.startsWith(p));
}

// the source itself when it is local, else ""
function only(url) {
    return isLocal(url) ? String(url) : "";
}

// A file:// URL for an absolute local path, else "". '#' and '?' are encoded too, or QUrl would read
// them as a fragment or query and load the wrong file.
function fileUrl(p) {
    const s = String(p ?? "");
    if (!s.startsWith("/") || s.startsWith("//"))
        return "";
    try {
        return "file://" + encodeURI(s).replace(/#/g, "%23").replace(/\?/g, "%3F");
    } catch (e) {
        return "file://" + s.replace(/#/g, "%23").replace(/\?/g, "%3F");
    }
}

// A file: URL an app sent ("file:///a.png", "file:/a.png", "file://localhost/a.png") as a local
// file:// URL; one that names another host is "".
function fromFileUrl(u) {
    const s = String(u ?? "");
    const rest = s.replace(/^file:(\/\/localhost(?=\/)|\/\/(?=\/))?/, "");
    if (rest === s || !rest.startsWith("/") || rest.startsWith("//"))
        return "";
    return only("file://" + rest);
}

// One icon as an app names it: a theme icon, a path or a file: URL. The theme lookup answers "" for a name it lacks
// (Quickshell draws a magenta checkerboard for one).
function icon(name, lookup) {
    if (name.startsWith("/"))
        return fileUrl(name);
    if (name.startsWith("file:"))
        return fromFileUrl(name);
    // a theme icon's name has no slash: "../.." would walk out of the theme to a file of the sender's
    // choosing, which the lookup itself opens
    if (name === "" || name.includes(":") || name.includes("?") || name.includes("/"))
        return "";
    return lookup(name);
}

// What another program named, as a local source, else "". `place` says who names it, and each may name no more than it
// needs:
//   "appIcon"  a Notification's icon, as the app sent it (icon)
//   "image"    a Notification's image. Quickshell hands it over as image data, a file: URL, or "image://icon/" + whatever
//              the app sent; a path there loads as a file
//   "tray"     a Tray icon: the same, and "image://icon/<name>?path=<folder>" for the app's own icon folder
//   "menu"     an icon in a Tray menu: a theme icon, image data or a file
function local(source, place, lookup) {
    const s = String(source ?? "");
    if (place === "appIcon")
        return icon(s, lookup);
    if (place === "tray" && s.includes("?path="))
        return s.startsWith("image://icon/") ? inFolder(s.slice("image://icon/".length), lookup) : "";
    // only an image comes as the app wrote it ("file:/a.png")
    if (place !== "image" && !isLocal(s))
        return "";
    if (s.startsWith("file:"))
        return fromFileUrl(s);
    if (!s.startsWith("image://icon/"))
        return only(s);
    const name = s.slice("image://icon/".length);
    return place === "menu" && name.includes("/") ? "" : icon(name, lookup);
}

// "<name>?path=<folder>": the theme icon wins, else the file in that folder when the folder is a full path
function inFolder(s, lookup) {
    const [name, path] = s.split("?path=");
    const file = name.slice(name.lastIndexOf("/") + 1);
    // no folder is longer than PATH_MAX, and the pattern takes the square of a long run of slashes
    const usable = path.startsWith("/") && path.length <= 4096;
    return lookup(file) || (usable ? fileUrl(path.replace(/\/+$/, "") + "/" + file) : "");
}
