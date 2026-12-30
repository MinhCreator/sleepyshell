#!/usr/bin/env python3
"""The rules for writing a file that belongs to the user (scripts/userfile.py), through each script that does it.

A link stays a link, a link that leads nowhere is refused, a file mode never becomes wider, a dated copy never takes a
name that exists, and a failed write leaves the old text. Runs the scripts' command lines on throwaway files with a
HOME of their own. Needs python. Exits 0 when every case passes.

    python3 tests/user_files.py
"""
import json
import os
import resource
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MARK = "-- Keybinds added in Sleepysettings"
failures = []


def check(what, ok, detail=""):
    if not ok:
        failures.append(f"{what}: {detail}" if detail != "" else what)


def run(home, script, *args, stdin="", limit=None, umask=0o022, env=None):
    """One run of a script; limit: the most bytes a file may get, as on a full disk."""
    def before():
        os.umask(umask)
        if limit:
            resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit))
    base = {"PATH": os.environ["PATH"], "HOME": str(home), "LANG": "C.UTF-8", "TZ": "UTC"}
    return subprocess.run([sys.executable, "-I", "-B", str(ROOT / script), *args], input=stdin.encode(), env=base | (env or {}),
                          cwd=home, capture_output=True, timeout=60, preexec_fn=before)


def said(done):
    return f"exit {done.returncode} {done.stdout.decode()[-300:]} {done.stderr.decode()[-400:]}"


def made(path, text="old\n", mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode())
    path.chmod(mode)
    return path


def mode(path):
    return path.stat().st_mode & 0o777


def planted(real, stamp="%Y%m%d-%H%M%S", name=None):
    """A file at every dated copy name a run in the next minute would try first."""
    now = time.time()
    names = [Path(f"{name or real}.bak-{time.strftime(stamp, time.gmtime(now + s))}") for s in range(-1, 60)]
    return [made(p, "planted\n") for p in names]


def copies(real):
    """(text, mode) of each dated copy that is not a planted one."""
    return [(p.read_bytes().decode(), mode(p)) for p in real.parent.glob(real.name + ".bak-*") if p.read_bytes() != b"planted\n"]


def keybinds(home):
    """hyprconf.py: the Keybinds tab writes in place, its export atomically."""
    old, new = MARK + "\n-- old\n", MARK + "\n-- new\n"
    for command, extra in (("write-binds", ()), ("export-binds", ("--replace",))):
        what = f"{command} through a link"
        real = made(home / command / "dotfiles" / "binds.lua", old, 0o600)
        link = home / command / "binds.lua"
        link.symlink_to(real)
        taken = planted(real)
        done = run(home, "scripts/hyprconf.py", command, str(link), *extra, stdin=new)
        check(what, done.returncode == 0 and link.is_symlink() and real.read_text() == new, said(done))
        check(f"{what}: the mode", mode(real) == 0o600, oct(mode(real)))
        check(f"{what}: the copy", copies(real) == [(old, 0o600)], copies(real))
        check(f"{what}: a taken name", all(p.read_text() == "planted\n" for p in taken))

        nowhere = home / command / "nowhere.lua"
        nowhere.symlink_to(home / command / "gone" / "x.lua")
        done = run(home, "scripts/hyprconf.py", command, str(nowhere), *extra, stdin=new)
        check(f"{command} on a link that leads nowhere", done.returncode == 1 and nowhere.is_symlink()
              and not (home / command / "gone").exists(), said(done))

        fresh = home / command / "fresh.lua"
        done = run(home, "scripts/hyprconf.py", command, str(fresh), stdin=new, umask=0o077)
        check(f"{command}: a new file follows the umask", done.returncode == 0 and mode(fresh) == 0o600, said(done))

    # the disk takes 300 bytes: the old bytes come back, its line ends too
    old = MARK + "\r\n-- old\r\n"
    real = made(home / "full" / "binds.lua", old, 0o640)
    done = run(home, "scripts/hyprconf.py", "write-binds", str(real), stdin=MARK + "\n" + "-- x\n" * 200, limit=300)
    check("write-binds on a full disk", done.returncode == 1 and "left as it was" in done.stdout.decode(), said(done))
    check("write-binds on a full disk: the old bytes", real.read_bytes() == old.encode() and mode(real) == 0o640, real.read_bytes())

    # the disk is full before the copy is whole: a cut-off copy would look like a good one
    for command in ("write-binds", "write-monitors"):
        old = MARK + "\n" + "-- old\n" * 100
        real = made(home / "no-copy" / command / "file.lua", old)
        new = MARK + "\n"
        done = run(home, "scripts/hyprconf.py", command, str(real), limit=300,
                   stdin=new if command == "write-binds" else json.dumps({"old": old, "new": new}))
        check(f"{command} without room for the copy", done.returncode == 1 and "left as it was" in done.stdout.decode()
              and real.read_text() == old, said(done))
        check(f"{command} without room for the copy: a cut-off copy", copies(real) == [], [len(t) for t, _ in copies(real)])


