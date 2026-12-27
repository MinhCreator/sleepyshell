#!/usr/bin/env python3
"""ratchet.py: the linter findings of the QML files may only go down.

    ratchet.py            check every tracked .qml and .py file as it is on disk
    ratchet.py --staged   check only the staged files, as staged (the pre-commit hook)
    ratchet.py --shrink   lower the counts in .github/ratchet.txt after findings were fixed

.github/ratchet.txt holds the old findings, one "count category file" per line. More findings than that fail, and so
does a syntax error in a .qml or .py file. --shrink never raises a count; --staged also refuses a list whose total for
a category went up. After "git mv", run --shrink and stage the list: it moves the file's counts to the new name.
The category "import" is left out: qmllint cannot resolve Quickshell's "qs" modules.
"""
import collections, json, os, pathlib, subprocess, sys, tempfile

LIST = ".github/ratchet.txt"
QMLLINT = os.environ.get("QMLLINT", "/usr/lib/qt6/bin/qmllint")  # /usr/bin/qmllint can be Qt 5's
IGNORED = {"import"}


def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def parse(text):
    counts = collections.Counter()
    for line in text.splitlines():
        if line and not line.startswith("#"):
            n, category, name = line.split(" ", 2)
            counts[name, category] = int(n)
    return counts


def write(counts):
    head = "# Old linter findings, held by .github/scripts/ratchet.py. Counts only go down: fix, then run it with --shrink.\n"
    rows = [f"{n} {category} {name}\n" for (name, category), n in sorted(counts.items()) if n > 0]
    pathlib.Path(LIST).write_text(head + "".join(rows))


def staged_changes():
    """The staged files that still exist, and {new name: old name} of the renamed ones."""
    files, renamed = [], {}
    fields = iter(git("diff", "--cached", "--name-status", "-M", "-z", "--diff-filter=ACMRT").split("\0"))
    for status in fields:
        if not status:
            break
        name = next(fields)
        if status[0] in "RC":
            old, name = name, next(fields)
            if status[0] == "R":
                renamed[name] = old
        files.append(name)
    return files, renamed


def lint(files, root):
    """Findings per (file, category), where they are, and the files that do not parse."""
    counts, where, broken = collections.Counter(), collections.defaultdict(list), []
    if not files:
        return counts, where, broken
    run = subprocess.run([QMLLINT, "--json", "-", *files], cwd=root, capture_output=True, text=True)
    try:
        results = {f["filename"]: f for f in json.loads(run.stdout)["files"]}
    except (ValueError, KeyError):
        sys.exit(f"ratchet: qmllint gave no usable answer:\n{run.stderr.strip()[:2000]}")
    for name in files:
        if name not in results:
            sys.exit(f"ratchet: qmllint gave no result for {name}")
        for w in results[name]["warnings"]:
            line = f"{name}:{w.get('line', 0)}: {w['message']}"
            if w.get("id") == "syntax" or w["type"] == "critical":
                broken.append(line)
            elif w.get("id") not in IGNORED:
                counts[name, w.get("id", "other")] += 1
                where[name, w.get("id", "other")].append(line)
    return counts, where, broken


def python_errors(files, root):
    bad = []
    for name in files:
        try:
            compile((pathlib.Path(root) / name).read_bytes(), name, "exec")
        except (SyntaxError, ValueError) as e:
            bad.append(f"{name}:{getattr(e, 'lineno', 0)}: {e}")
    return bad


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if len(sys.argv) > 2 or mode not in ("", "--staged", "--shrink"):
        sys.exit(__doc__)
    os.chdir(git("rev-parse", "--show-toplevel").strip())
    staged = mode == "--staged"
    files, renamed = staged_changes()
    if not staged:
        files = [f for f in git("ls-files", "-z").split("\0") if f and os.path.isfile(f)]
    qml = [f for f in files if f.endswith(".qml")]
    py = [f for f in files if f.endswith(".py")]
    if not qml and not py and LIST not in files:
        return 0
    if qml and not os.access(QMLLINT, os.X_OK):
        sys.exit(f"ratchet: {QMLLINT} is missing (package qt6-declarative); set QMLLINT to its path")

    with tempfile.TemporaryDirectory(prefix="ratchet-") as tmp:
        root = "."
        if staged:
            git("checkout-index", "--all", f"--prefix={tmp}/")
            root = tmp
        counts, where, errors = lint(qml, root)
        errors += python_errors(py, root)
        held = pathlib.Path(root) / LIST
        old = parse(held.read_text()) if held.exists() else None

    if mode == "--shrink":
        if errors:
            sys.exit("ratchet: fix these first:\n  " + "\n  ".join(errors))
        if old is not None:
            now = {before: name for name, before in renamed.items()}
            moved = collections.Counter()
            for (name, category), n in old.items():
                moved[now.get(name, name), category] += n
            counts = {k: min(n, counts[k]) for k, n in moved.items()}
        write(counts)
        print(f"ratchet: {LIST} written")
        return 0
    if old is None:
        sys.exit(f"ratchet: {LIST} is missing")

    if staged and LIST in files:
        before = subprocess.run(["git", "show", f"HEAD:{LIST}"], capture_output=True, text=True)
        if before.returncode == 0:
            was, now = collections.Counter(), collections.Counter()
            for counter, source in ((was, parse(before.stdout)), (now, old)):
                for (_, category), n in source.items():
                    counter[category] += n
            errors += [f"{LIST}: {c} went up from {was[c]} to {n}" for c, n in sorted(now.items()) if n > was[c]]

    if staged:
        listed = {name for name, _ in old}
        stale = [f"{before} -> {name}" for name, before in sorted(renamed.items()) if before in listed]
        if stale:
            sys.exit(f"ratchet: renamed, but {LIST} has the old name. Run ratchet.py --shrink and stage the list:\n  "
                     + "\n  ".join(stale))

    for (name, category), n in sorted(counts.items()):
        allowed = old[name, category]
        if n > allowed:
            errors.append(f"{name}: {n} x {category}, {allowed} allowed. All of them:")
            errors += ["    " + line for line in where[name, category]]
    if errors:
        print("ratchet: new findings\n  " + "\n  ".join(errors), file=sys.stderr)
        return 1
    print(f"ratchet: {len(qml)} QML and {len(py)} Python files, nothing new")
    return 0


sys.exit(main())
