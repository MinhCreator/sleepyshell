#!/usr/bin/env bash
# Runs every test in tests/: the tst_*.qml files, then each *.py file. A new test needs no line anywhere.
#
#     tests/run.sh
#
# Runs all of them, also after a failure, and exits 1 when one failed or when a kind of test is missing.
# Not as root: some tests take rights away from a folder, which does not stop root.
set -euo pipefail
cd "$(dirname "$0")/.."
shopt -s nullglob

if ((EUID == 0)); then
    echo "tests/run.sh: run this as a normal user, not as root" >&2
    exit 1
fi

qml=(tests/tst_*.qml)
py=(tests/*.py)
if ((${#qml[@]} == 0 || ${#py[@]} == 0)); then
    echo "tests/run.sh: no tst_*.qml or no *.py found in tests/" >&2
    exit 1
fi

failed=()
run() {
    local name=$1
    shift
    printf '\n== %s\n' "$name"
    "$@" || failed+=("$name")
}

run "QML tests" env QT_QPA_PLATFORM=offscreen /usr/lib/qt6/bin/qmltestrunner -input tests
for t in "${py[@]}"; do
    run "$t" python3 -I "$t"
done

echo
if ((${#failed[@]})); then
    printf 'FAILED: %s\n' "${failed[@]}"
    exit 1
fi
echo "all passed: ${#qml[@]} QML files, ${#py[@]} Python tests"
