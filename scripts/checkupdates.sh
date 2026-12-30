#!/bin/sh
# Pending updates without root and without pacman-contrib: sync the repo databases into a
# private copy (what checkupdates does), then list repo and AUR upgrades.
# Output: one line "REPO <n>", "AUR <n>", then one "PKG <where> <name> <old> -> <new>" line per package.
# <where> is "<repo>/<arch>" for a repository package ("-" when the sync database does not know it) or "@aur".
# The copy lives in the user's own runtime folder, kept between runs so a sync only fetches what changed.
# Without one, a private folder for this run only: a fixed name in a shared /tmp could be made by another user first.
# One check at a time uses the copy: a lock in it, which the sync's programs inherit, so it stays held while a pacman
# of a killed check still runs. Only under that lock a left-over pacman lock (db.lck, from a killed check) is removed.
# A failed query is never shown as "nothing pending": pacman -Qu and paru -Qua exit 1 both for that and for an error,
# and an error says "error:" (LC_ALL=C keeps the word). A failed check prints nothing and exits non-zero; when only the
# AUR fails, the repository lines are printed without the "AUR" line and the exit code is non-zero.
# A hung mirror or AUR must not keep the Updates Widget on "checking": each network step (the sync, the AUR query) gets
# $limit seconds, then SIGINT, on which pacman drops its database lock (on SIGTERM it would leave the lock), and SIGKILL
# 10 s after that. On a timeout the exit code is 124.
export LC_ALL=C
limit=120
run="${XDG_RUNTIME_DIR:-}"
case $run in /*) ;; *) run= ;; esac # a relative one counts as unset (XDG Base Directory)
if [ -O "$run" ] && [ -d "$run" ]; then
    db="$run/sleepyshell-checkupdates"
    mkdir -p -- "$db"
    [ -O "$db" ] && [ -d "$db" ] && [ ! -L "$db" ] || exit 1
else
    db=$(mktemp -d) || exit 1
    trap 'rm -rf -- "$db"' EXIT
fi
exec 9>"$db/check.lock" || exit 1
flock -n 9 || exit 1
rm -f -- "$db/db.lck"
[ -e "$db/local" ] || ln -s /var/lib/pacman/local "$db/local"
# timeout's own codes: 124 when it gave up, 137 when the KILL was needed as well
timeout -s INT -k 10 "$limit" fakeroot -- pacman -Sy --dbpath "$db" --logfile /dev/null --disable-sandbox-filesystem \
    >/dev/null 2>&1
case $? in 0) ;; 124 | 137) exit 124 ;; *) exit 1 ;; esac
# $1: the exit code of a query whose stderr is in $db/err
# In a full folder the "error:" would be lost and the check would say 0. This line takes the file's first block, so a
# message after it has room; both queries add to the file.
echo "stderr of the queries:" 2>/dev/null >"$db/err" || exit 1
failed() { [ "$1" -gt 1 ] || grep -q '^error:' "$db/err"; }
repo=$(pacman -Qu --dbpath "$db" 2>>"$db/err")
failed $? && exit 1
repo=$(printf '%s\n' "$repo" | grep -v '\[ignored\]')
# 9>&-: paru does not use the copy, and nothing it leaves running may hold the lock
aur=$(timeout -s INT -k 10 "$limit" paru -Qua 2>>"$db/err" 9>&-)
status=$?
case $status in
    124 | 137) status=124 ;;
    *) if failed "$status"; then status=1; else status=0; fi ;;
esac
aur=$(printf '%s\n' "$aur" | grep -v '\[ignored\]')
echo "REPO $(printf '%s' "$repo" | grep -c .)"
[ "$status" = 0 ] && echo "AUR $(printf '%s' "$aur" | grep -c .)"
# where each repository package lives (name -> repo/arch), from the same database copy
names=$(printf '%s\n' "$repo" | awk 'NF { print $1 }')
where=
[ -n "$names" ] && where=$(printf '%s\n' "$names" | xargs pacman -Si --dbpath "$db" -- 2>/dev/null |
    awk -F' *: *' '$1 == "Repository" { r = $2 } $1 == "Name" { n = $2 } $1 == "Architecture" { print n, r "/" $2 }')
{
    # the map first, a "--" line, then the upgrades
    { printf '%s\n' "$where" "--" "$repo"; } | awk '
        $0 == "--" { upgrades = 1; next }
        !upgrades { loc[$1] = $2; next }
        NF { print "PKG", (($1 in loc) ? loc[$1] : "-"), $0 }'
    [ "$status" = 0 ] && printf '%s\n' "$aur" | awk 'NF { print "PKG @aur", $0 }'
}
exit "$status"
