"""The one writer of files that belong to the user, for the other scripts (imported, never run). Python standard library only.

A link stays a link (target says which file is written), a file mode never becomes wider than it was, a dated copy never takes
a name that exists, and a failed write leaves the old text or says that it could not.

target(path): the file to write for a path, or Refused. write_atomic(path, text): target, then replace.
backup(path): a dated copy beside path; copy_new(src, dest): a copy to a name that does not exist yet.
strict_target(conf), create_problem(conf): the same question with stricter rules, for a file that is run from: only
inside the home and config folders, in folders that nobody else can write, and the user's own.
replace(real, text): atomic, a temporary file beside real, then a rename over it.
write_in_place(real, text): a plain modification, for a file a program watches; the old text is put back when it fails.
"""
import os
import shutil
import stat
import time
from pathlib import Path

import xdgdirs


class Refused(OSError):
    """A write refused because of what its path is, before anything is written."""


def target(path):
    """The file a write to path goes to. A link is followed: a config kept as a link (into a dotfiles repository, say)
    stays a link and the file it points to gets the text. A link that leads nowhere is refused instead of making its
    file: where it points may be a repository that is not there. So is anything but a file, which a rename would replace."""
    real = Path(os.path.realpath(path))
    if os.path.islink(path) and not os.path.exists(path):
        raise Refused(f"{path} is a link to {real}, which does not exist, so it was left alone")
    if real.exists() and not real.is_file():
        raise Refused(f"{path} is not a regular file, so it was left alone")
    return real


def roots():
    """The folders a file may be written in, links resolved: the home folder and the config folder (an empty or
    relative XDG_CONFIG_HOME counts as unset)."""
    return [Path(os.path.realpath(Path.home())), Path(os.path.realpath(xdgdirs.config_home()))]


def inside(real):
    return any(real == r or r in real.parents for r in roots())


def private_group(gid):
    """True for the user's own group: named like the user, the user's primary group, no other members."""
    try:
        import grp
        import pwd
        g, me = grp.getgrgid(gid), pwd.getpwuid(os.getuid())
    except (ImportError, KeyError):
        return False
    return gid == me.pw_gid and g.gr_name == me.pw_name and all(m == me.pw_name for m in g.gr_mem)


def folder_problem(folder):
    """Why nothing may be written in this existing, resolved folder, or ""."""
    try:
        st = folder.stat()
    except OSError:
        return f"its folder {folder} cannot be read"
    if not inside(folder):
        return f"{folder} is outside the home and config folders"
    if st.st_uid != os.getuid():
        return f"its folder {folder} belongs to someone else"
    # group write is fine only for the user's own group (a umask of 002)
    if st.st_mode & stat.S_IWOTH or (st.st_mode & stat.S_IWGRP and not private_group(st.st_gid)):
        return f"others can write its folder {folder}"
    return ""


def strict_target(conf):
    """target for a caller with stricter rules: (file, why), the file really written (a symlink's target) and why it
    must not be, or ""."""
    target = Path(os.path.realpath(conf))
    # the folder that holds the name and the folder that holds the file: a link in a folder others can write could
    # be swapped, and the backup and the temporary file are made beside the target
    for folder in (Path(os.path.realpath(conf.parent)), target.parent):
        why = folder_problem(folder)
        if why:
            return target, why
    for f in (conf, target):
        try:
            if f.lstat().st_uid != os.getuid():
                return target, f"{f} belongs to someone else"
        except FileNotFoundError:
            pass
    return target, ""


def create_problem(conf):
    """Why --create must not make the file or its folder here, or "": checked before any folder is made."""
    real = Path(os.path.realpath(conf.parent))  # the part that exists resolved, the rest as written
    if not inside(real):
        return f"{conf} is outside the home and config folders"
    existing = real
    while not existing.exists():
        existing = existing.parent
    return folder_problem(existing)


def copy_new(src, dest):
    """Copy src (the file a link leads to) to dest, which must not exist, not even as a link: else FileExistsError."""
    with open(src, "rb") as f:
        # for the user alone until the mode of src is copied
        fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        try:
            with os.fdopen(fd, "wb") as out:
                shutil.copyfileobj(f, out)
            shutil.copystat(src, dest)
        except BaseException:
            # a cut-off copy would look like a good one
            os.unlink(dest)
            raise


def backup(path, stamp="%Y%m%d-%H%M%S"):
    """Copy path to <path>.bak-<time> beside it (a number added when that name is taken) and return the copy's path."""
    name = f"{path}.bak-{time.strftime(stamp)}"
    dest, n = Path(name), 0
    while True:
        try:
            copy_new(path, dest)
            return dest
        except FileExistsError:
            n += 1
            dest = Path(f"{name}-{n}")


def replace(real, text, widest=0o777):
    """Put text (str or bytes) in place of the file real, whole or not at all. An existing file keeps the bits of its
    mode that are in widest, a new one gets 0644 less the umask. real is not followed when it is a link: the caller has
    resolved it."""
    data = text.encode() if isinstance(text, str) else text
    try:
        mode = real.stat().st_mode & widest
    except FileNotFoundError:
        mode = None
    # beside the file, the only folder where the rename is atomic, under a name nobody can have planted
    tmp = real.with_name(f".{real.name}.{os.urandom(6).hex()}")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644 if mode is None else 0o600)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            if mode is not None:
                os.fchmod(f.fileno(), mode)
        os.replace(tmp, real)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def write_atomic(path, text):
    """replace for a path that may be a link or lie in a folder that is not there yet."""
    real = target(path)
    real.parent.mkdir(parents=True, exist_ok=True)
    replace(real, text)


def _plain_write(real, data, new):
    fd = os.open(real, os.O_WRONLY | (os.O_CREAT | os.O_EXCL if new else os.O_TRUNC), 0o644)
    with os.fdopen(fd, "wb") as f:
        f.write(data)


def _put_back(real, old):
    """Whether real is (again) as before: the bytes old, or no file when old is None."""
    for _ in range(2):
        try:
            if old is None:
                return not os.path.lexists(real)
            if real.read_bytes() == old:
                return True
            _plain_write(real, old, False)
        except OSError:
            pass
    return False


def write_in_place(real, text):
    """Write text into the file real itself (Hyprland's watch on a file it loads needs a plain modification), or make it.
    The mode stays. A failure raises the OSError with .restored: whether real is as it was before."""
    data = text.encode()
    try:
        old = real.read_bytes()
    except FileNotFoundError:
        old = None
    except OSError as e:
        # nothing was written yet
        e.restored = True
        raise
    try:
        _plain_write(real, data, old is None)
    except OSError as e:
        e.restored = _put_back(real, old)
        raise
