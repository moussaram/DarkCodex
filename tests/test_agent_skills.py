import tempfile
import unittest
from pathlib import Path
from unittest import mock

from darkcodex import agent_skills


class SkillTests(unittest.TestCase):
    def test_create_list_show(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(Path, "home", return_value=Path(temp) / "home"):
            root = Path(temp) / "project"
            root.mkdir()
            created = agent_skills.creer("python-api", root, "Conventions API")
            self.assertTrue(created.is_file())
            self.assertEqual(agent_skills.lister(root)[0]["name"], "python-api")
            ok, content = agent_skills.lire("python-api", root)
            self.assertTrue(ok)
            self.assertIn("Conventions API", content)

    def test_create_rejects_duplicate(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(Path, "home", return_value=Path(temp) / "home"):
            root = Path(temp) / "project"
            root.mkdir()
            agent_skills.creer("tests", root)
            with self.assertRaises(FileExistsError):
                agent_skills.creer("tests", root)

    def test_rejects_path_traversal_skill_name(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(ValueError):
                agent_skills.chemin("../secret", Path(temp))

    def test_missing_skill_is_reported(self):
        with tempfile.TemporaryDirectory() as temp:
            ok, message = agent_skills.lire("missing", Path(temp))
            self.assertFalse(ok)
            self.assertIn("introuvable", message)


if __name__ == "__main__":
    unittest.main()
