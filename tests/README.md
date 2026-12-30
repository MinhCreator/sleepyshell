# Tests

`tests/run.sh` runs every `tst_*.qml` and `*.py` file here; `tests/run.sh --repeat 40 <file>` runs one 40 times.
A `*.py` file whose name starts with `_` is a module for tests, not a test.

## A test with a headless Shell

`_headless.py` makes a throwaway copy of the Shell and runs it without a screen. The Shell reaches no display and
neither bus, and has its own home, XDG folders and runtime folder. A test `x.py` with the harness `x.qml`:

```python
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import Shell, tagged

with Shell("x.qml", "sleepybar") as shell:  # services, components, themes, scripts and Theme.qml come always
    out = shell.run(env={"XTEST": "1"}, timeout=30, late="XTEST FAIL timed out")
    lines = tagged(out, "XTEST")  # the lines the harness printed with console.log("XTEST ...")
```

Leaving the block ends what the Shell started and removes the folder, also after a failure.

- `timeout` only fails the test: the harness waits for signals. `late` is then the last line of the output.
- `SETTINGS_WINDOW`: the folders a harness with the Sleepysettings window adds. `script_errors(out)`: the lines where
  a script broke.
- `wrap=PRIVATE_BUS` gives the run a session bus of its own. `wrap` takes any command that runs the command given
  to it.
- `shell.stand_in(name, script)`: a program that the Shell finds before the real one.
- `shell.home`, `shell.root`, `shell.dir`: the home, the copy of the Shell and the throwaway folder, to put files in
  before the run or to read after it.
- `env` adds to the environment or replaces parts of it. `home="name"` gives a run a home and runtime folder of its own.
- `shell.start()` returns the running process, for a test that reads the output while the Shell runs.
- `base=` puts the throwaway folder somewhere else than the temporary folder.

`headless_shell.py` tests the module.
