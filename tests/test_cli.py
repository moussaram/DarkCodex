import os
import tempfile
import unittest
from unittest import mock
from pathlib import Path

from darkcodex.cli import Store, config_timeout, darkcodex_api_answer, project_files
from darkcodex import agent_fichiers, langues, memory, security
from darkcodex import cli


class ConversationIntentTests(unittest.TestCase):
    def test_recognizes_presence_check_with_informal_vocative(self):
        self.assertTrue(cli.is_presence_check("Pote tu es là ?"))
        self.assertTrue(cli.is_presence_check("Mon pote, t'es là ?"))
        self.assertTrue(cli.is_presence_check("Tu m'entends ?"))

    def test_presence_check_is_lightweight_but_real_question_is_not(self):
        self.assertTrue(cli.is_lightweight_conversation("Pote tu es là ?"))
        self.assertTrue(cli.is_lightweight_conversation("Bonjour"))
        self.assertFalse(cli.is_lightweight_conversation("Tu es là ? Aide-moi à corriger mon code."))


class StoreTests(unittest.TestCase):
    def test_memory_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            with Store(Path(tmp) / "db.sqlite") as store:
                store.add_memory("lang", "fr", "pref")
                rows = store.search_memories("lang")
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["value"], "fr")


class ProjectFilesTests(unittest.TestCase):
    def test_ignores_node_modules(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.py").write_text("print('ok')")
            os.makedirs(root / "node_modules", exist_ok=True)
            (root / "node_modules" / "x.js").write_text("bad")
            files = [p.relative_to(root).as_posix() for p in project_files(root, 10)]
            self.assertIn("a.py", files)
            self.assertNotIn("node_modules/x.js", files)


class ApiProviderTests(unittest.TestCase):
    def test_config_timeout_has_minimum(self):
        self.assertEqual(config_timeout({"api_timeout_seconds": "2"}), 30)
        self.assertEqual(config_timeout({"api_timeout_seconds": "1200"}), 1200)

    def test_darkcodex_api_answer_uses_direct_api(self):
        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return b'{"candidates":[{"content":{"parts":[{"text":"ok"}]}}]}'

        config = {
            "model": "gemini-2.5-flash",
            "api_key_env": "DARKCODEX_API_KEY",
            "api_timeout_seconds": 1200,
        }
        with mock.patch.dict(os.environ, {"DARKCODEX_API_KEY": "test-key"}):
            with mock.patch("urllib.request.urlopen", return_value=FakeResponse()) as urlopen:
                code, output = darkcodex_api_answer("hello", config)

        self.assertEqual(code, 0)
        self.assertEqual(output, "ok")
        request = urlopen.call_args.args[0]
        self.assertIn("/models/gemini-2.5-flash:generateContent", request.full_url)
        self.assertTrue(request.headers["X-goog-api-key"])


class ApiTransportTests(unittest.TestCase):
    def test_server_api_bypasses_implicit_system_proxy_by_default(self):
        class FakeResponse:
            status = 200
            headers = {"Content-Type": "application/json"}
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self):
                return b'{"ok": true}'

        class FakeOpener:
            def open(self, request, timeout=0):
                self.request = request
                self.timeout = timeout
                return FakeResponse()

        opener = FakeOpener()
        with mock.patch.dict(os.environ, {"DARKCODEX_USE_SYSTEM_PROXY": ""}):
            with mock.patch("urllib.request.build_opener", return_value=opener) as build:
                status, data = cli.api_call("/health", timeout=12)

        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertEqual(opener.timeout, 12)
        self.assertEqual(opener.request.full_url, f"{cli.API_BASE}/health")
        handler = build.call_args.args[0]
        self.assertEqual(handler.proxies, {})

    def test_system_proxy_requires_explicit_opt_in(self):
        class FakeResponse:
            status = 200
            headers = {"Content-Type": "application/json"}
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self):
                return b'{"ok": true}'

        with mock.patch.dict(os.environ, {"DARKCODEX_USE_SYSTEM_PROXY": "1"}):
            with mock.patch("urllib.request.urlopen", return_value=FakeResponse()) as urlopen:
                with mock.patch("urllib.request.build_opener") as build:
                    status, data = cli.api_call("/health")

        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        urlopen.assert_called_once()
        build.assert_not_called()


