import QtTest
import "../services/Toml.js" as Toml

// A sleepysettings.toml copied from someone else must not freeze the bar, which parses it on its own thread.
// Run: QT_QPA_PLATFORM=offscreen /usr/lib/qt6/bin/qmltestrunner -input tests
TestCase {
    name: "TomlHostile"

    // the bound is far above what a linear parser needs (well under a second) and far below what a quadratic one takes
    function parsed(text) {
        const start = Date.now();
        const r = Toml.parse(text);
        const ms = Date.now() - start;
        verify(ms < 8000, "parsing took " + ms + " ms");
        return r;
    }

    function test_manyKeys() {
        let text = "";
        for (let i = 0; i < 12000; i++)
            text += "k" + i + " = 1\n";
        const r = parsed(text);
        verify(r.ok);
        compare(r.sections[0].entries.length, 12000);
        compare(r.sections[0].entries[11999].line, 12000);
    }

    function test_longRunOfSpacesInAComment() {
        const r = parsed("# a" + " ".repeat(150000) + "b  \nk = 1\n");
        verify(r.ok);
        compare(r.sections[0].entries[0].comments[0].length, 150002);
    }

    function test_twiceInASectionIsStillRefused() {
        compare(Toml.parse("a = 1\n[s]\na = 2\n").ok, true);
        compare(Toml.parse("[s]\n__proto__ = 1\n__proto__ = 2\n").ok, false);
        compare(Toml.parse("constructor = 1\ntoString = 2\n").ok, true);
    }

    // the comment block of the file's top must not become the first key's own comment, or each save adds one more copy
    function test_aKeyAboveTheFirstSectionKeepsItsComments() {
        const write = e => Toml.serialise([{ name: "", comment: ["head"], keepEmpty: true, entries: [e] }]);
        const text = write({ key: "mine", value: 1, comment: ["own"] });
        const read = Toml.parse(text).sections[0].entries[0];
        compare(read.comments, ["own"]);
        compare(write({ key: "mine", value: read.value, comment: read.comments }), text);
        compare(Toml.parse(write({ key: "mine", value: 1, comment: [] })).sections[0].entries[0].comments, []);
    }

    function test_manyKeysAreWrittenFast() {
        const entries = [];
        for (let i = 0; i < 40000; i++)
            entries.push({ key: "k" + i, value: 1, comment: ["c"] });
        const start = Date.now();
        const text = Toml.serialise([{ name: "s", entries: entries }]);
        const ms = Date.now() - start;
        verify(ms < 8000, "writing took " + ms + " ms");
        compare(text.split("\n").length, 3 * 40000 + 1);
    }

    // an object is written as JSON text, also when it has a key called length
    function test_anObjectWithALengthIsNoList() {
        compare(Toml.plain({ length: 0 }), false);
        compare(Toml.plain([]), true);
        compare(Toml.plain([1, "a"]), true);
    }
}
