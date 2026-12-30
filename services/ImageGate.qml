pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "LocalImage.js" as LocalImage

// The only way a picture another program named (a notification's image or icon, a tray icon) reaches an Image:
// LocalImage.js says which local source it may be, and for a file scripts/imagegate.py looks at it off the UI thread and
// answers with a private copy, or with nothing. See the script for why. One helper process answers for as long as the shell runs, so
// an answer takes milliseconds.
Singleton {
    id: root

    // by the URL asked for: the copy's URL, or "" for one that must not be loaded
    property var answers: ({})
    // asked and not answered yet. Not watched: written while a binding reads url()
    readonly property var waiting: new Set()

    // What another program named, as a local source, else "": see LocalImage.local for the places
    function local(source, place) {
        return LocalImage.local(source, place, name => Quickshell.iconPath(name, true));
    }

    // The same, checked: what an Image may load, "" for nothing, null while a file is checked
    function safe(source, place) {
        return root.url(root.local(source, place));
    }

    // What an Image may load for this local source: a file:// URL becomes its copy, "" when refused, null until the
    // answer is in (show nothing then, not a stand-in). Sources that are no file (the icon theme, image data
    // held in memory) pass as they are. Used in bindings: they run again when the answer arrives.
    function url(source) {
        const s = String(source ?? "");
        if (!s.startsWith("file:"))
            return LocalImage.only(s);
        // longer than any path (PATH_MAX, each byte written as %XX): not worth keeping or asking about
        if (s.length > 12300)
            return "";
        const known = root.answers[s];
        if (known !== undefined)
            return known;
        root.ask(s);
        return null;
    }

    // look again: the file behind a URL already answered may have new content
    function refresh(source) {
        const s = String(source ?? "");
        if (s.startsWith("file:") && root.answers[s] !== undefined)
            root.ask(s);
    }

    function ask(s) {
        if (root.waiting.has(s))
            return;
        root.waiting.add(s);
        if (!gate.running)
            gate.running = true;
        else
            gate.write(JSON.stringify(s) + "\n");
    }

    function answer(line) {
        const [source, path] = JSON.parse(line);
        root.waiting.delete(source);
        // a sender can name a new path every time: start over rather than grow. What is still shown is asked again
        const kept = Object.keys(root.answers).length < 500 ? root.answers : {};
        root.answers = Object.assign({}, kept, { [source]: LocalImage.fileUrl(path) });
    }

    Process {
        id: gate
        command: ["python3", "-I", Quickshell.shellPath("scripts/imagegate.py")]
        stdinEnabled: true
        // what was asked before it ran
        onStarted: root.waiting.forEach(s => gate.write(JSON.stringify(s) + "\n"))
        stdout: SplitParser {
            onRead: line => root.answer(line)
        }
        // the next question starts it again
        onExited: root.waiting.clear()
    }
}
