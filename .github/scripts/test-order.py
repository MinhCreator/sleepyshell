"""Check the kit's dispatch order (tests/common/order.py) on made-up names and times."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests/common"))
import order

NAMES = ["bar/a", "bar/b", "bar/c", "keys/a", "lock/a"]


class OrderTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.times = Path(tmp.name) / "jobs/times"

    def test_without_times_areas_take_turns(self):
        self.assertEqual(order.order(NAMES, order.load(self.times)), [0, 3, 4, 1, 2])

    def test_longest_first_then_unknown_in_turns(self):
        self.assertEqual(order.order(NAMES, {"bar/b": 5, "lock/a": 90}), [4, 1, 0, 3, 2])

    def test_every_place_once_even_for_a_name_given_twice(self):
        self.assertEqual(sorted(order.order(["bar/a", "bar/a", "keys/a"], {"bar/a": 3})), [0, 1, 2])

    def test_record_merges_and_survives_damage(self):
        order.record(self.times, ["9 bar/a", "4 bar/b"])
        order.record(self.times, ["7 bar/a"])
        self.assertEqual(order.load(self.times), {"bar/a": 7, "bar/b": 4})
        self.times.write_bytes(b"\xff\nx bar/a\n3\n6 keys/a\n")
        self.assertEqual(order.load(self.times), {"keys/a": 6})


if __name__ == "__main__":
    unittest.main()
