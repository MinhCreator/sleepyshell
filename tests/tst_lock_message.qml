import QtTest
import "../sleepylock/LockMessage.js" as LockMessage

// What the lock's face says on a failed check. Run: QT_QPA_PLATFORM=offscreen /usr/lib/qt6/bin/qmltestrunner -input tests
// The PAM messages here are pam_faillock's and pam_unix's own words; no PAM and no lock are needed.
TestCase {
    id: testCase
    name: "LockMessage"

    readonly property string locked: "The account is locked due to 3 failed logins."
    readonly property string minutes: "(10 minutes left to unlock)"

    function info(text) {
        return { text: text, prompt: false };
    }
    function prompt(text) {
        return { text: text, prompt: true };
    }

    // the face's text after a failed check in which PAM sent these messages
    function face(messages) {
        let said = [];
        for (const m of messages)
            said = LockMessage.heard(said, m.text, m.prompt);
        return LockMessage.failureText(said);
    }

    function test_face_data() {
        const long = "x".repeat(500);
        return [
            { tag: "PAM says nothing", messages: [], shown: "Wrong password" },
            { tag: "only the password prompt", messages: [prompt("Password: ")], shown: "Wrong password" },
            { tag: "a locked account, as pam_faillock sends it", messages: [info(locked), info(minutes), prompt("Password: ")],
                shown: locked + " " + minutes },
            { tag: "locked with no unlock time", messages: [info(locked), prompt("Password: ")], shown: locked },
            { tag: "an empty message", messages: [info(""), info(" \n\t ")], shown: "Wrong password" },
            { tag: "control characters", messages: [info("a\u0000b\u001b[31mc\r\nd\te\u007ff\u009bg")], shown: "a b [31mc d e f g" },
            { tag: "direction overrides and line separators", messages: [info("a\u202eb\u2066c\u2028d\u200fe")], shown: "a b c d e" },
            { tag: "one bounded length", messages: [info(long)], shown: "x".repeat(159) + "…" },
            { tag: "bounded over many messages", messages: [info(long), info(long), info(long)], shown: "x".repeat(159) + "…" }
        ];
    }
    function test_face(row) {
        compare(face(row.messages), row.shown);
    }

    function test_brokenPam() {
        compare(LockMessage.failureText([], true), "The password could not be checked");
        compare(LockMessage.failureText([locked], true), locked);
    }

    // a module that talks without end must not grow the list without end
    function test_keptMessagesAreBounded() {
        let said = [];
        for (let i = 0; i < 100; i++)
            said = LockMessage.heard(said, "line " + i, false);
        compare(said.length, 4);
        compare(said[0], "line 0");
    }
}
