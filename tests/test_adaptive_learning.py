import tempfile
import unittest
from pathlib import Path

from darkcodex import adaptive_learning


class AdaptiveLearningTests(unittest.TestCase):
    def _record(self, root, index, success=True):
        adaptive_learning.record_step(
            root, kind="edit", role="", success=success,
            request="corriger import python", title="corriger import",
            result="fichier modifié", task_id=f"task-{index}",
            step_id="step-1", evidence="fichier cible présent",
        )

    def test_recommends_only_after_minimum_verified_observations(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._record(root, 1)
            self._record(root, 2)
            self.assertEqual(adaptive_learning.report(root)["recommended"], [])
            self._record(root, 3)
            result = adaptive_learning.report(root)
            self.assertEqual(result["recommended"][0]["strategy"], "edit:none")
            self.assertEqual(result["recommended"][0]["attempts"], 3)

    def test_does_not_recommend_low_success_rate(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._record(root, 1, True)
            self._record(root, 2, False)
            self._record(root, 3, False)
            self.assertEqual(adaptive_learning.report(root)["recommended"], [])

    def test_context_is_scoped_to_matching_experience(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for index in range(3):
                adaptive_learning.record_step(
                    root, kind="delegate", role="tester", success=True,
                    request="tests pytest python", title="tests",
                    result="tests passés", task_id=f"task-{index}",
                    step_id="step-1", evidence="rapport vérifié",
                )
            self.assertIn("delegate:tester", adaptive_learning.context_for(root, "pytest python"))
            self.assertEqual(adaptive_learning.context_for(root, "design graphique"), "")


if __name__ == "__main__":
    unittest.main()
