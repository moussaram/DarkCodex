import json
import tempfile
import unittest
from pathlib import Path

from darkcodex import agent_hooks


class HooksTests(unittest.TestCase):
    def test_add_and_list_hook(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = agent_hooks.ajouter("before_command", "echo before", root)
            self.assertTrue(path.is_file())
            self.assertEqual(agent_hooks.afficher(root), [("before_command", "echo before")])

    def test_reject_unknown_event(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(ValueError):
                agent_hooks.ajouter("unknown", "echo x", Path(temp))

    def test_reject_duplicate_hook(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            agent_hooks.ajouter("after_command", "echo done", root)
            with self.assertRaises(ValueError):
                agent_hooks.ajouter("after_command", "echo done", root)

    def test_run_hook_requires_confirmation(self):
        class Ctx:
            cwd = Path(".")
            def confirm_command(self, question):
                return False
            def note(self, message):
                pass
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            agent_hooks.ajouter("before_command", "echo must-not-run", root)
            ctx = Ctx()
            ctx.cwd = root
            self.assertFalse(agent_hooks.executer("before_command", ctx))


if __name__ == "__main__":
    unittest.main()
