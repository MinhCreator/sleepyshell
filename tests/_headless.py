"""One throwaway copy of the Shell in its own folder, run without a screen. How a test uses it: tests/README.md.

The Shell sees nothing of the session: no display, neither bus, its own home, XDG folders and runtime folder. tests/run.sh
takes no file whose name starts with "_" for a test.
"""
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# what the Sleepysettings window needs beyond what comes always
SETTINGS_WINDOW = ("sleepysettings", "assets", "data", "templates")

# for a Shell that serves or asks on a session bus, one of the run's own: shell.run(wrap=PRIVATE_BUS)
PRIVATE_BUS = ("dbus-run-session", "--")

# a test that is told to stop must still clean up
signal.signal(signal.SIGTERM, lambda *_: sys.exit(128 + signal.SIGTERM))


def tagged(out, tag):
    """The harness's own lines: each from its tag on."""
    return [line[line.index(tag):] for line in out.splitlines() if tag in line]


def script_errors(out, *more):
    """The lines where a script broke, which ends the harness's checks early. `more`: other words that fail a test."""
    return [line for line in out.splitlines() if any(w in line for w in ("TypeError", "ReferenceError", *more))]


class Shell:
    """`with Shell("x.qml", "sleepybar") as shell:` x.qml is its shell.qml, beside Theme.qml, the services, components,
    themes, scripts and the folders named. Leaving the block ends what it started and removes its folder."""

    def __init__(self, harness, *folders, base=None):
        self.dir = Path(tempfile.mkdtemp(prefix="h-", dir=base))
        self.root = self.dir / "shell"
        self.home = self.dir / "home"
        self.bin = self.dir / "bin"
        self._started = []
        try:
            self.root.mkdir()
            for name in ("services", "components", "themes", "scripts", *folders):
                shutil.copytree(ROOT / name, self.root / name)
            shutil.copy(ROOT / "Theme.qml", self.root / "Theme.qml")
            shutil.copy(ROOT / "tests" / harness, self.root / "shell.qml")
        except BaseException:
            self.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def stand_in(self, name, script):
        """A program that the Shell finds before the real one."""
        self.bin.mkdir(exist_ok=True)
        (self.bin / name).write_text(script)
        (self.bin / name).chmod(0o755)

    def env(self, extra=None, home=""):
        """The environment of a run, its folders made. `home`: a name, for a home and runtime folder of its own."""
        base = self.dir / home
        path = os.environ["PATH"]
        env = {"PATH": f"{self.bin}:{path}" if self.bin.is_dir() else path, "LANG": "C.UTF-8",
               "QT_QPA_PLATFORM": "offscreen",
               # unset, the system bus would be the real one
               "DBUS_SYSTEM_BUS_ADDRESS": f"unix:path={self.dir}/no-bus"}
        for var, name in (("HOME", "home"), ("XDG_RUNTIME_DIR", "run"), ("XDG_CONFIG_HOME", "home/.config"),
                          ("XDG_CACHE_HOME", "home/cache"), ("XDG_STATE_HOME", "home/state"),
                          ("XDG_DATA_HOME", "home/data")):
            (base / name).mkdir(mode=0o700, parents=True, exist_ok=True)
            env[var] = str(base / name)
        return env | (extra or {})

    def start(self, env=None, home="", wrap=()):
        """The running Shell, its output in .stdout, for a test that reads it while it runs. `wrap`: a command that runs
        the qs command given to it as arguments."""
        env = self.env(env, home)
        # a group of its own, so what the Shell starts can be ended with it
        qs = subprocess.Popen([*wrap, shutil.which("qs"), "--no-color", "-p", str(self.root / "shell.qml")], env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, process_group=0)
        self._started.append(qs)
        return qs

    def run(self, env=None, home="", timeout=30, late="timed out", wrap=()):
        """Run the Shell to its end and return its output. Past `timeout` seconds it is ended, and `late` is the last line."""
        qs = self.start(env, home, wrap)
        try:
            return qs.communicate(timeout=timeout)[0].decode(errors="replace")
        except subprocess.TimeoutExpired:
            _end(qs)
            return qs.communicate()[0].decode(errors="replace") + "\n" + late

    def close(self):
        for qs in self._started:
            _end(qs)
            qs.wait()
            qs.stdout.close()
        # a test may have taken rights away from a folder; a link is left alone, chmod would follow it
        for folder, names, _ in os.walk(self.dir):
            for name in names:
                path = Path(folder, name)
                if not path.is_symlink():
                    path.chmod(path.stat().st_mode | 0o700)
        shutil.rmtree(self.dir)


def _end(qs):
    try:
        os.killpg(qs.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
