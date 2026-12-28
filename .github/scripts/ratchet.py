#!/usr/bin/env python3
"""ratchet.py: the linter findings of the QML and shell files may only go down.

    ratchet.py            check every tracked .qml, .py and shell file as it is on disk
    ratchet.py --staged   check only the staged files, as staged (the pre-commit hook)
    ratchet.py --shrink   lower the counts in .github/ratchet.txt after findings were fixed

.github/ratchet.txt holds the old findings, one "count category file" per line. More findings than that fail, and so
does a syntax error in a .qml, .py or shell file. --shrink never raises a count; --staged also refuses a list whose
total for a category went up. After "git mv", run --shrink and stage the list: it moves the file's counts to the new
name.
Notes of agents (handoffs, findings, briefs, a folder .agents) also fail, tracked or not, ignored or not: they are
temporary and belong in /tmp.
It also names the local branches that are merged into origin/dev and can go. That is a reminder, not a failure.
Without an option it also fails when no commit of the branch names its issue, as in "Closes #204" or "Part of #204":
the issue comes first. It reads only the text, and it needs origin/dev, so CI and the pre-commit hook skip it.
The category "import" is left out: qmllint cannot resolve Quickshell's "qs" modules.

Shell files are *.sh and files with a sh, bash or dash shebang, checked by shellcheck; the category is its code. Each
file goes to shellcheck alone, on stdin, so no run follows "source" and both modes count the same; that is why SC1091
("not following") is left out. Severity is "style", the lowest: old findings cost nothing and no new one slips by.
The list's "shellcheck" line says the old shell findings are in it. Only the --shrink that adds that line adds counts.
"""
import collections, json, os, pathlib, re, shlex, shutil, subprocess, sys, tempfile

LIST = ".github/ratchet.txt"
QMLLINT = os.environ.get("QMLLINT", "/usr/lib/qt6/bin/qmllint")  # /usr/bin/qmllint can be Qt 5's
SHELLCHECK = os.environ.get("SHELLCHECK", "shellcheck")
SHEBANG = re.compile(rb"#![ \t]*(\S*/env[ \t]+(-S[ \t]+)?)?(\S*/)?(ba|da)?sh(\s|$)")
MARK = "# shellcheck counted\n"
IGNORED = {"import", "SC1091"}
LEFTOVER = re.compile(r"(^|/)(\.agents/.*|handoff[^/]*\.md|[^/]*-(findings|handoff|brief)\.md)$", re.S)

ISSUE = re.compile(r"\b(close[sd]?|fix(e[sd])?|resolve[sd]?|part of|refs?):?\s+#[1-9]\d*\b", re.I)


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
    head += MARK
    rows = [f"{n} {category} {name}\n" for (name, category), n in sorted(counts.items()) if n > 0]
    pathlib.Path(LIST).write_text(head + "".join(rows))


def leftovers():
    """Notes of agents anywhere in the project folder; Git's ignore rules do not hide them here."""
    names = (git("ls-files", "-z") + git("ls-files", "--others", "-z", "--", ":!.claude")).split("\0")
    found = {".agents/"} if os.path.isdir(".agents") else set()
    return sorted(found | {n for n in names if LEFTOVER.search(n) and os.path.lexists(n)})


def merged_branches():
    """Local branches with nothing that origin/dev lacks, but not dev, main, one checked out or one just started."""
    run = subprocess.run(["git", "for-each-ref", "--merged=refs/remotes/origin/dev", "refs/heads",
                          "--format=%(refname:short)%09%(worktreepath)%09%(objectname)"], capture_output=True, text=True)
    if run.returncode:  # no origin/dev here, as in CI
        return []
    tip = git("rev-parse", "refs/remotes/origin/dev").strip()
    rows = [line.split("\t") for line in run.stdout.splitlines()]
    return [name for name, folder, commit in rows if name not in ("dev", "main") and not folder and commit != tip]


def names_no_issue():
    """True when this branch has commits that origin/dev lacks, and none of them names an issue."""
    run = subprocess.run(["git", "log", "--no-merges", "--format=%B", "refs/remotes/origin/dev..HEAD"],
                         capture_output=True, text=True, errors="replace")
    return run.returncode == 0 and bool(run.stdout.strip()) and not ISSUE.search(run.stdout)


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


def is_shell(path):
    if path.is_symlink() or not path.is_file():
        return False
    if path.suffix == ".sh":
        return True
    with path.open("rb") as f:
        return bool(SHEBANG.match(f.readline(200)))


