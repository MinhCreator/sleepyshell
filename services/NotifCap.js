.pragma library

// Which notifications go when the history is full. `all` is oldest first, `arriving` is the one that filled it and
// always stays, `held(n)` says that n is urgent and still waits to be seen, `sender(n)` is the app's own claim.
//
// Over `max` the oldest go, but never a held one. Over `hard` held ones go too: any program may call itself urgent,
// and one that sends them in a loop grew the list without end until the shell stood still. The sender with the most
// loses its oldest first, so a flood pushes out itself before it reaches another app's message.
function leaving(all, max, hard, arriving, held, sender) {
    const gone = [];
    let over = all.length - max;
    for (let i = 0; i < all.length && over > 0; i++) {
        if (all[i] === arriving || held(all[i]))
            continue;
        gone.push(all[i]);
        over--;
    }
    const left = all.filter(n => !gone.includes(n));
    while (left.length > hard) {
        const counts = new Map();
        for (const n of left)
            counts.set(sender(n), (counts.get(sender(n)) ?? 0) + 1);
        const most = Math.max(...counts.values());
        // among equals the oldest goes; the arriving one is the newest
        const at = left.findIndex(n => n !== arriving && counts.get(sender(n)) === most);
        const i = at >= 0 ? at : left.findIndex(n => n !== arriving);
        if (i < 0)
            break;
        gone.push(left.splice(i, 1)[0]);
    }
    return gone;
}
