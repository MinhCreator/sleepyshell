import QtQuick
import QtTest
import "../services/NotifCap.js" as NotifCap

// What leaves the history when it is full (services/NotifCap.js): urgent ones that still wait stay, up to a limit.
TestCase {
    name: "NotifCap"

    function make(n, app, urgent) {
        return Array.from({ length: n }, (_, i) => ({ app: app, urgent: urgent, i: i }));
    }
    function run(all) {
        const gone = NotifCap.leaving(all, 100, 200, all[all.length - 1], n => n.urgent, n => n.app);
        return { gone: gone, left: all.filter(n => !gone.includes(n)) };
    }

    function test_below_the_limit_nothing_goes() {
        compare(run(make(100, "a", false)).gone.length, 0);
    }
    function test_the_oldest_goes_first() {
        const all = make(101, "a", false);
        const r = run(all);
        compare(r.gone.length, 1);
        verify(r.gone[0] === all[0]);
    }
    function test_an_urgent_one_that_waits_stays() {
        const all = make(1, "phone", true).concat(make(100, "a", false));
        const r = run(all);
        compare(r.left.length, 100);
        verify(r.left.includes(all[0]));
    }
    function test_a_flood_of_urgent_ones_is_bounded_and_spares_others() {
        const phone = make(3, "phone", true);
        const r = run(phone.concat(make(600, "flood", true)));
        compare(r.left.length, 200);
        verify(phone.every(n => r.left.includes(n)));
    }
    function test_a_flood_under_many_names_is_bounded_and_keeps_the_newest() {
        const all = Array.from({ length: 1000 }, (_, i) => ({ app: "x" + i, urgent: true }));
        const r = run(all);
        compare(r.left.length, 200);
        verify(r.left.includes(all[999]));
    }

    function test_the_oldest_heavy_ones_go() {
        const all = Array.from({ length: 50 }, (_, i) => ({ i: i, big: i % 2 === 0 }));
        const gone = NotifCap.heavy(all, 20, all[49], n => n.big);
        compare(gone.map(n => n.i).join(" "), "0 2 4 6 8");
        compare(NotifCap.heavy(all, 30, all[49], n => n.big).length, 0);
        verify(!NotifCap.heavy(all, 0, all[48], n => n.big).includes(all[48]));
    }
}
