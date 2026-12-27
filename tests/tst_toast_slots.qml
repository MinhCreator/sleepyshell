import QtTest
import "../sleepybar/widgets/notifications/ToastSlots.js" as ToastSlots

// The toast rules of NotifPopups. Run: QT_QPA_PLATFORM=offscreen /usr/lib/qt6/bin/qmltestrunner -input tests
// A toast is a word here, newest first; one that starts with "u" is urgent.
TestCase {
    id: testCase
    name: "ToastSlots"

    function isUrgent(n) {
        return n[0] === "u";
    }

    function test_onScreen_data() {
        return [
            { tag: "the newest four normal ones", toasts: "n5 n4 n3 n2 n1", max: 4, held: "", shown: "n5 n4 n3 n2", gone: "n1" },
            { tag: "one slot stays free for a normal one", toasts: "n1 u4 u3 u2 u1", max: 4, held: "", shown: "n1 u4 u3 u2", gone: "" },
            { tag: "urgent ones take every slot alone", toasts: "u5 u4 u3 u2 u1", max: 4, held: "", shown: "u5 u4 u3 u2", gone: "" },
            { tag: "a single slot is the urgent one's", toasts: "n1 u1", max: 1, held: "", shown: "u1", gone: "n1" },
            { tag: "the one under the pointer stays", toasts: "n5 n4 n3 n2 n1", max: 4, held: "n1", shown: "n5 n4 n3 n1", gone: "n2" }
        ];
    }
    function test_onScreen(row) {
        const list = words => words === "" ? [] : words.split(" ");
        const toasts = list(row.toasts), held = list(row.held);
        const shown = ToastSlots.kept(toasts, row.max, held, testCase.isUrgent);
        compare(shown.join(" "), row.shown);
        compare(ToastSlots.leaving(toasts, shown, held, testCase.isUrgent).join(" "), row.gone);
    }

    function test_small_data() {
        return [
            { tag: "all fit as cards", toasts: "n4 n3 n2 n1", arrivals: "", rows: "", pills: "", over: "" },
            { tag: "past the cards: lines", toasts: "n6 n5 n4 n3 n2 n1", arrivals: "", rows: "n2 n1", pills: "", over: "" },
            { tag: "past the lines: pills, the oldest last", toasts: "n9 n8 n7 n6 n5 n4 n3 n2 n1", arrivals: "", rows: "n5 n4 n3", pills: "n2 n1", over: "" },
            { tag: "past the pills: only counted", toasts: "n11 n10 n9 n8 n7 n6 n5 n4 n3 n2 n1", arrivals: "", rows: "n7 n6 n5", pills: "n4 n3 n2", over: "n1" },
            { tag: "a waiting urgent one comes first", toasts: "n3 n2 n1 u4 u3 u2 u1", arrivals: "", rows: "u1 n2 n1", pills: "", over: "" },
            { tag: "arrivals join at the end", toasts: "n5 n4 n3 n2 n1", arrivals: "n6 n7 n8", rows: "n1 n6 n7", pills: "n8", over: "" }
        ];
    }
    function test_small(row) {
        const list = words => words === "" ? [] : words.split(" ");
        const toasts = list(row.toasts);
        const small = ToastSlots.small(toasts, ToastSlots.kept(toasts, 4, [], testCase.isUrgent), list(row.arrivals), 3, 3, testCase.isUrgent);
        compare(small.rows.join(" "), row.rows);
        compare(small.pills.join(" "), row.pills);
        compare(small.over.join(" "), row.over);
    }

    // the stack after these toasts arrived one by one, with four slots
    function arrive(words) {
        let shown = [], pushedOut = [];
        const listed = [];
        for (const n of words.split(" ")) {
            listed.unshift(n);
            const toasts = [n, ...shown];
            shown = ToastSlots.kept(toasts, 4, [], testCase.isUrgent);
            pushedOut = ToastSlots.pushedOut(pushedOut, ToastSlots.leaving(toasts, shown, [], testCase.isUrgent), listed, shown);
        }
        return { shown: shown, pushedOut: pushedOut, listed: listed };
    }

    function test_pillCountsTheFifthToast() {
        compare(arrive("n1 n2 n3 n4").pushedOut.length, 0);
        compare(arrive("n1 n2 n3 n4 n5").pushedOut.length, 1);
    }

    function test_pillAddsUpLaterOnes() {
        compare(arrive("n1 n2 n3 n4 n5 n6 n7 n8").pushedOut.length, 4);
    }

    function test_pillStartsAgainAfterTheLastToast() {
        const stack = arrive("n1 n2 n3 n4 n5");
        compare(ToastSlots.pushedOut(stack.pushedOut, [], stack.listed, []).length, 0);
    }

    function test_pillDropsOneDismissedInTheList() {
        const stack = arrive("n1 n2 n3 n4 n5 n6");
        const listed = stack.listed.filter(n => n !== "n1");
        compare(ToastSlots.pushedOut(stack.pushedOut, [], listed, stack.shown).join(" "), "n2");
    }

    function test_pillDropsOneThatIsBackOnScreen() {
        const stack = arrive("n1 n2 n3 n4 n5");
        compare(ToastSlots.pushedOut(stack.pushedOut, ["n2"], stack.listed, ["n1", "n5", "n4", "n3"]).join(" "), "n2");
    }

    function test_pillLeavesWaitingUrgentOnesToTheirOwnCount() {
        const stack = arrive("u1 u2 u3 u4 n1 n2 n3");
        compare(stack.shown.filter(n => testCase.isUrgent(n)).length, 3);
        compare(stack.pushedOut.join(" "), "n1 n2");
    }
}
