#!/usr/bin/env python3
"""A failed update check is never shown as "nothing pending".

Runs the real scripts/checkupdates.sh with fake pacman, paru and fakeroot first on PATH and its own runtime folder, so
nothing reaches the system or the network. Then runs tests/updates_failed.qml headless in a throwaway copy of the shell: the
AUR count of the last good check stays when the AUR is down. Needs sh, flock and qs. Exits 0 when every case passes.

    python3 tests/updates_failed.py
"""
import fcntl
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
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


def service(tmp):
    """What services/Updates.qml shows after a good check and one with the AUR down."""
    shell = tmp / "shell"
    for name in ("services", "components", "themes", "scripts"):
        shutil.copytree(ROOT / name, shell / name)
    shutil.copy(ROOT / "Theme.qml", shell / "Theme.qml")
    shutil.copy(ROOT / "tests" / "updates_failed.qml", shell / "shell.qml")
    # the AUR answers once, then it is down
    (tmp / "bin" / "paru").write_text("""#!/bin/sh
[ -e "$LOG.paru" ] && { echo 'error: error sending request' >&2; exit 1; }
: >"$LOG.paru"
echo 'two 1-1 -> 2-1'
""")
    env = {"PATH": f"{tmp / 'bin'}:{os.environ['PATH']}", "LOG": str(tmp / "log"), "MODE_PACMAN": "ok",
           "LANG": "C.UTF-8", "QT_QPA_PLATFORM": "offscreen"}
    for var, name in (("HOME", "home"), ("XDG_RUNTIME_DIR", "qsrun"), ("XDG_CONFIG_HOME", "home/config"),
                      ("XDG_CACHE_HOME", "home/cache"), ("XDG_STATE_HOME", "home/state"),
                      ("XDG_DATA_HOME", "home/data")):
        (tmp / name).mkdir(parents=True, exist_ok=True, mode=0o700)
        env[var] = str(tmp / name)
    try:
        # the timeout only fails the test
        out = subprocess.run(["qs", "--no-color", "-p", str(shell / "shell.qml")], env=env, timeout=15,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b"").decode(errors="replace") + "\nUPDATESTEST timed out: no result\n"
    return [line[line.index("UPDATESTEST"):] for line in out.splitlines() if "UPDATESTEST" in line]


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

        def check(pacman="ok", paru="ok", runtime=str(run)):
            env = {"PATH": f"{tmp / 'bin'}:{os.environ['PATH']}", "LOG": str(log), "LANG": "de_DE.UTF-8",
                   "TMPDIR": str(tmp), "XDG_RUNTIME_DIR": runtime, "MODE_PACMAN": pacman, "MODE_PARU": paru}
            done = subprocess.run([str(SCRIPT)], env=env, cwd=tmp, capture_output=True, text=True, timeout=60)
            return done.returncode, done.stdout

        def expect(what, got, code, out):
            if got != (code, out):
                failures.append(f"{what}: got {got!r}, wanted {(code, out)!r}")

        both = "REPO 1\nAUR 1\nPKG - one 1-1 -> 2-1\nPKG @aur two 1-1 -> 2-1\n"
        expect("updates", check(), 0, both)
        expect("nothing pending", check("none", "none"), 0, "REPO 0\nAUR 0\n")
        expect("pacman -Qu failed", check(pacman="error"), 1, "")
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

        shown = service(tmp)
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