def lint_shell(files, root):
    """The same three results as lint(), for shell files."""
    counts, where, broken = collections.Counter(), collections.defaultdict(list), []
    env = {k: v for k, v in os.environ.items() if k != "SHELLCHECK_OPTS"}  # like ~/.shellcheckrc, it moves counts
    for name in files:
        source = (pathlib.Path(root) / name).read_bytes()
        # bash too: a "disable" comment can hide shellcheck's own parse error
        parse_run = subprocess.run(["bash", "-O", "extglob", "-n"], input=source, capture_output=True)
        if parse_run.returncode:
            broken.append(f"{name}: {parse_run.stderr.decode(errors='replace').strip()}")
        run = subprocess.run([SHELLCHECK, "--norc", "--severity=style", "--format=json1", "-"],
                             input=source, capture_output=True, env=env)
        try:
            if run.returncode not in (0, 1):  # 1 means findings
                raise ValueError
            comments = json.loads(run.stdout)["comments"]
            found = [(f"SC{c['code']}", f"{name}:{c['line']}: {c['message']}") for c in comments]
        except (ValueError, KeyError, TypeError):
            sys.exit(f"ratchet: shellcheck gave no usable answer for {name}:\n"
                     + run.stderr.decode(errors="replace").strip()[:2000])
        for category, line in found:
            if category in ("SC1072", "SC1073"):  # it could not parse the file
                broken.append(line)
            elif category not in IGNORED:
                counts[name, category] += 1
                where[name, category].append(line)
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
    left = leftovers()
    if left and mode != "--shrink":
        print("ratchet: notes of agents belong in /tmp, not in the project. Move or delete them:\n  "
              + "\n  ".join(map(ascii, left)), file=sys.stderr)
        return 1
    done = merged_branches()
    if done:
        print("ratchet: reminder, these branches are merged and can go:\n  git branch -d " + " ".join(map(shlex.quote, done)),
              file=sys.stderr)
    if not mode and names_no_issue():
        print("ratchet: no commit of this branch names an issue. Create the issue first, then end a commit message with a "
              "line such as: Part of #204", file=sys.stderr)
        return 1
    staged = mode == "--staged"
    files, renamed = staged_changes()
    if not staged:
        files = [f for f in git("ls-files", "-z").split("\0") if f and os.path.isfile(f)]
    qml = [f for f in files if f.endswith(".qml")]
    py = [f for f in files if f.endswith(".py")]

    with tempfile.TemporaryDirectory(prefix="ratchet-") as tmp:
        root = "."
        if staged:
            git("checkout-index", "--all", f"--prefix={tmp}/")
            root = tmp
        sh = [f for f in files if is_shell(pathlib.Path(root) / f)]
        if not qml and not py and not sh and LIST not in files:
            return 0
        if qml and not os.access(QMLLINT, os.X_OK):
            sys.exit(f"ratchet: {QMLLINT} is missing (package qt6-declarative); set QMLLINT to its path")
        if sh and not shutil.which(SHELLCHECK):
            sys.exit("ratchet: shellcheck is not installed, and there are shell files to check. Install the package "
                     "\"shellcheck\", or set SHELLCHECK to its path.")
        counts, where, errors = lint(qml, root)
        sh_counts, sh_where, sh_errors = lint_shell(sh, root)
        counts.update(sh_counts)
        where.update(sh_where)
        errors += python_errors(py, root) + sh_errors
        held = pathlib.Path(root) / LIST
        text = held.read_text() if held.exists() else None
        old = None if text is None else parse(text)

    if mode == "--shrink":
        if errors:
            sys.exit("ratchet: fix these first:\n  " + "\n  ".join(errors))
        if old is not None:
            now = {before: name for name, before in renamed.items()}
            moved = collections.Counter()
            for (name, category), n in old.items():
                moved[now.get(name, name), category] += n
            kept = {k: min(n, counts[k]) for k, n in moved.items()}
            if MARK not in text:  # once: take in the old shell findings
                kept.update({k: n for k, n in sh_counts.items() if k not in kept})
            counts = kept
        write(counts)
        print(f"ratchet: {LIST} written")
        return 0
    if old is None:
        sys.exit(f"ratchet: {LIST} is missing")

    if staged and LIST in files:
        before = subprocess.run(["git", "show", f"HEAD:{LIST}"], capture_output=True, text=True)
        if before.returncode == 0:
            first = MARK in text and MARK not in before.stdout  # the old shell findings come in, once
            if MARK in before.stdout and MARK not in text:
                errors.append(f"{LIST}: the line \"{MARK.strip()}\" is gone")
            was, now = collections.Counter(), collections.Counter()
            for counter, source in ((was, parse(before.stdout)), (now, old)):
                for (_, category), n in source.items():
                    counter[category] += n
            errors += [f"{LIST}: {c} went up from {was[c]} to {n}" for c, n in sorted(now.items())
                       if n > was[c] and not (first and c.startswith("SC"))]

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
    print(f"ratchet: {len(qml)} QML, {len(py)} Python and {len(sh)} shell files, nothing new")
    return 0


sys.exit(main())
