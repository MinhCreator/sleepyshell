#!/usr/bin/env python3
"""The files the scripts rewrite keep their mode, no planted link is written through under a name the script chose, and
a failed write is not reported as "left as it was" when it is not.

Calls scripts/idle.py, appearance.py, defaultapps.py and hyprconf.py on files in a throwaway folder that is also HOME.
Needs python. Exits 0 when every case passes.

    python3 tests/file_writes.py
"""
import os
import resource
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    tmp = Path(tempfile.mkdtemp(prefix="filewrites-"))
    os.environ.update(HOME=str(tmp), XDG_DATA_HOME=str(tmp / "data"), XDG_CONFIG_HOME=str(tmp / "config"),
                      XDG_CACHE_HOME=str(tmp / "cache"))
    os.umask(0o022)
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT / "scripts"))
    import appearance
    import defaultapps
    import hyprconf
    import userfile
    failures = []

    def check(what, ok):
        if not ok:
            failures.append(what)

    def made(name, text="old\n", mode=0o600):
        p = tmp / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        p.chmod(mode)
        return p

    def mode(p):
        return p.stat().st_mode & 0o777

    def stamps(real):
        """Every backup name a run in the next minute would try first."""
        return [Path(f"{real}.bak-{time.strftime('%Y%m%d-%H%M%S', time.localtime(time.time() + s))}") for s in range(60)]

    try:
        for old, new in ((0o600, 0o600), (0o666, 0o644)):
            p = made(f"idle{old:o}", mode=old)
            userfile.replace(p, "new\n", widest=0o644)
            check(f"idle: mode {old:o} became {mode(p):o}", mode(p) == new)

        config = made("matugen.toml", "[config]\n", 0o640)
        appearance.theme.MATUGEN_CONFIG = config
        appearance.cmd_folders_setup([])
        check(f"appearance: the matugen config's mode 640 became {mode(config):o}", mode(config) == 0o640)

        victim = made("victim", "keep\n")
        entry = made("data/applications/sleepyshell-webmail-gmail.desktop")
        entry.with_name(entry.name + ".tmp").symlink_to(victim)
        defaultapps.write_webmail("gmail")
        check("webmail: wrote through a link at its temporary name", victim.read_text() == "keep\n")
        check("webmail: the entry is not the new file", not entry.is_symlink() and "Exec=" in entry.read_text())
        check(f"webmail: mode 600 became {mode(entry):o}", mode(entry) == 0o600)

        # hyprconf: a link planted at the temporary name, then at the backup names
        def hypr(name):
            main = made(f"{name}/hyprland.lua", 'local p = require("modules.programs")\n')
            made(f"{name}/modules/programs.lua", 'return {\n    terminal = "kitty",\n}\n')
            made(f"{name}/modules/x.lua", "")
            return main

        runs = {
            "add-require": lambda d: hyprconf.add_require("modules/x.lua", str(d))["ok"],
            "add-keyreport": lambda d: hyprconf.add_keyreport(hyprconf.keyreport_state(str(d))["sha"], str(d))[0]["ok"],
            "set-programs": lambda d: hyprconf.set_programs([("terminal", "foot")], str(d))["ok"],
        }
        for n, (what, run) in enumerate(runs.items()):
            for kind in ("temporary", "backup"):
                main = hypr(f"h{n}{kind}")
                real = main.parent / "modules" / "programs.lua" if what == "set-programs" else main
                victim = made(f"victim{n}{kind}", "keep\n")
                planted = [Path(f"{real}.tmp-{os.getpid()}")] if kind == "temporary" else stamps(real)
                for p in planted:
                    p.symlink_to(victim if kind == "temporary" else tmp / f"nowhere{n}")
                before = real.read_text()
                ok = run(main.parent)
                check(f"{what}: wrote through a link at the {kind} name",
                      victim.read_text() == "keep\n" and not (tmp / f"nowhere{n}").exists() and not real.is_symlink())
                if kind == "backup":
                    check(f"{what}: not done beside links at the backup names", ok and real.read_text() != before)
                    check(f"{what}: mode 600 became {mode(real):o}", mode(real) == 0o600)

        # the disk takes 300 bytes: the write of the longer text stops halfway
        binds = made("sleepybinds.lua", hyprconf.BINDS_MARK + "\n")
        limits = resource.getrlimit(resource.RLIMIT_FSIZE)
        resource.setrlimit(resource.RLIMIT_FSIZE, (300, limits[1]))
        try:
            answer, code = hyprconf.write_binds(str(binds), "", hyprconf.BINDS_MARK + "\n" + "-- x\n" * 200)
        finally:
            resource.setrlimit(resource.RLIMIT_FSIZE, limits)
        kept = binds.read_text() == hyprconf.BINDS_MARK + "\n"
        check(f"write-binds: {answer['message']!r}, the file {'is' if kept else 'is not'} as it was",
              code == 1 and ("left as it was" in answer["message"]) == kept and kept)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for f in failures:
        print("FAIL:", f)
    print("file_writes:", "failed" if failures else "ok")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
