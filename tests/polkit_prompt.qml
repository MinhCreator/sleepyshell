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

        console.log("POLKITTEST " + (failures.length ? "FAIL " + failures.join("; ") : "PASS"));
        Qt.quit();
    }
}
