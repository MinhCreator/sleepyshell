#!/usr/bin/env python3
"""A hung awww, matugen or systemctl does not keep theme.py or idle.py running: each call has a limit, and running into
it is reported, not a traceback.

Calls the scripts with subprocess.run replaced: nothing is started, and the named program "runs out of time" at once.
Needs python. Exits 0 when every case passes.

    python3 tests/script_timeouts.py
"""
import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    tmp = Path(tempfile.mkdtemp(prefix="timeouts-"))
    (tmp / "config" / "hypr").mkdir(parents=True)
    (tmp / "run").mkdir(mode=0o700)
    (tmp / "wall.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    os.environ.update(HOME=str(tmp), XDG_CONFIG_HOME=str(tmp / "config"), XDG_CACHE_HOME=str(tmp / "cache"),
                      XDG_RUNTIME_DIR=str(tmp / "run"), THEME_SETTINGS=str(tmp / "settings.toml"),
                      SLEEPYSHELL_SETTINGS=str(tmp / "settings.toml"), SLEEPYSHELL_HYPRIDLE_PROC=str(tmp / "proc"),
                      SLEEPYSHELL_HYPRIDLE_SERVICE="none")
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT / "scripts"))
    import idle
    import theme
    failures = []
    hung, calls = None, []

    def run(argv, **kwargs):
        words = [os.path.basename(argv[0])] + list(argv[1:])
        calls.append(words)
        if not kwargs.get("timeout"):
            failures.append(f"no time limit: {words[:4]}")
        if hung in words[:3]:
            raise subprocess.TimeoutExpired(argv, kwargs.get("timeout"))
        return subprocess.CompletedProcess(argv, 0, {"magick": "  1: (1,2,3) #010203 x\n", "systemctl": "active\n"}.get(words[0], ""), "")

    subprocess.run = run
    shutil.which = lambda name, *a, **k: "/nowhere/" + name
    try:
        idle.CONF.write_text(idle.HEADER + "\n")
        for hung, script, argv in (("query", theme, []), ("img", theme, [str(tmp / "wall.png")]),
                                   ("matugen", theme, [str(tmp / "wall.png")]), ("show", idle, ["--ac"]),
                                   ("restart", idle, ["--ac"])):
            calls.clear()
            said = io.StringIO()
            try:
                with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
                    theme.FALLBACK = tmp
                    code = script.main(argv)
            except subprocess.TimeoutExpired:
                failures.append(f"a hung {hung}: the script ended with a traceback")
                continue
            if not any(hung in c[:3] for c in calls):
                failures.append(f"a hung {hung}: it was never called: {said.getvalue()}")
            if hung in ("matugen", "show", "restart") and code == 0:
                failures.append(f"a hung {hung}: exit 0")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for f in dict.fromkeys(failures):
        print("FAIL:", f)
    print("script_timeouts:", "failed" if failures else "ok")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
