#!/usr/bin/env python3
"""A failed update check is never shown as "nothing pending".

Runs the real scripts/checkupdates.sh with fake pacman, paru and fakeroot first on PATH and its own runtime folder, so
nothing reaches the system or the network. Then runs tests/updates_failed.qml headless in a throwaway copy of the shell: the
AUR count of the last good check stays when the AUR is down. Needs sh, flock and qs. Exits 0 when every case passes.

    python3 tests/updates_failed.py
"""
import fcntl
import os
import resource
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import ROOT, Shell, tagged
SCRIPT = ROOT / "scripts" / "checkupdates.sh"

# $MODE_PACMAN / $MODE_PARU: ok, none (exit 1 and no message) or error (exit 1 and "error:", as both programs do).
# The sync fails like pacman does when the copy still has a lock file, and records its options.
FAKES = {
    "pacman": """case $1 in
    -Sy) echo "$*" >>"$LOG"
         for a in "$@"; do [ "$last" = --dbpath ] && db=$a; last=$a; done
         [ ! -e "$db/db.lck" ] || exit 1 ;;
    -Qu) case $MODE_PACMAN in
         ok) echo 'one 1-1 -> 2-1' ;;
         none) exit 1 ;;
         error) [ "$LC_ALL" = C ] && echo 'error: could not read db' >&2 || echo 'Fehler: kaputt' >&2; exit 1 ;;
         esac ;;
    -Si) ;;
esac""",
    "paru": """case $MODE_PARU in
    ok) echo 'two 1-1 -> 2-1' ;;
    none) exit 1 ;;
    error) [ "$LC_ALL" = C ] && echo 'error: error sending request' >&2 || echo 'Fehler: kaputt' >&2; exit 1 ;;
esac""",
    "fakeroot": 'shift\nexec "$@"',
}


def service():
    """What services/Updates.qml shows after a good check and one with the AUR down."""
    with Shell("updates_failed.qml") as shell:
        for name, body in FAKES.items():
            shell.stand_in(name, "#!/bin/sh\n" + body + "\n")
        # the AUR answers once, then it is down
        shell.stand_in("paru", """#!/bin/sh
[ -e "$LOG.paru" ] && { echo 'error: error sending request' >&2; exit 1; }
: >"$LOG.paru"
echo 'two 1-1 -> 2-1'
""")
        # the timeout only fails the test
        out = shell.run(env={"LOG": str(shell.dir / "log"), "MODE_PACMAN": "ok"}, timeout=15,
                        late="UPDATESTEST timed out: no result")
    return tagged(out, "UPDATESTEST")


def main():
    tmp = Path(tempfile.mkdtemp(prefix="updatesfailed-"))
    failures = []
    try:
        (tmp / "bin").mkdir()
        for name, body in FAKES.items():
            (tmp / "bin" / name).write_text("#!/bin/sh\n" + body + "\n")
            (tmp / "bin" / name).chmod(0o755)
        run = tmp / "run"
        run.mkdir(mode=0o700)
        db = run / "sleepyshell-checkupdates"
        log = tmp / "log"

        def check(pacman="ok", paru="ok", runtime=str(run), full=False):
            env = {"PATH": f"{tmp / 'bin'}:{os.environ['PATH']}", "LOG": str(log), "LANG": "de_DE.UTF-8",
                   "TMPDIR": str(tmp), "XDG_RUNTIME_DIR": runtime, "MODE_PACMAN": pacman, "MODE_PARU": paru}
            # full: files can be made and nothing written to them, like in a full folder (Python ignores SIGXFSZ, and
            # restore_signals=False hands that on, so a write fails instead of ending the program)
            limit = (lambda: resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))) if full else None
            done = subprocess.run([str(SCRIPT)], env=env, cwd=tmp, capture_output=True, text=True, timeout=60,
                                  preexec_fn=limit, restore_signals=False)
            return done.returncode, done.stdout

        def expect(what, got, code, out):
            if got != (code, out):
                failures.append(f"{what}: got {got!r}, wanted {(code, out)!r}")

        both = "REPO 1\nAUR 1\nPKG - one 1-1 -> 2-1\nPKG @aur two 1-1 -> 2-1\n"
        expect("updates", check(), 0, both)
        expect("nothing pending", check("none", "none"), 0, "REPO 0\nAUR 0\n")
        expect("pacman -Qu failed", check(pacman="error"), 1, "")
        expect("pacman -Qu failed in a full folder", check(pacman="error", full=True), 1, "")
        expect("paru failed", check(paru="error"), 1, "REPO 1\nPKG - one 1-1 -> 2-1\n")

        if "--disable-sandbox-filesystem" not in log.read_text() or "--disable-sandbox " in log.read_text():
            failures.append("the sync does not use --disable-sandbox-filesystem: " + log.read_text())

        # a lock file left by a killed check goes; a check that runs now keeps it, and no second one starts
        (db / "db.lck").touch()
        expect("left-over db.lck", check(), 0, both)
        (db / "db.lck").touch()
        with open(db / "check.lock", "w") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            syncs = log.read_text()
            expect("another check runs", check(), 1, "")
            if not (db / "db.lck").exists() or log.read_text() != syncs:
                failures.append("a second check touched the copy while the first one held it")

        # a relative XDG_RUNTIME_DIR counts as unset: nothing is made in the working folder
        (tmp / "relative").mkdir()
        expect("relative runtime folder", check(runtime="relative"), 0, both)
        if list((tmp / "relative").iterdir()):
            failures.append("a relative XDG_RUNTIME_DIR was used")

        shown = service()
        if shown != ["UPDATESTEST result 1 1 one,two"]:
            failures.append(f"with the AUR down the service shows {shown!r}, wanted repo 1, the last AUR 1")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for f in failures:
        print("FAIL:", f)
    print("updates_failed:", "failed" if failures else "ok")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
