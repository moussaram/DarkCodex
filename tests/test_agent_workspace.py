import tempfile
import unittest
from pathlib import Path

from darkcodex import agent_workspace


class WorkspaceTests(unittest.TestCase):
    def test_search_respects_ignored_and_secret_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            (root / "node_modules").mkdir()
            (root / "src/a.py").write_text("hello world\n", encoding="utf-8")
            (root / "node_modules/b.js").write_text("hello world\n", encoding="utf-8")
            (root / ".env").write_text("hello world\n", encoding="utf-8")
            found = agent_workspace.rechercher(root, "HELLO")
            self.assertEqual([(x["path"], x["line"]) for x in found], [("src/a.py", 1)])

    def test_search_glob_and_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.py").write_text("needle\nneedle", encoding="utf-8")
            (root / "b.md").write_text("needle", encoding="utf-8")
            self.assertEqual(len(agent_workspace.rechercher(root, "needle", "*.py", 1)), 1)

    def test_diff_apply_and_undo(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "app.py"
            target.write_text("old\n", encoding="utf-8")
            proposal = agent_workspace.preparer_diff(root, "app.py", "new\n")
            self.assertIn("-old", proposal["diff"])
            self.assertEqual(target.read_text(), "old\n")
            agent_workspace.appliquer(root, proposal["id"])
            self.assertEqual(target.read_text(), "new\n")
            agent_workspace.annuler(root, proposal["id"])
            self.assertEqual(target.read_text(), "old\n")

    def test_diff_rejects_changed_file_and_undo_preserves_later_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "app.py"
            target.write_text("old", encoding="utf-8")
            proposal = agent_workspace.preparer_diff(root, "app.py", "new")
            target.write_text("external", encoding="utf-8")
            with self.assertRaises(ValueError):
                agent_workspace.appliquer(root, proposal["id"])

    def test_tampered_transaction_cannot_escape_project(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "project"
            root.mkdir()
            target = root / "app.py"
            target.write_text("old", encoding="utf-8")
            proposal = agent_workspace.preparer_diff(root, "app.py", "new")
            transaction = root / ".darkcodex" / "transactions" / (proposal["id"] + ".json")
            data = json.loads(transaction.read_text(encoding="utf-8"))
            data["path"] = "../outside.txt"
            transaction.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(ValueError):
                agent_workspace.appliquer(root, proposal["id"])

    def test_path_traversal_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outside = Path(tmp).parent / "outside.txt"
            with self.assertRaises(ValueError):
                agent_workspace.preparer_diff(root, "../outside.txt", "bad")


if __name__ == "__main__":
    unittest.main()
