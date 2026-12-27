#!/bin/sh
# copyimage.sh FILE [--open]: put an image file on the clipboard, typed by what is in it, not by its name; with
# --open, open it with the desktop's opener instead.
#
# Used by services/Notifs.qml when a click on a notification copies or opens the file it names. The path comes
# from the app that sent the notification, so a file named .png that is no PNG (a script, a document, a web page,
# a secret) must never reach the clipboard or a handler (xdg-open picks one by content): the first bytes (PNG,
# JPEG, GIF, WebP) decide, and anything else exits 1 and does nothing. SVG is text without magic bytes and is
# neither copied nor opened. Exit 2: no file given.
# The file is opened once, into a private copy that is checked and then copied, so it cannot change in between.
# Without waiting (a FIFO put there after the test must not hang this) and no more than $limit bytes of it
# (a device has no end): a bigger file is neither copied nor opened. --open checks the copy but opens the file
# itself, so that an edit is saved where the file is; a program that swaps the file in that moment is not stopped.
limit=67108864
f=$1
[ -n "$f" ] || exit 2
[ -f "$f" ] && [ -r "$f" ] || exit 1
tmp=$(mktemp) || exit 1
trap 'rm -f -- "$tmp"' EXIT
dd if="$f" of="$tmp" bs=1M iflag=nonblock,fullblock,count_bytes count=$((limit + 1)) status=none 2>/dev/null || exit 1
[ "$(stat -c %s -- "$tmp")" -le "$limit" ] || exit 1
# one descriptor to look at, one to copy from; the name goes now, as wl-copy takes this shell's place
exec 3<"$tmp" 4<"$tmp"
rm -f -- "$tmp"
head=$(od -An -tx1 -N12 <&3 | tr -d ' \n')
case $head in
    89504e470d0a1a0a*) type=image/png ;;
    ffd8ff*) type=image/jpeg ;;
    47494638*) type=image/gif ;;
    52494646????????57454250) type=image/webp ;;
    *) exit 1 ;;
esac
[ "${2:-}" != --open ] || exec xdg-open "$f" 3<&- 4<&-
exec wl-copy --type "$type" <&4 3<&- 4<&-
