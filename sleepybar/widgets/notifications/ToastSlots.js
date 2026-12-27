.pragma library

// Which toasts are on screen and which the pill counts, for NotifPopups. Lists are newest first; isUrgent is Notifs.isUrgent.

// Urgent toasts get the slots first, all but one while a normal toast is there: they have no timeout, so enough of
// them hid every new one. The urgent one that gives way waits, and comes back when the normal one goes. The other
// slots go to the toasts under the pointer (held), then to the newest others. With a single slot (toastMax 1) the
// urgent one has it.
function kept(admitted, max, held, isUrgent) {
    const spare = max > 1 && admitted.some(n => !isUrgent(n)) ? 1 : 0;
    const crit = admitted.filter(n => isUrgent(n)).slice(0, max - spare);
    const hov = admitted.filter(n => held.includes(n) && !crit.includes(n)).slice(0, Math.max(0, max - crit.length));
    const rest = admitted.filter(n => !crit.includes(n) && !hov.includes(n)).slice(0, Math.max(0, max - crit.length - hov.length));
    return admitted.filter(n => crit.includes(n) || hov.includes(n) || rest.includes(n));
}

// The small end of the chain: the toasts without a slot (urgent ones first, so they are not the ones that go), then
// `arrivals`, the ones that came during a hover, oldest first. The first `rows` are one line each, the next `pills` are
// pills, and `over` is what does not fit. Arrivals only join at the end, so nothing under the pointer moves.
function small(admitted, kept, arrivals, rows, pills, isUrgent) {
    const rest = admitted.filter(n => !kept.includes(n));
    const chain = [...rest.filter(n => isUrgent(n)), ...rest.filter(n => !isUrgent(n)), ...arrivals];
    return { rows: chain.slice(0, rows), pills: chain.slice(rows, rows + pills), over: chain.slice(rows + pills) };
}

// The normal toasts that are not on screen in any size: they leave the toasts and stay in the bell's list. Kept waiting off screen they
// had no timer and came back much later, long after they were new. Urgent ones wait for a free slot instead.
function leaving(admitted, shown, held, isUrgent) {
    return admitted.filter(n => !shown.includes(n) && !isUrgent(n) && !held.includes(n));
}

// The normal toasts that lost their slot, for the count in the pill: `before` plus the ones leaving now. One that was
// dismissed in the bell's list or is back on screen no longer counts, and the count starts again after the last toast.
function pushedOut(before, leaving, listed, shown) {
    return shown.length === 0 ? [] : [...before, ...leaving].filter(n => listed.includes(n) && !shown.includes(n));
}
