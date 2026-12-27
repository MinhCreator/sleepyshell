import QtQuick
import QtTest
import "../services/NotifText.js" as NotifText

// What a notification says is cut to length and loses the characters that redraw other text.
TestCase {
    name: "NotifText"

    function test_lengths() {
        const long = "x".repeat(100000);
        compare(NotifText.title(long).length, 300);
        compare(NotifText.name(long).length, 100);
        compare(NotifText.action(long).length, 60);
        compare(NotifText.body(long).length, 2000);
        compare(NotifText.menu(long).length, 200);
        compare(NotifText.menu("Quit\n\u202enow"), "Quit now");
        // not cut inside a character
        compare(NotifText.action("x".repeat(59) + "\ud83d\ude00"), "x".repeat(59));
    }

    function test_one_line() {
        compare(NotifText.title("a\nb\r\n\nc\u2028d\te"), "a b c d e");
        compare(NotifText.body("a\nb\r\nc"), "a\nb\nc");
    }

    function test_controls() {
        compare(NotifText.title("a\x00\x07\x1b\x7f\x9fb"), "ab");
        compare(NotifText.title("\u202a\u202b\u202c\u202d\u202egpj.exe"), "gpj.exe");
        compare(NotifText.body("<b>bold</b> \u202etxt"), "bold txt");
    }

    function test_right_to_left_text_stays() {
        const hebrew = "\u05e9\u05dc\u05d5\u05dd \u2068Firefox\u2069 (2)\u200f";
        compare(NotifText.title(hebrew), hebrew);
        compare(NotifText.title("\u0645\u0631\u062d\u0628\u0627 \u200c\u200d"), "\u0645\u0631\u062d\u0628\u0627 \u200c\u200d");
    }

    function test_open_isolates_go() {
        compare(NotifText.name("a\u2067b"), "ab");
        compare(NotifText.name("a\u2069b\u2066c"), "abc");
    }

    function test_buttons() {
        const all = [{ identifier: "default" }];
        for (let i = 0; i < 50; i++)
            all.push({ identifier: "a" + i });
        const shown = NotifText.buttons(all);
        compare(shown.length, 6);
        compare(shown[0].identifier, "a0");
        compare(NotifText.buttons(undefined).length, 0);
    }

    function test_a_question_shows_its_end() {
        const said = NotifText.message("Authentication is needed to run `a" + "\n".repeat(200) + "\u2067b\u2069' as the super user");
        compare(said, "Authentication is needed to run `a \u23ce b' as the super user");
    }
}
