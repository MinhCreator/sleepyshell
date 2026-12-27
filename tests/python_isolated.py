#!/usr/bin/env python3
"""Every start of Python by the shell is isolated (-I): PYTHONPATH and the user's site-packages cannot put code of their
own into the helpers.

Reads the repository's QML, shell and Python files (not the tests and CI helpers, which tests/run.sh and the workflows
start), checks the shebang of every script, and writes the web mail handler into a throwaway folder to read its Exec
line. Needs python and git. Exits 0 when nothing starts Python without -I.

    python3 tests/python_isolated.py
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHEBANG = "#!/usr/bin/env -S python3 -I"
STARTS = [
    # an argument array; a list of program names ("python3", "magick") starts nothing
    re.compile(r'["\']python3?["\']\s*,(?!\s*(?:["\']-I["\']|["\'][a-z][a-z-]*["\']))'),
    # a command line inside a shell script or string
    re.compile(r'\bpython3?[ \t]+(?!-I\b)(?:-[A-Za-z]+[ \t]|["\']?\$|\S+\.py\b)'),
    re.compile(r'sys\.executable\s*,(?!\s*["\']-I["\'])'),
]


def main():
    failures = []
    # only the files Git tracks: a git-ignored script in the project folder is not part of the shell
    # (on GitHub the tests run as another user than the checkout's owner, which Git refuses without safe.directory)
    listed = subprocess.run(["git", "-c", f"safe.directory={ROOT}", "-C", str(ROOT), "ls-files", "-z"],
                            capture_output=True, text=True, check=True).stdout
    names = [Path(n) for n in listed.split("\0") if n]
    if not names:
        sys.exit("python_isolated: Git lists no files")
    for name in names:
        path = ROOT / name
        if not path.is_file():
            continue
        if name.parts[0] in ("tests", ".github", ".git", "docs") or path.suffix not in (".qml", ".js", ".py", ".sh"):
            continue
        text = path.read_text()
        if path.suffix == ".py":
            if text.startswith("#!") and not text.startswith(SHEBANG + "\n"):
                failures.append(f"{name}: its first line is not {SHEBANG}")
            # the docstring shows how a person runs a script; it starts nothing
            text = re.sub(r'"""(?s:.*?)"""', lambda m: "\n" * m.group().count("\n"), text)
        for start in STARTS:
            for m in start.finditer(text):
                failures.append(f"{name}:{text.count(chr(10), 0, m.start()) + 1}: Python is started without -I")

    tmp = Path(tempfile.mkdtemp(prefix="isolated-"))
    try:
        os.environ.update(HOME=str(tmp), XDG_DATA_HOME=str(tmp / "data"), XDG_CONFIG_HOME=str(tmp / "config"))
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(ROOT / "scripts"))
        import defaultapps
        defaultapps.write_webmail("gmail")
        entry = (tmp / "data" / "applications" / "sleepyshell-webmail-gmail.desktop").read_text()
        if not re.search(r"^Exec=python3 -I ", entry, re.M):
            failures.append("the web mail handler's Exec line starts Python without -I")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    for f in failures:
        print("FAIL:", f)
    print("python_isolated:", "failed" if failures else "ok")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
