import QtTest
import "../services/NotifGroups.js" as NotifGroups

// Which Notifications Notifs takes as repeats. Run: QT_QPA_PLATFORM=offscreen /usr/lib/qt6/bin/qmltestrunner -input tests
TestCase {
    name: "NotifGroups"

    function note(entry, app, summary, body, image, urgent) {
        return NotifGroups.key(entry, app, summary, body, image ?? "", urgent ?? false);
    }

    function test_the_same_is_one_group() {
        compare(note("e", "A", "s", "b"), note("e", "A", "s", "b"));
    }

    function test_what_differs_stays_apart_data() {
        return [
            { tag: "summary", other: note("e", "A", "t", "b") },
            { tag: "body", other: note("e", "A", "s", "c") },
            { tag: "program", other: note("f", "B", "s", "b") },
            { tag: "desktop entry only", other: note("f", "A", "s", "b") },
            { tag: "app name only", other: note("e", "B", "s", "b") },
            { tag: "image", other: note("e", "A", "s", "b", "/tmp/x.png") },
            { tag: "urgency", other: note("e", "A", "s", "b", "", true) }
        ];
    }
    function test_what_differs_stays_apart(data) {
        verify(note("e", "A", "s", "b") !== data.other);
    }

    // the parts cannot run into each other
    function test_parts_are_kept_apart() {
        verify(NotifGroups.key("", "ab", "c", "", "", false) !== NotifGroups.key("", "a", "bc", "", "", false));
    }

    function test_program_needs_a_name() {
        compare(NotifGroups.program("", ""), "");
        compare(NotifGroups.program(undefined, "notify-send"), "");
        verify(NotifGroups.program("e", "") !== "");
        verify(NotifGroups.program("", "A") !== "");
        verify(NotifGroups.program("e", "A") !== NotifGroups.program("", "A"));
    }

    function test_mute_ends_on_time_and_holds_one_program() {
        const a = NotifGroups.program("", "A");
        const b = NotifGroups.program("", "B");
        const mutes = NotifGroups.withMute({}, a, "A", 1000);
        verify(NotifGroups.muted(mutes, a, 0));
        verify(NotifGroups.muted(mutes, a, 999));
        verify(!NotifGroups.muted(mutes, a, 1000));
        verify(!NotifGroups.muted(mutes, b, 0));
        verify(!NotifGroups.muted(mutes, "", 0));
    }

    function test_a_name_of_spaces_is_none() {
        compare(NotifGroups.program("", "  \u200b\t "), "");
        compare(NotifGroups.program(" ", " notify-send "), "");
        compare(NotifGroups.shown("  Mail\n app "), "Mail app");
    }

    function test_ended_mutes_are_dropped() {
        const mutes = NotifGroups.withMute(NotifGroups.withMute({}, "a", "A", 1000), "b", "B", 2000);
        verify(NotifGroups.running(mutes, 999) === mutes);
        compare(Object.keys(NotifGroups.running(mutes, 1000)), ["b"]);
        compare(Object.keys(NotifGroups.running(mutes, 2000)), []);
        compare(Object.keys(NotifGroups.without(mutes, "a")), ["b"]);
    }
}
