"""Check the kit's checksum coverage using synthetic files only."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests/common"))
import guard


class GuardTest(unittest.TestCase):
    def test_guard_coverage(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            watched = ["shell.qml", "services/README.md", ".hidden", "sleepysettings.toml"]
            ignored = ["README.md", "tests/run/log", ".git/HEAD", "sub/.agents/tree"]
            for name in watched + ignored:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("before")
            (root / "alias").symlink_to(root / "shell.qml")
            (root / "loop").symlink_to(root)
            with patch.object(guard, "TARGETS", [root]):
                before = guard.sums()
                self.assertEqual(set(before), {str(root / name) for name in watched})
                (root / "tests/run/log").write_text("ignored")
                self.assertEqual(before, guard.sums())
                (root / "sleepysettings.toml").write_text("changed")
                (root / "new.qml").touch()
                (root / "shell.qml").unlink()
                after = guard.sums()
                self.assertNotEqual(before[str(root / "sleepysettings.toml")],
                                    after[str(root / "sleepysettings.toml")])
                self.assertIn(str(root / "new.qml"), after)
                self.assertNotIn(str(root / "shell.qml"), after)


if __name__ == "__main__":
    unittest.main()