def preset(home, out, **how):
    """theme.py --preset with one template, whose output is out."""
    made(home / "template", 'col = "{{colors.surface.default.hex}}"\n')
    made(home / ".config" / "matugen" / "config.toml",
         f'[templates.t]\ninput_path = "{home / "template"}"\noutput_path = "{out}"\n')
    return run(home, "scripts/theme.py", "--preset", "gruvbox", env={"THEME_SETTINGS": str(home / "none.toml")}, **how)


def theme(home):
    """theme.py writes each output atomically."""
    real = made(home / "dotfiles" / "colors.lua", "old\n", 0o600)
    link = home / "colors.lua"
    link.symlink_to(real)
    done = preset(home, link)
    check("preset through a link", done.returncode == 0 and link.is_symlink() and real.read_text().startswith("col = "), said(done))
    check("preset through a link: the mode", mode(real) == 0o600, oct(mode(real)))

    nowhere = home / "nowhere.lua"
    nowhere.symlink_to(home / "gone" / "x.lua")
    done = preset(home, nowhere)
    check("preset on a link that leads nowhere", done.returncode == 10 and nowhere.is_symlink()
          and not (home / "gone").exists(), said(done))

    fresh = home / "fresh.lua"
    done = preset(home, fresh, umask=0o077)
    check("preset: a new file follows the umask", done.returncode == 0 and mode(fresh) == 0o600, said(done))

    pipe = home / "pipe.lua"
    os.mkfifo(pipe)
    done = preset(home, pipe)
    check("preset on a pipe", done.returncode == 10 and pipe.is_fifo(), said(done))

    real = made(home / "full" / "colors.lua", "old\n", 0o640)
    done = preset(home / "full", real, limit=10)
    check("preset on a full disk", done.returncode != 0 and real.read_text() == "old\n" and mode(real) == 0o640, said(done))
    check("preset on a full disk: a file left behind", sorted(p.name for p in real.parent.iterdir()
          if p.name.startswith(".colors")) == [], list(real.parent.iterdir()))


def folder_icons(home):
    """appearance.py folders-setup adds lines to the matugen config, after a dated copy."""
    old = "[config]\n"
    real = made(home / "dotfiles" / "matugen.toml", old, 0o600)
    link = home / "matugen.toml"
    link.symlink_to(real)
    # the copy is named after the link, beside it
    taken = planted(link, "%Y-%m-%d-%H%M%S")
    done = run(home, "scripts/appearance.py", "folders-setup", env={"THEME_MATUGEN_CONFIG": str(link)})
    check("folders-setup through a link", done.returncode == 0 and link.is_symlink()
          and real.read_text().startswith(old) and real.read_text() != old, said(done))
    check("folders-setup: the mode", mode(real) == 0o600, oct(mode(real)))
    check("folders-setup: a taken name", all(p.read_text() == "planted\n" for p in taken))
    check("folders-setup: the copy", copies(link) == [(old, 0o600)], copies(link))


