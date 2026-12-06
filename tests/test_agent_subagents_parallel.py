import tempfile
import threading
import time
import unittest
from pathlib import Path

from darkcodex import agent_subagents


class ParallelSubagentTests(unittest.TestCase):
    def test_team_runs_roles_concurrently_and_collects_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            lock = threading.Lock()
            active = 0
            peak = 0
            class FakeCtx:
                cwd = Path(tmp)
                def note(self, message=""):
                    pass
                def ask(self, prompt):
                    nonlocal active, peak
                    with lock:
                        active += 1
                        peak = max(peak, active)
                    time.sleep(0.04)
                    with lock:
                        active -= 1
                    return 0, "analyse terminée"
            code = agent_subagents.equipe("mission test", FakeCtx(), max_workers=3)
            self.assertEqual(code, 0)
            self.assertGreater(peak, 1)
            self.assertLessEqual(peak, 3)
            reports = agent_subagents.rapports_recents(Path(tmp), limit=10)
            self.assertEqual(len([p for p in reports if p.name.endswith("-team.md")]), 1)

    def test_invalid_worker_count_is_bounded(self):
        with tempfile.TemporaryDirectory() as tmp:
            class FakeCtx:
                cwd = Path(tmp)
                def note(self, message=""):
                    pass
                def ask(self, prompt):
                    return 0, "ok"
            self.assertEqual(agent_subagents.equipe("mission", FakeCtx(), max_workers=99), 0)


if __name__ == "__main__":
    unittest.main()
