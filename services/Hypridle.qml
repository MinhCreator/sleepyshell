pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import qs

// The one conversation with scripts/idle.py that writes hypridle.conf, for Sleepysettings only: the Idle tab's Apply and
// Create (FileChecks). Both show the new content and ask before a file appears or someone else's is replaced, confirm the
// exact path and the file it leads to, and say in plain words why nothing was written.
Singleton {
    id: root

    // the window shows the question with `lines` under it, and calls `confirmed` on yes
    signal asked(string title, string body, string lines, string button, var confirmed)
    // Apply is writing, or waits for the answer to its question
    signal applyBusy(bool busy)
    // Apply is over; `error` says why nothing was written, "" when it was
    signal applied(string error)
    // why the last Create made no file, "" for none; the window shows it, as the notice with the button may be gone
    property string createError: ""

    // what is being asked about or prepared: { create, source, path, target }
    property var job: null
    property bool creating: false
    readonly property var script: ["python3", "-I", Quickshell.shellPath("scripts/idle.py")]

    // read once per conversation, so what is written is what the question showed
    function powerSource() {
        return Battery.onBattery ? "--battery" : "--ac"; // qmllint disable missing-property
    }

    // a function, not a property: a binding still reads false right after a start, and a second one would get in
    function busy() {
        return owner.running || printer.running || writer.running;
    }

    function apply(source) {
        if (root.busy()) {
            root.applied("Another change to hypridle.conf is still running. Apply again.");
            return;
        }
        root.createError = "";
        root.job = { create: false, source: source };
        owner.running = true;
    }

    function create() {
        if (root.busy())
            return;
        root.createError = "";
        root.job = { create: true, source: root.powerSource() };
        root.fetch();
    }

    function fetch() {
        printer.command = root.script.concat("--print", root.job.source);
        printer.running = true;
    }

    // whose file is it: the shell's own is written without a question
    function owned(info) {
        if (info.owned) {
            root.write([]);
            return;
        }
        root.job.path = info.path;
        root.job.target = info.target ?? "";
        // Cancel runs nothing, so Apply is not busy while it asks
        root.applyBusy(false);
        root.fetch();
    }

    function ask(content, code) {
        const job = root.job;
        // no content to show: no question, so nothing appears or is replaced unseen
        if (content === "") {
            const error = code === 9 ? root.failure(code, job.create) : "The new hypridle.conf couldn't be prepared, so nothing was " + (job.create ? "created." : "replaced.");
            if (job.create)
                root.createError = error;
            else
                root.applied(error);
            return;
        }
        let title, body, button;
        if (job.create) {
            job.path = FileChecks.idlePath; // qmllint disable missing-property
            // the file the path leads to, when idle.py --find looked at this same path
            job.target = FileChecks.idleFound && FileChecks.idleFound.path === Settings.expand(job.path) ? FileChecks.idleFound.target : ""; // qmllint disable missing-property
            title = "Create " + Settings.tilde(job.path) + "?"; // qmllint disable missing-property
            body = "hypridle reads this file. It gets the idle timers set in the Idle tab, as below; nothing else is changed. Edit the timers in the Idle tab afterwards.";
            button = "Create";
        } else {
            const name = String(job.path).split("/").pop();
            title = "Replace " + name + "?";
            body = "Sleepy Shell did not write " + Settings.tilde(job.path) + ", so it may hold your own idle setup. Apply replaces all of it with the lines below; a backup is kept beside it (" + name + ".bak-<date-time>). Cancel keeps your settings saved and leaves the file as it is."; // qmllint disable missing-property
            button = "Replace";
        }
        root.asked(title, body, content, button, () => root.confirmed(job));
    }

    // a confirmation counts once, and only for the question it answers: idle.py writes nothing if the file is another by then
    function confirmed(job) {
        if (root.job !== job)
            return;
        const args = job.create ? ["--expect", job.path].concat(job.target !== "" ? ["--expect-target", job.target] : [])
                                : ["--replace", "--expect", job.path, "--expect-target", job.target];
        root.write(args);
    }

    function write(args) {
        const job = root.job;
        root.job = null;
        root.creating = job.create;
        writer.command = root.script.concat(job.create ? ["--create", job.source] : [job.source], args);
        if (!job.create)
            root.applyBusy(true);
        writer.running = true;
    }

    // idle.py's exit codes, in words; 3 and 4 answer only an Apply, 5 only a Create
    function failure(code, create) {
        const again = create ? "Create it again." : "Apply again.";
        switch (code) {
        case 3:
            return "hypridle.conf wasn't changed: Sleepy Shell didn't write it. Apply again to be asked about replacing it.";
        case 4:
            return "hypridle.conf isn't set up yet: Create it in Config.";
        case 5:
            return "Nothing was written: the file exists already.";
        case 6:
            return "Nothing was written: the file to write changed after you confirmed. " + again;
        case 7:
            return "Nothing was written: the file is in a place Sleepy Shell doesn't write to (outside your home folder, or in a folder others can write).";
        case 8:
            return "Nothing was written: the lock that keeps two writes apart couldn't be used.";
        case 9:
            return "hypridle.conf wasn't " + (create ? "created" : "changed") + ": your settings file has a mistake. Fix the file, then " + (create ? "create it again." : "Apply again.");
        case 10:
            return "hypridle.conf is written, but hypridle didn't restart, so it may still use the old timers or not run. Restart it: systemctl --user restart hypridle.service";
        }
        return "Writing hypridle.conf failed (exit " + code + ").";
    }

    Process {
        id: owner
        command: root.script.concat("--owned")
        stdout: StdioCollector {
            onStreamFinished: {
                let info = null;
                try {
                    info = JSON.parse(text);
                } catch (e) {
                    // no answer: treat the file as the user's, so nothing is replaced without a question
                    info = { path: FileChecks.idlePath, target: "", owned: false }; // qmllint disable missing-property
                }
                root.owned(info);
            }
        }
    }

    Process {
        id: printer
        property var content: null
        property int code: -1
        // the text and the exit code come in either order
        function ended() {
            if (printer.content !== null && printer.code >= 0)
                root.ask(printer.content, printer.code);
        }
        onStarted: {
            printer.content = null;
            printer.code = -1;
        }
        stdout: StdioCollector {
            onStreamFinished: {
                printer.content = text.trim();
                printer.ended();
            }
        }
        onExited: code => {
            printer.code = code;
            printer.ended();
        }
    }

    Process {
        id: writer
        onExited: code => {
            const error = code === 0 ? "" : root.failure(code, root.creating);
            if (root.creating)
                root.createError = error;
            else
                root.applied(error);
            // a new or replaced file is the shell's now: the notices follow
            FileChecks.written(); // qmllint disable missing-property
        }
    }
}
