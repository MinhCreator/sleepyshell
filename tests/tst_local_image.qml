import QtQuick
import QtTest
import "../services/LocalImage.js" as LocalImage

// What a picture named by another program may load, by the place that names it: a Notification's icon and its image, a Tray
// icon, an icon in a Tray menu. "" is never requested. The theme here has one icon, "firefox".
TestCase {
    name: "LocalImage"

    readonly property string theme: "image://icon/firefox"

    function lookup(name) {
        return name === "firefox" ? "image://icon/firefox" : "";
    }

    function test_places_data() {
        const none = { appIcon: "", image: "", tray: "", menu: "" };
        const row = (tag, source, wanted) => ({ tag: tag, source: source, wanted: Object.assign({}, none, wanted) });
        const all = url => ({ image: url, tray: url, menu: url });
        return [
            row("nothing", "", {}),
            row("undefined", undefined, {}),
            // what an app itself sends
            row("a theme icon", "firefox", { appIcon: theme }),
            row("a name the theme lacks", "no-such-icon", {}),
            row("a path", "/a/b #1.png", { appIcon: "file:///a/b%20%231.png" }),
            // what Quickshell makes of it
            row("a theme icon's URL", "image://icon/firefox", all(theme)),
            row("the URL of a name the theme lacks", "image://icon/no-such-icon", {}),
            row("an empty name", "image://icon/", {}),
            row("a path as an icon", "image://icon//a/b?.png", { image: "file:///a/b%3F.png", tray: "file:///a/b%3F.png" }),
            row("a file URL as an icon", "image://icon/file:///a.png", { image: "file:///a.png", tray: "file:///a.png" }),
            row("image data of a Notification", "image://qsimage/1/2", all("image://qsimage/1/2")),
            row("image data of the Tray", "image://qspixmap/1/2", all("image://qspixmap/1/2")),
            row("a file URL", "file:///a.png", Object.assign({ appIcon: "file:///a.png" }, all("file:///a.png"))),
            row("a short file URL", "file:/a.png", { appIcon: "file:///a.png", image: "file:///a.png" }),
            row("a file URL with this host", "file://localhost/a.png", { appIcon: "file:///a.png", image: "file:///a.png" }),
            // an app's own icon folder: only the Tray
            row("the app's folder", "image://icon/app?path=/opt/app/icons/", { tray: "file:///opt/app/icons/app" }),
            row("the theme before the app's folder", "image://icon/firefox?path=/opt/app", { tray: theme }),
            row("a name that leaves the folder", "image://icon/../../etc/app?path=/opt/app", { tray: "file:///opt/app/app" }),
            row("a folder that is no full path", "image://icon/app?path=icons", {}),
            row("a folder on another host", "image://icon/app?path=//host/icons", {}),
            row("a folder on the web", "image://icon/app?path=https://a.example", {}),
            row("no folder", "image://icon/app?path=", {}),
            row("a folder behind image data", "image://qspixmap/1?path=/opt/app", { image: "image://qspixmap/1?path=/opt/app", menu: "image://qspixmap/1?path=/opt/app" }),
            // the test would run for minutes when the pattern saw all of it
            row("a folder of a million slashes", "image://icon/app?path=" + "/".repeat(1000000) + "x", {}),
            // hostile
            row("a web address", "https://a.example/a.png", {}),
            row("a web address as an icon", "image://icon/https://a.example/a.png", {}),
            row("a file on another host", "file://host/a.png", {}),
            row("a file on another host, by path", "//host/a.png", {}),
            row("the same as an icon", "image://icon///host/a.png", {}),
            row("the same as a file URL", "file:////host/a.png", {}),
            row("a way out of the theme", "../../../a", {}),
            row("the same as a URL", "image://icon/../../../a", {}),
            row("a fallback icon", "image://icon/x?fallback=firefox", {}),
            row("another provider", "image://other/a", {}),
            row("data in the URL", "data:image/svg+xml,<svg/>", {}),
            row("a resource", "qrc:/a.png", {}),
            row("capitals", "FILE:///a.png", {})
        ];
    }

    function test_places(row) {
        for (const place of ["appIcon", "image", "tray", "menu"])
            compare(LocalImage.local(row.source, place, lookup), row.wanted[place], place);
    }
}
