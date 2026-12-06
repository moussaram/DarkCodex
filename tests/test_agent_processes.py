import json
import tempfile
import unittest
from pathlib import Path

from darkcodex import agent_processes


class FakeCtx:
    def __init__(self, cwd):
        self.cwd = cwd
        self.notes = []
        self.confirmed = True
    def note(self, text):
        self.notes.append(text)
    def confirm_command(self, question):
        return self.confirmed
    def confirm_always(self, question):
        return self.confirmed


class ProcessManagerTests(unittest.TestCase):
    def test_list_empty(self):
        with tempfile.TemporaryDirectory() as temp:
            self.assertEqual(agent_processes.lister(Path(temp)), [])

    def test_record_path_rejects_traversal(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(ValueError):
                agent_processes._record_path(Path(temp), "../other")

    def test_start_requires_confirmation(self):
        with tempfile.TemporaryDirectory() as temp:
            ctx = FakeCtx(Path(temp))
            ctx.confirmed = False
            self.assertEqual(agent_processes.demarrer("echo hello", ctx), 1)
            self.assertEqual(agent_processes.lister(Path(temp)), [])

    def test_start_creates_record_and_log(self):
        with tempfile.TemporaryDirectory() as temp:
            ctx = FakeCtx(Path(temp))
            code = agent_processes.demarrer("echo darkcodex", ctx)
            self.assertEqual(code, 0)
            items = agent_processes.lister(Path(temp))
            self.assertEqual(len(items), 1)
            self.assertTrue((Path(temp) / items[0]["log"]).is_file())
            self.assertEqual(items[0]["command"], "echo darkcodex")


if __name__ == "__main__":
    unittest.main()
