.pragma library

// What a notification says, made fit to show. Any program may send one, a browser for any web page it shows,
// so every string is cut to a length no real message needs (a 200-line title filled the screen) and loses the
// characters that change how other text is drawn. Notifs hands the text to the cards through these.

const maxTitle = 300;
const maxBody = 2000;
const maxName = 100;
const maxAction = 60;
const maxActions = 6;
const maxMenu = 200;

// C0 and C1 controls (not tab or line feed) and the bidirectional embeddings and overrides, which can print
// letters in another order than they were written. Right-to-left writing needs none of them: its direction
// comes from the letters, and the marks U+200E, U+200F and U+061C stay.
const unwanted = /[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e]/g;

function clean(s, max) {
    let out = String(s ?? "").slice(0, max);
    // not half of a character outside the basic plane
    const last = out.charCodeAt(out.length - 1);
    if (last >= 0xd800 && last <= 0xdbff)
        out = out.slice(0, -1);
    out = out.replace(/\r\n?/g, "\n").replace(unwanted, "");
    // isolates are what right-to-left programs do put around names: kept when each one is closed, else
    // all go, so none reaches into text the shell adds
    let open = 0;
    for (const c of out) {
        if (c >= "\u2066" && c <= "\u2068")
            open++;
        else if (c === "\u2069" && open-- === 0)
            break;
    }
    return open === 0 ? out : out.replace(/[\u2066-\u2069]/g, "");
}

// for a title, a name or a button: one line
function line(s, max) {
    return clean(s, max).replace(/[\t\n\u2028\u2029]+/g, " ");
}

function title(s) {
    return line(s, maxTitle);
}

function name(s) {
    return line(s, maxName);
}

function action(s) {
    return line(s, maxAction);
}

// an entry of a tray app's menu
function menu(s) {
    return line(s, maxMenu);
}

// apps send <b>/<i>/<u> even unasked (Hyprshot's saved path); dropped, not rendered
function body(s) {
    return clean(s, maxBody).replace(/<\/?[biu]>/g, "");
}

// The password prompt shows these: a caller picks part of polkit's message (the program it wants run), so the
// same characters go, and a length keeps the field on screen.
function prompt(s) {
    return clean(s, 1000);
}

// polkit's own question. A line break in the program's name pushed the end of it ("as the super user") out of sight, and
// isolates can turn a part around: breaks show as a mark, isolates go.
function message(s) {
    return prompt(s).replace(/[\u2066-\u2069]/g, "").replace(/\s*[\n\u2028\u2029]+\s*/g, " \u23ce ");
}

// the buttons of a card: every action but the default one, which is a click on the card
function buttons(actions) {
    const out = [];
    for (let i = 0; i < (actions?.length ?? 0) && out.length < maxActions; i++) {
        if (actions[i].identifier !== "default")
            out.push(actions[i]);
    }
    return out;
}