class ConnexionRequiseTests(unittest.TestCase):
    """Problème 4 : sans connexion, plus aucun appel local à un fournisseur."""

    def test_requete_sans_session_demande_login_sans_appeler_un_fournisseur(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(cli, "AUTH_PATH", Path(tmp) / "auth.json"), mock.patch.object(
                cli.cout, "SESSION", mock.Mock(verifier=mock.Mock(return_value=(True, "")))
            ), mock.patch.object(cli, "run_provider", return_value=(0, "sortie locale")) as fournisseur:
                code, message = cli.ai_answer("local", "bonjour", {}, Path(tmp))

        self.assertEqual(code, 1)
        self.assertEqual(message, cli.MESSAGE_CONNEXION_REQUISE)
        fournisseur.assert_not_called()

    def test_statut_compte(self):
        self.assertEqual(cli.statut_compte(None), "Non connecté — tape /login")
        self.assertEqual(
            cli.statut_compte({"plan": "pro", "tokens_solde": 1200}),
            "Plan Pro — 1 200 tokens",
        )


class PersistentMemoryTests(unittest.TestCase):
    def test_memory_saves_context_and_facts(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "memory.json"
            memory.set_project_context("DarkCodex CLI", path)
            memory.remember_conversation("Projet nommé DarkCodex. Langage: Python", "ok", path)
            data = memory.load_memory(path)

        self.assertEqual(data["contexte_projet"], "DarkCodex CLI")
        self.assertTrue(data["conversations"])
        self.assertIn("Nom du projet: DarkCodex", data["faits_importants"])


class LanguageTests(unittest.TestCase):
    def test_language_selection_is_persisted(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "memory.json"
            ok, message = langues.set_active_language("yor", path)
            active = langues.get_active_language(path)

        self.assertTrue(ok)
        self.assertEqual(active, "yor")
        self.assertIn("Yoruba", message)


class FileAgentTests(unittest.TestCase):
    def test_file_agent_detects_language_and_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "app.py"
            path.write_text("print('ok')", encoding="utf-8")
            ok, content = agent_fichiers.read_text_file(path)
            backup = agent_fichiers.backup_file(path)

        self.assertTrue(ok)
        self.assertEqual(content, "print('ok')")
        self.assertEqual(agent_fichiers.detect_language(path, content), "Python")
        self.assertTrue(backup.name.endswith(".backup"))


class SecurityTests(unittest.TestCase):
    def test_obfuscate_key_uses_base64_without_plaintext(self):
        encoded = security.obfuscate_key("test-secret")

        self.assertNotEqual(encoded, "test-secret")
        self.assertEqual(security.key_hash("test-secret"), security.key_hash("test-secret"))


class TerminalRenderingTests(unittest.TestCase):
    def test_typewriter_reveals_words_progressively_in_terminal(self):
        class FakeTerminal:
            def __init__(self):
                self.parts = []
            def write(self, value):
                self.parts.append(value)
            def flush(self):
                pass
            def isatty(self):
                return True

        terminal = FakeTerminal()
        with mock.patch.object(cli.sys, "stdout", terminal), mock.patch.object(cli, "terminal_columns", return_value=80), mock.patch.object(cli.time, "sleep") as pause:
            cli.type_writer("Salut tout le monde !", prefix="│ ", delay=0.12)

        self.assertEqual("".join(terminal.parts), "│ Salut tout le monde !\n")
        self.assertEqual(pause.call_count, 5)
        pause.assert_called_with(0.12)

    def test_typewriter_is_instant_when_output_is_not_a_terminal(self):
        import io
        output = io.StringIO()
        with mock.patch.object(cli.sys, "stdout", output), mock.patch.object(cli, "terminal_columns", return_value=80), mock.patch.object(cli.time, "sleep") as pause:
            cli.type_writer("Réponse", delay=0.01)

        self.assertEqual(output.getvalue(), "Réponse\n")
        pause.assert_not_called()

    def test_wordmark_uses_large_two_line_logo_on_mobile_width(self):
        with mock.patch.object(cli, "terminal_columns", return_value=40):
            banner = cli._construire_banniere()
        self.assertGreaterEqual(banner.count("█"), 1)
        self.assertIn("Assistant IA de programmation", banner)
        self.assertGreaterEqual(len(banner.splitlines()), 11)

    def test_wordmark_keeps_single_large_line_on_wide_terminal(self):
        with mock.patch.object(cli, "terminal_columns", return_value=80):
            banner = cli._construire_banniere()
        self.assertGreaterEqual(len(banner.splitlines()), 6)
        self.assertIn("Assistant IA de programmation", banner)

    def test_wraps_long_paragraphs_to_screen_width(self):
        texte = "DarkCodex doit présenter ses réponses proprement sur les petits écrans Android afin que chaque phrase reste facile à lire."
        rendu = cli.formater_reponse(texte, largeur=32)
        self.assertTrue(all(len(ligne) <= 32 for ligne in rendu.splitlines()))
        self.assertGreater(len(rendu.splitlines()), 1)

    def test_keeps_numbered_lists_separate(self):
        texte = "Voici les étapes :\n1. Première étape avec une explication suffisamment longue pour être coupée.\n2. Deuxième étape avec une autre explication suffisamment longue."
        rendu = cli.formater_reponse(texte, largeur=36)
        lignes = rendu.splitlines()
        self.assertTrue(any(ligne.startswith("1. ") for ligne in lignes))
        self.assertTrue(any(ligne.startswith("2. ") for ligne in lignes))
        self.assertTrue(all(len(ligne) <= 36 for ligne in lignes))


if __name__ == "__main__":
    unittest.main()
