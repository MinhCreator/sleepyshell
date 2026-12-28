#!/usr/bin/env python3
"""The ratchet refuses notes of agents in the project folder, also when Git ignores them, names merged branches,
and refuses a branch that names no issue.

Runs .github/scripts/ratchet.py in a small throwaway repository. Exits 0 when every step passes.

    python3 tests/ratchet_leftovers.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REFUSED = [".agents/notes.txt", "handoff-1.md", "docs/round-6-findings.md", "docs/fix-brief.md"]
FINE = ["README.md", "docs/agents/rules.md", ".claude/handoff-1.md", "tests/handoff.py"]


def main():
    bad = 0

    def check(what, ok, out=""):
        nonlocal bad
        print(f"ratchet_leftovers: {what}: {'PASS' if ok else 'FAIL'}")
        if not ok:
            bad = 1
            print(out)

    with tempfile.TemporaryDirectory(prefix="ratchetleft-") as tmp:
        repo = Path(tmp)
        env = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, "HOME": tmp,
               "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null"}

        def git(*args):
            subprocess.run(["git", *args], cwd=repo, env=env, check=True, capture_output=True)

        def ratchet(*args):
            run = subprocess.run([sys.executable, "-I", "-B", ".github/scripts/ratchet.py", *args], cwd=repo, env=env,
                                 capture_output=True, text=True)
            return run.returncode, run.stdout + run.stderr

        (repo / ".github" / "scripts").mkdir(parents=True)
        shutil.copy(ROOT / ".github" / "scripts" / "ratchet.py", repo / ".github" / "scripts")
        (repo / ".github" / "ratchet.txt").write_text("# shellcheck counted\n")
        (repo / ".gitignore").write_text(".agents/\n*.md\n")
        git("init", "-q")
        git("add", ".github", ".gitignore")
        for name in FINE:
            (repo / name).parent.mkdir(parents=True, exist_ok=True)
            (repo / name).write_text("")
        code, out = ratchet()
        check("other files pass", code == 0, out)
        for name in REFUSED:
            (repo / name).parent.mkdir(parents=True, exist_ok=True)
            (repo / name).write_text("")
            for mode in ((), ("--staged",)):
                code, out = ratchet(*mode)
                check(f"{name} is refused {' '.join(mode)}".rstrip(), code == 1 and name in out, out)
            (repo / name).unlink()
        code, out = ratchet()
        check("an empty .agents is refused", code == 1 and ".agents/" in out, out)
        (repo / ".agents").rmdir()
        code, out = ratchet()
        check("without them it passes again", code == 0, out)
        check("without origin/dev no branch is named", "reminder" not in out, out)

        git("config", "user.name", "t")
        git("config", "user.email", "t@t")
        git("commit", "-qm", "one")
        git("branch", "-M", "dev")
        git("branch", "merged")
        git("commit", "-q", "--allow-empty", "-m", "two")
        git("update-ref", "refs/remotes/origin/dev", "HEAD")
        git("branch", "main", "merged")
        git("branch", "started")
        git("checkout", "-q", "-b", "open")
        git("commit", "-q", "--allow-empty", "-m", "three, part of #7")
        for mode in ((), ("--staged",)):
            code, out = ratchet(*mode)
            check(f"only the merged branch is named, and it is no failure {' '.join(mode)}".rstrip(),
                  code == 0 and "git branch -d merged\n" in out, out)

        for text, ok in (("Fix G2", False), ("see #7", False), ("Closes #", False), ("Closes #7", True),
                         ("Fix it\n\nPart of #7", True)):
            git("commit", "-q", "--amend", "--allow-empty", "-m", text)
            code, out = ratchet()
            check(f"a branch with {text!r} {'passes' if ok else 'is refused'}", (code == 0) == ok
                  and ("names an issue" in out) != ok, out)
        git("commit", "-q", "--amend", "--allow-empty", "-m", "Fix G2")
        code, out = ratchet("--staged")
        check("the pre-commit hook does not ask for the issue", code == 0, out)
        git("checkout", "-q", "--detach", "refs/remotes/origin/dev")
        code, out = ratchet()
        check("without own commits no issue is needed", code == 0, out)
    return bad


if __name__ == "__main__":
    sys.exit(main())
