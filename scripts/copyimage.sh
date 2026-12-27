#!/bin/sh
# copyimage.sh FILE: put an image file on the clipboard, typed by what is in it, not by its name.
#
# Used by services/Notifs.qml when a click on a screenshot notification copies the file. The path comes from
# the app that sent the notification, so a file named .png that is no PNG (a script, a document, a secret)
# must never reach the clipboard: the first bytes (PNG, JPEG, GIF, WebP) decide, and anything else exits 1
# and copies nothing. SVG is text without magic bytes and is not copied. Exit 2: no file given.
f=$1
[ -n "$f" ] || exit 2
[ -f "$f" ] && [ -r "$f" ] || exit 1
head=$(od -An -tx1 -N12 "$f" | tr -d ' \n')
case $head in
    89504e470d0a1a0a*) type=image/png ;;
    ffd8ff*) type=image/jpeg ;;
    47494638*) type=image/gif ;;
    52494646????????57454250) type=image/webp ;;
    *) exit 1 ;;
esac
exec wl-copy --type "$type" < "$f"
