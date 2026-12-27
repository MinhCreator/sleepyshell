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
}