def install(home, path, text, **how):
    """install.py write, after asking it for the sha the file has now."""
    was = run(home, "tools/install.py", "sha", str(path)).stdout.decode().strip()
    return run(home, "tools/install.py", "write", str(path), "--was", was, "--backup-dir", str(home / "record"), stdin=text, **how)


def installer(home):
    """install.py writes atomically; its copies lie in the run's record folder."""
    real = made(home / "dotfiles" / "app.conf", "old\n", 0o600)
    link = home / "app.conf"
    link.symlink_to(real)
    copy = home / "record" / str(real).lstrip("/")
    victim = home / "record-victim"
    copy.parent.mkdir(parents=True)
    copy.symlink_to(victim)
    taken = made(copy.with_name(copy.name + ".1"), "planted\n")
    done = install(home, link, "new\n")
    check("install through a link", done.returncode == 0 and link.is_symlink() and real.read_text() == "new\n", said(done))
    check("install through a link: the mode", mode(real) == 0o600, oct(mode(real)))
    check("install: a link at a copy's name", not victim.exists() and copy.is_symlink() and taken.read_text() == "planted\n")
    second = copy.with_name(copy.name + ".2")
    check("install: the copy", second.is_file() and second.read_text() == "old\n" and mode(second) == 0o600, said(done))

    nowhere = home / "nowhere.conf"
    nowhere.symlink_to(home / "gone" / "x.conf")
    done = install(home, nowhere, "new\n")
    check("install on a link that leads nowhere", done.returncode == 1 and nowhere.is_symlink()
          and not (home / "gone").exists(), said(done))

    fresh = home / "new" / "fresh.conf"
    done = install(home, fresh, "new\n", umask=0o077)
    check("install: a new file follows the umask", done.returncode == 0 and mode(fresh) == 0o600, said(done))

    real = made(home / "full" / "app.conf", "old\n", 0o640)
    done = install(home / "full", real, "x\n" * 400, limit=300)
    check("install on a full disk", done.returncode == 1 and "could not write" in done.stdout.decode()
          and real.read_text() == "old\n" and mode(real) == 0o640, said(done))
    check("install on a full disk: a file left behind", [p.name for p in real.parent.iterdir() if p.name.startswith(".app")] == [])


def idle_home(root):
    """A HOME for idle.py with stand-ins for every program it starts, no hypridle running and a runtime folder."""
    for name, body in (("systemctl", 'case "$*" in *show*) echo active ;; esac'), ("notify-send", ""), ("hyprctl", "")):
        made(root / "bin" / name, f"#!/bin/sh\n{body}\n", 0o755)
    for name in ("proc", "run"):
        (root / name).mkdir(mode=0o700, parents=True)
    env = {"PATH": f"{root / 'bin'}:{os.environ['PATH']}", "XDG_RUNTIME_DIR": str(root / "run"),
           "SLEEPYSHELL_SETTINGS": str(root / "none.toml"), "SLEEPYSHELL_HYPRIDLE_PROC": str(root / "proc"),
           "SLEEPYSHELL_HYPRIDLE_UNIT": "standin.service"}
    home = root / "home"
    conf = home / ".config" / "hypr" / "hypridle.conf"
    conf.parent.mkdir(parents=True)

    def idle(*args, env_more=None, **how):
        return run(home, "scripts/idle.py", "--ac", *args, env=env | (env_more or {}), **how)
    return home, conf, idle


