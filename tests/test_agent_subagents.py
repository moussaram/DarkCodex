import tempfile
import unittest
from pathlib import Path

from darkcodex import agent_subagents


class SubagentTests(unittest.TestCase):
    def test_roles_specialises_disponibles(self):
        roles = dict(agent_subagents.lister())
        self.assertIn("architect", roles)
        self.assertIn("developer", roles)
        self.assertIn("tester", roles)
        self.assertIn("reviewer", roles)
        self.assertIn("documenter", roles)

    def test_role_inconnu_est_signale(self):
        class FakeCtx:
            cwd = Path(".")
            def ask(self, prompt):
                raise AssertionError("L'IA ne doit pas être appelée pour un rôle inconnu")
        code, message = agent_subagents.executer("unknown", "mission", FakeCtx())
        self.assertEqual(code, 2)
        self.assertIn("Rôles disponibles", message)

    def test_liste_rapports_vide(self):
        with tempfile.TemporaryDirectory() as temp:
            self.assertEqual(agent_subagents.rapports_recents(Path(temp)), [])


if __name__ == "__main__":
    unittest.main()
