#!/usr/bin/env python3
"""The workflows: actions pinned by commit, no language model.

    python3 -I tests/ci_workflows.py

Reads the workflow files as text (no YAML module).
"""
import re
import unittest
from pathlib import Path

WORKFLOWS = Path(__file__).resolve().parent.parent / ".github" / "workflows"


class Workflows(unittest.TestCase):
    def test_actions_are_pinned_by_commit(self):
        for f in WORKFLOWS.glob("*.yml"):
            for use in re.findall(r"^\s*(?:- )?uses:\s*(\S+)", f.read_text(), re.M):
                self.assertRegex(use, r"@[0-9a-f]{40}$", f.name)

    def test_no_workflow_uses_a_language_model(self):
        for f in WORKFLOWS.iterdir():
            self.assertNotRegex(f.read_text(), r"(?i)claude|anthropic|openai|copilot|gemini|\bllm\b", f.name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
