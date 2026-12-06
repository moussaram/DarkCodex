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



    def test_extract_plan_accepte_delegation_et_dependances(self):
        plan = agent_engine.extract_plan(json.dumps({
            "steps": [
                {"kind": "analysis", "instruction": "inspecter"},
                {"kind": "delegate", "role": "tester", "depends_on": [1], "instruction": "préparer les tests"},
            ]
        }))
        self.assertEqual(plan["steps"][1]["role"], "tester")
        self.assertEqual(plan["steps"][1]["depends_on"], ["step-1"])

    def test_extract_plan_refuse_dependance_future(self):
        with self.assertRaises(ValueError):
            agent_engine.extract_plan(json.dumps({
                "steps": [
                    {"kind": "analysis", "instruction": "inspecter", "depends_on": [2]},
                    {"kind": "analysis", "instruction": "valider"},
                ]
            }))

    def test_extract_plan_refuse_cibles_modifiees_plusieurs_fois(self):
        with self.assertRaises(ValueError):
            agent_engine.extract_plan(json.dumps({
                "steps": [
                    {"kind": "edit", "target": "src/a.py", "instruction": "modifier"},
                    {"kind": "edit", "target": "src/a.py", "instruction": "modifier encore"},
                ]
            }))

    def test_verification_exige_une_preuve(self):
        root = Path(".").resolve()
        analysis = {"kind": "analysis"}
        self.assertEqual(agent_engine._verifier_etape(analysis, True, "", root)[0], False)
        command = {"kind": "command"}
        self.assertEqual(agent_engine._verifier_etape(command, True, "Commande terminée avec le code 0", root)[0], True)

    def test_verification_fichier_reellement_present(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "done.txt").write_text("ok", encoding="utf-8")
            step = {"kind": "create", "target": "done.txt"}
            self.assertTrue(agent_engine._verifier_etape(step, True, "écrit", root)[0])
            (root / "done.txt").unlink()
            self.assertFalse(agent_engine._verifier_etape(step, True, "écrit", root)[0])

    def test_reprise_ne_relance_pas_une_commande_interrompue(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            task_id = "abc123abc123"
            folder = root / ".darkcodex" / "tasks"
            folder.mkdir(parents=True)
            task = {
                "id": task_id,
                "project": str(root),
                "status": "running",
                "steps": [{
                    "id": "step-1", "kind": "command", "target": "python -V",
                    "instruction": "version", "title": "Commande", "status": "running",
                    "attempts": 0, "result": "",
                }],
            }
            path = folder / f"{task_id}.json"
            path.write_text(json.dumps(task), encoding="utf-8")

            class Ctx:
                cwd = root
                def note(self, message):
                    pass

            self.assertEqual(agent_engine.reprendre(task_id, Ctx()), 1)
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(saved["steps"][0]["status"], "needs_review")
            self.assertEqual(agent_engine.reprendre(task_id, Ctx()), 1)
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(saved["steps"][0]["status"], "needs_review")

if __name__ == "__main__":
    unittest.main()
