import QtQuick
import Quickshell
import qs.sleepybar.popups.polkit

// The harness of tests/polkit_prompt.py, which copies it as shell.qml into a throwaway shell folder, with a
// stand-in for the agent: the flows below are what Quickshell's AuthFlow shows the prompt.
// The linter cannot find the "qs" modules, so it takes every use of them for an unknown name:
// qmllint disable
ShellRoot {
    id: t

    property var failures: []
    property var submitted: []

    function check(ok, what) {
        if (!ok)
            failures.push(what);
    }

    component Flow: QtObject {
        property string message: "Authentication is needed"
        property string actionId: "org.example.action"
        property string inputPrompt: "Password: "
        property string supplementaryMessage: ""
        property bool supplementaryIsError: false
        property bool isResponseRequired: true
        property bool responseVisible: false
        property bool isCompleted: false
        signal authenticationFailed
        function submit(text) {
            t.submitted.push([actionId, text]);
        }
        function cancelAuthenticationRequest() {
        }
    }

    Flow {
        id: first
        actionId: "org.example.first"
    }
    Flow {
        id: second
        actionId: "org.example.second"
    }

    PolkitPrompt {
        id: prompt
    }

    Component.onCompleted: Qt.callLater(run)

    function run() {
        const agent = prompt.testAgent;
        const field = prompt.testField;

        agent.flow = first;
        field.text = "half-typed";
        // another request takes its place while the window stays up
        agent.flow = second;
        check(field.text === "", "a half-typed password stayed for the next request");
        field.accepted();
        check(submitted.every(s => s[1] === ""), "it was submitted: " + JSON.stringify(submitted));

        // PAM explains a refusal in more than one message (faillock: why, then for how long); the flow holds
        // only the last
        agent.flow = first;
        first.supplementaryMessage = "The account is locked due to 3 failed logins.";
        first.supplementaryMessage = "(10 minutes left to unlock)";
        const shownText = () => texts(prompt.testCard, []).map(x => x.text).join("|");
        check(shownText().indexOf("The account is locked due to 3 failed logins.\n(10 minutes left to unlock)") >= 0,
              "the first line of the reason was lost: " + shownText());
        agent.flow = second;
        check(shownText().indexOf("locked") < 0, "one request's reason shows on the next");

        // a caller chooses much of the message (a program's path), so neither text may push the field away
        second.message = "Run /tmp/\u202e" + "x".repeat(5000) + "\n".repeat(200) + "end";
        second.actionId = "a".repeat(5000);
        second.supplementaryMessage = "why\n".repeat(200);
        Qt.callLater(() => Qt.callLater(() => {
            const card = prompt.testCard;
            const bottom = field.mapToItem(card, 0, field.height).y;
            check(card.height <= 500, "the card is " + card.height + " high");
            check(bottom <= card.height, "the field is outside the card");
            for (const text of texts(card, [])) {
                check(text.mapToItem(card, 0, 0).x + text.width <= card.width, "a line is wider than the card: " + text.text.slice(0, 20));
                check(text.text.indexOf("\u202e") < 0, "an override character is shown");
            }
            finish();
        }));
    }

    function texts(item, out) {
        if (item instanceof Text && item.visible)
            out.push(item);
        for (const c of item.children)
            texts(c, out);
        return out;
    }

    function finish() {
        console.log("POLKITTEST " + (failures.length ? "FAIL " + failures.join("; ") : "PASS"));
        Qt.quit();
    }
}
