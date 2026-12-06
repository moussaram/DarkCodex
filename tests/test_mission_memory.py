import tempfile
import unittest
from pathlib import Path

from darkcodex import mission_memory


class MissionMemoryTests(unittest.TestCase):
    def test_persists_and_searches_validated_solutions(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            saved = mission_memory.record_event(
                root, "solution", "validated", "Correction dépendance Python",
                "La mise à jour de la dépendance corrige le test d'import.",
                task_id="abc123", step_id="step-1", evidence="Suite de tests réussie.",
            )
            self.assertTrue(saved)
            results = mission_memory.search(root, "dépendance Python")
            self.assertEqual(len(results), 1)
            self.assertEqual(results[0]["outcome"], "validated")
            self.assertIn("tests réussie", results[0]["evidence"])

    def test_deduplicates_same_experience(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            args = (root, "error", "observed", "Erreur réseau", "Timeout du service")
            self.assertTrue(mission_memory.record_event(*args, task_id="task1"))
            self.assertFalse(mission_memory.record_event(*args, task_id="task1"))
            self.assertEqual(len(mission_memory.recent(root)), 1)

    def test_rejects_unknown_categories_and_outcomes(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(ValueError):
                mission_memory.record_event(Path(temp), "guess", "true", "x", "y")
            with self.assertRaises(ValueError):
                mission_memory.record_event(Path(temp), "solution", "observed", "x", "y")

    def test_redacts_credentials_before_persistence(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            mission_memory.record_event(
                root, "error", "observed", "Erreur de configuration",
                "api_key=sk-test-very-secret Bearer abc.def.ghi",
            )
            stored = mission_memory.recent(root)[0]["content"]
            self.assertNotIn("sk-test-very-secret", stored)
            self.assertNotIn("abc.def.ghi", stored)
            self.assertIn("[SECRET REDACTED]", stored)

    def test_context_only_returns_approved_experience(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            mission_memory.record_event(root, "error", "observed", "Échec test", "Cette erreur ne doit pas être donnée comme solution.")
            mission_memory.record_event(root, "solution", "validated", "Test validé", "Cette solution a passé les tests.", evidence="exit code 0")
            context = mission_memory.context_for(root, "test validé")
            self.assertIn("solution/validated", context)
            self.assertNotIn("error/observed", context)

    def test_error_is_marked_resolved_after_successful_retry(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            mission_memory.record_event(
                root, "error", "observed", "Commande de test",
                "La commande a échoué avec le code 1.",
                task_id="task-1", step_id="step-2",
            )
            resolved = mission_memory.resolve_step_errors(
                root, "task-1", "step-2", "La commande a réussi après correction.",
                "Code de sortie 0.",
            )
            self.assertTrue(resolved)
            self.assertTrue(any(
                item["category"] == "error" and item["outcome"] == "resolved"
                for item in mission_memory.recent(root)
            ))

    def test_stats_group_categories(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            mission_memory.record_event(root, "decision", "approved", "Plan", "Plan approuvé.")
            self.assertEqual(mission_memory.stats(root), {"decision": 1})


if __name__ == "__main__":
    unittest.main()