def idle_file(root):
    """idle.py replaces hypridle.conf atomically, a file of the user's after a dated copy."""
    home, conf, idle = idle_home(root / "linked")
    real = made(home / "dotfiles" / "hypridle.conf", "old\n", 0o600)
    conf.symlink_to(real)
    taken = planted(real)
    done = idle("--replace", "--expect", str(conf), "--expect-target", str(real))
    check("idle through a link", done.returncode == 0 and conf.is_symlink() and "general" in real.read_text(), said(done))
    check("idle through a link: the mode", mode(real) == 0o600, oct(mode(real)))
    check("idle: the copy", copies(real) == [("old\n", 0o600)], copies(real))
    check("idle: a taken name", all(p.read_text() == "planted\n" for p in taken))

    for old, new in ((0o666, 0o644), (0o664, 0o644), (0o400, 0o400)):
        real.chmod(old)
        done = idle()
        check(f"idle: mode {old:o}", done.returncode == 0 and mode(real) == new, f"{oct(mode(real))} {said(done)}")

    for option in ("--expect", "--expect-target"):
        before = real.stat().st_ino
        done = idle(option, str(home / "other.conf"))
        check(f"idle: {option} of another file", done.returncode == 6 and real.stat().st_ino == before, said(done))

    # no systemd to restart hypridle with: the file is written all the same
    home, conf, idle = idle_home(root / "plain")
    (root / "plain" / "bin" / "systemctl").unlink()
    made(conf, "old\n")
    done = idle("--replace", env_more={"PATH": str(root / "plain" / "bin")})
    check("idle without systemd", done.returncode == 0 and "general" in conf.read_text(), said(done))

    home, conf, idle = idle_home(root / "new")
    done = idle("--create", umask=0o077)
    check("idle: a new file follows the umask", done.returncode == 0 and mode(conf) == 0o600, said(done))

    home, conf, idle = idle_home(root / "nowhere")
    conf.symlink_to(home / "gone" / "x.conf")
    done = idle("--create")
    check("idle on a link that leads nowhere", done.returncode == 7 and conf.is_symlink()
          and not (home / "gone").exists(), said(done))

    home, conf, idle = idle_home(root / "full")
    made(conf, "old\n", 0o640)
    done = idle("--replace", limit=300)
    check("idle on a full disk", done.returncode != 0 and conf.read_text() == "old\n" and mode(conf) == 0o640, said(done))
    check("idle on a full disk: the copy", copies(conf) == [("old\n", 0o640)], copies(conf))
    check("idle on a full disk: a file left behind", [p.name for p in conf.parent.iterdir() if p.name.startswith(".")] == [])


def idle_places(root):
    """idle.py writes only inside the home and config folders, where nobody else can write, and under its lock."""
    def refused(what, conf, done, code):
        check(f"idle: {what}", done.returncode == code and (not conf.exists() or conf.read_text() == "old\n")
              and not list(conf.parent.glob("*.bak-*")), said(done))

    home, conf, idle = idle_home(root / "others")
    made(conf, "old\n")
    conf.parent.chmod(0o757)
    refused("a folder others can write", conf, idle("--replace"), 7)
    conf.unlink()
    refused("create in a folder others can write", conf, idle("--create"), 7)

    # a group that is not the user's own, when the user is in one
    others = [g for g in os.getgroups() if g != os.getgid()]
    if others:
        home, conf, idle = idle_home(root / "group")
        made(conf, "old\n")
        os.chown(conf.parent, -1, others[0])
        conf.parent.chmod(0o770)
        refused("a folder a group can write", conf, idle("--replace"), 7)

    home, conf, idle = idle_home(root / "outside")
    real = made(root / "outside" / "elsewhere" / "hypridle.conf", "old\n")
    conf.symlink_to(real)
    refused("a link out of the home folder", real, idle("--replace"), 7)

    home, conf, idle = idle_home(root / "outside-create")
    (root / "outside-create" / "elsewhere").mkdir()
    conf.parent.rmdir()
    conf.parent.symlink_to(root / "outside-create" / "elsewhere")
    refused("create out of the home folder", conf, idle("--create"), 7)

    home, conf, idle = idle_home(root / "lock")
    made(conf, "old\n")
    (root / "lock" / "run" / "sleepyshell-hypridle.lock").symlink_to(home / "victim")
    refused("a link at the lock's name", conf, idle("--replace"), 8)
    check("idle: the lock went through a link", not (home / "victim").exists())


def main():
    os.umask(0o022)
    tmp = Path(tempfile.mkdtemp(prefix="userfiles-"))
    try:
        for case in (keybinds, theme, folder_icons, installer, idle_file, idle_places):
            home = tmp / case.__name__
            home.mkdir(mode=0o700)
            case(home)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for f in failures:
        print("FAIL:", f)
    print("user_files:", "failed" if failures else "ok")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
