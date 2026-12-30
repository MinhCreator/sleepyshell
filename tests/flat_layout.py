#!/usr/bin/env python3
"""The shell writes the Hyprland files that hyprland.lua loads: in hypr/modules/ or beside hyprland.lua.

Asks the services for their paths, headless, with a made-up config folder for each layout. Needs qs.

    python3 tests/flat_layout.py
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import Shell, tagged
PARTS = ("nightlight", "sleepybinds", "binds")
CASES = {
    "modules/": ("".join(f'require("modules.{p}")\n' for p in PARTS), "modules/"),
    "flat": ("".join(f'require("{p}") -- note\n' for p in PARTS), ""),
    "flat only in a comment": ("".join(f'-- require("{p}")\n' for p in PARTS), "modules/"),
    "no hyprland.lua": (None, "modules/"),
}


def main():
    failed = 0
    with Shell("flat_layout.qml") as shell:
        for name, (text, folder) in CASES.items():
            own = name.replace("/", "").replace(" ", "-")
            home = Path(shell.env(home=own)["HOME"])
            hypr = home / ".config" / "hypr"
            hypr.mkdir(parents=True)
            if text is not None:
                (hypr / "hyprland.lua").write_text(text)
            env = {"SLEEPYSHELL_SETTINGS": str(home / "settings.toml")}
            out = shell.run(env=env, home=own, timeout=15)
            lines = tagged(out, "LAYOUT ")
            got = json.loads(lines[0].removeprefix("LAYOUT ").replace("\x1b[0m", "")) if lines else out[-800:]
            ok = got == [f"{hypr}/{folder}{p}.lua" for p in PARTS]
            if name == "modules/" and ok:  # the user flattens the config while the shell runs
                env["FLAT_MOVE"] = 'require("nightlight")\n'
                ok = f"MOVED {hypr}/nightlight.lua" in shell.run(env=env, home=own, timeout=15)
            print(f"flat_layout: {name}: {'PASS' if ok else f'FAIL {got}'}")
            failed |= not ok
    return failed


if __name__ == "__main__":
    sys.exit(main())
