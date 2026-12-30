#!/usr/bin/env bash
# Runs every test in tests/: the tst_*.qml files, then each *.py file. A new test needs no line anywhere.
# A *.py file whose name starts with "_" is a module that tests import, not a test.
#
#     tests/run.sh
#     tests/run.sh --repeat 40 tests/save_failure.py ...
#
# --repeat runs only the named files, 40 times each and 4 at once, and fails when a single run fails: a test that
# depends on timing passes most of the time. A harness (x.qml beside x.py) counts as its x.py; files that are no test
# are left out. checks.yml does this for the tests a pull request changes.
# Runs all of them, one per processor and at most 6 at once, also after a failure, and exits 1 when one failed or when a kind of test is missing.
# Not as root: some tests take rights away from a folder, which does not stop root.
set -euo pipefail
cd "$(dirname "$0")/.."
shopt -s nullglob

if ((EUID == 0)); then
    echo "tests/run.sh: run this as a normal user, not as root" >&2
    exit 1
fi

one() {
    case $1 in
        *.qml) QT_QPA_PLATFORM=offscreen /usr/lib/qt6/bin/qmltestrunner -input "$1" ;;
        *) python3 -I "$1" ;;
    esac
}

if [[ ${1:-} == --repeat ]]; then
    times=${2:-}
    [[ $times =~ ^[1-9][0-9]*$ ]] || { echo "tests/run.sh: --repeat needs a number" >&2; exit 1; }
    shift 2
    declare -A picked=()
    for f in "$@"; do
        [[ $f == tests/tst_*.qml || $f != *.qml ]] || f=${f%.qml}.py
        [[ -f $f && ${f##*/} != _* && ($f == tests/tst_*.qml || $f == tests/*.py) ]] && picked[$f]=1
    done
    logs=$(mktemp -d)
    trap 'rm -rf -- "$logs"' EXIT
    bad=0
    for t in "${!picked[@]}"; do
        rm -f -- "${logs:?}"/*
        for ((i = 1; i <= times; i++)); do
            while (($(jobs -rp | wc -l) >= 4)); do wait -n || true; done
            { one "$t" >"$logs/$i.log" 2>&1 || mv -- "$logs/$i.log" "$logs/$i.failed"; } &
        done
        wait
        lost=("$logs"/*.failed)
        echo "$t: ${#lost[@]} of $times runs failed"
        if ((${#lost[@]})); then
            bad=1
            echo "--- the first failed run ---"
            cat -- "${lost[0]}"
        fi
    done
    ((${#picked[@]})) || echo "no test to repeat"
    exit "$bad"
fi

qml=(tests/tst_*.qml)
py=(tests/[!_]*.py)
if ((${#qml[@]} == 0 || ${#py[@]} == 0)); then
    echo "tests/run.sh: no tst_*.qml or no *.py found in tests/" >&2
    exit 1
fi

# more at once would starve the tests that start Quickshell
most=$(nproc)
((most <= 6)) || most=6
logs=$(mktemp -d)
trap 'rm -rf -- "$logs"' EXIT
tests=("${qml[@]}" "${py[@]}")
for t in "${tests[@]}"; do
    while (($(jobs -rp | wc -l) >= most)); do wait -n || true; done
    { one "$t" >"$logs/${t##*/}.log" 2>&1 && : >"$logs/${t##*/}.passed"; } &
done
wait

# a test passed only when it said so: one that was killed has no .passed file
failed=()
for t in "${tests[@]}"; do
    printf '\n== %s\n' "$t"
    cat -- "$logs/${t##*/}.log"
    [[ -f $logs/${t##*/}.passed ]] || failed+=("$t")
done

echo
if ((${#failed[@]})); then
    printf 'FAILED: %s\n' "${failed[@]}"
    exit 1
fi
echo "all passed: ${#qml[@]} QML files, ${#py[@]} Python tests"
