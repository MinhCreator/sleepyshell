.pragma library

// What the lock's face says on a failed check (Sleepylock.qml). PAM knows why a check failed where the lock does not:
// pam_faillock refuses even the right password after too many failures, and says so in messages before it asks for the
// password. Those messages are shown instead of "Wrong password", in PAM's own words (and language). They are outside
// text: control characters are removed and the length is bounded; SleepylockSurface draws it as plain text.
// Tested by tests/tst_lock_message.qml.

const maxMessages = 4;
const maxLength = 160;

// Control characters, line separators and the direction overrides that reorder the text around them.
const unsafe = /[\u0000-\u001f\u007f-\u009f\u061c\u200e\u200f\u2028-\u202e\u2066-\u2069]/g;

function bounded(text) {
    const chars = Array.from(text);
    return chars.length > maxLength ? chars.slice(0, maxLength - 1).join("") + "…" : text;
}

// The messages of the running check after one more from PAM. A prompt asks for something, it gives no reason.
function heard(said, message, responseRequired) {
    if (responseRequired || said.length >= maxMessages)
        return said;
    const text = message.replace(unsafe, " ").replace(/\s+/g, " ").trim();
    return text === "" ? said : said.concat(bounded(text));
}

// The text for a check that did not succeed. broken: PAM itself failed, so nothing is known about the password.
function failureText(said, broken) {
    return said.length > 0 ? bounded(said.join(" ")) : broken ? "The password could not be checked" : "Wrong password";
}
