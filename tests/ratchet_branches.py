#!/usr/bin/env python3
"""The ratchet names the merged branches that can go, as a reminder and not as a failure.

Runs .github/scripts/ratchet.py in a small throwaway repository. Exits 0 when every step passes.

    python3 tests/ratchet_branches.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    bad = 0

    def check(what, ok, out=""):
        nonlocal bad
        print(f"ratchet_branches: {what}: {'PASS' if ok else 'FAIL'}")
        if not ok:
            bad = 1
            print(out)

    with tempfile.TemporaryDirectory(prefix="ratchetbranch-") as tmp:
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
        git("init", "-q")
        git("add", ".github")
        code, out = ratchet()
        check("without origin/dev no branch is named", code == 0 and "reminder" not in out, out)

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
        git("commit", "-q", "--allow-empty", "-m", "three")
        for mode in ((), ("--staged",)):
            code, out = ratchet(*mode)
            check(f"only the merged branch is named, and it is no failure {' '.join(mode)}".rstrip(),
                  code == 0 and "git branch -d merged\n" in out, out)
    return bad


if __name__ == "__main__":
    sys.exit(main())
