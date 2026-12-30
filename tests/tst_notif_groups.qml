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
}
