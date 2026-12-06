import subprocess
import tempfile
import unittest
from pathlib import Path

from darkcodex import agent_git


class FakeCtx:
    def __init__(self, cwd, confirmed=True):
        self.cwd = cwd
        self.mode = "suggest"
        self.confirmed = confirmed
        self.notes = []
    def note(self, text):
        self.notes.append(text)
    def confirm_command(self, question):
        return self.confirmed
    def confirm_always(self, question):
        return self.confirmed


class GitWorktreeTests(unittest.TestCase):
    def _repo(self, root):
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=root, check=True)
        subprocess.run(["git", "config", "user.name", "DarkCodex Tests"], cwd=root, check=True)
        (root / "README.md").write_text("test\n", encoding="utf-8")
        subprocess.run(["git", "add", "README.md"], cwd=root, check=True)
        subprocess.run(["git", "commit", "-m", "init", "-q"], cwd=root, check=True)

    def test_worktree_rejects_invalid_branch(self):
        with tempfile.TemporaryDirectory() as temp:
            ctx = FakeCtx(Path(temp))
            self.assertEqual(agent_git._worktree(["add", "../outside"], ctx), 1)
            self.assertIn("invalide", ctx.notes[-1])

    def test_worktree_add_list_remove(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._repo(root)
            ctx = FakeCtx(root)
            self.assertEqual(agent_git._worktree(["add", "feature/demo"], ctx), 0)
            target = root / ".darkcodex" / "worktrees" / "feature__demo"
            self.assertTrue((target / ".git").exists())
            self.assertEqual(agent_git._worktree(["list"], ctx), 0)
            self.assertEqual(agent_git._worktree(["remove", "feature/demo"], ctx), 0)
            self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()
