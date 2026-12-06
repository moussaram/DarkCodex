import json
import tempfile
import unittest
from pathlib import Path

from darkcodex import agent_engine


class AgentEngineTests(unittest.TestCase):
    def test_extract_plan_valide_et_limite(self):
        plan = agent_engine.extract_plan(
            'Voici le plan : ```json\n'
            '{"summary":"Corriger le projet","steps":['
            '{"title":"Analyser","kind":"analysis","instruction":"Lire les modules"}]}'
            '\n```'
        )
        self.assertEqual(plan["summary"], "Corriger le projet")
        self.assertEqual(plan["steps"][0]["kind"], "analysis")
        self.assertEqual(plan["steps"][0]["status"], "pending")

    def test_extract_plan_refuse_type_inconnu(self):
        with self.assertRaises(ValueError):
            agent_engine.extract_plan(
                '{"steps":[{"kind":"delete","instruction":"supprimer"}]}'
            )

    def test_extract_plan_refuse_etape_sans_cible(self):
        with self.assertRaises(ValueError):
            agent_engine.extract_plan(
                '{"steps":[{"kind":"edit","instruction":"modifier"}]}'
            )

    def test_extract_plan_refuse_plus_de_huit_etapes(self):
        steps = [
            {"kind": "analysis", "instruction": f"étape {i}"}
            for i in range(9)
        ]
        with self.assertRaises(ValueError):
            agent_engine.extract_plan(json.dumps({"steps": steps}))

    def test_safe_target_refuse_sortie_du_projet(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            root.mkdir()
            with self.assertRaises(ValueError):
                agent_engine._safe_target(root, "../outside.txt")

    def test_safe_target_accepte_chemin_interne(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            root.mkdir()
            target = agent_engine._safe_target(root, "src/main.py")
            self.assertEqual(target, root / "src" / "main.py")

    def test_safe_target_refuse_fichier_secret(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with self.assertRaises(ValueError):
                agent_engine._safe_target(root, ".env.production")
            with self.assertRaises(ValueError):
                agent_engine._safe_target(root, "credentials.json")

    def test_create_ne_remplace_pas_un_fichier_existant(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "already.py"
            target.write_text("original", encoding="utf-8")
            step = {
                "kind": "create",
                "target": "already.py",
                "instruction": "create",
                "title": "create",
            }
            class Ctx:
                cwd = root
            success, message = agent_engine._run_step(step, Ctx())
            self.assertFalse(success)
            self.assertIn("existe déjà", message)
            self.assertEqual(target.read_text(encoding="utf-8"), "original")

    def test_lister_retourne_les_missions_enregistrees(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / ".darkcodex" / "tasks"
            folder.mkdir(parents=True)
            (folder / "abc123abc123.json").write_text(
                json.dumps({"id": "abc123abc123", "status": "paused"}),
                encoding="utf-8",
            )
            self.assertEqual(agent_engine.lister(root)[0]["status"], "paused")


if __name__ == "__main__":
    unittest.main()
