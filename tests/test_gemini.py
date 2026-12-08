import unittest

from pathlib import Path
import tempfile

from server.gemini import (
    CORE_DOCUMENTS, _error_message, _history_contents,
    charger_documents_fondamentaux, construire_instruction_systeme,
)


class GeminiErrorHandlingTests(unittest.TestCase):
    def test_html_403_is_explained_without_dumping_html(self):
        html = '<!doctype html><html><head><title>Blocked</title></head><body>blocked</body></html>'
        message = _error_message(403, html)
        self.assertIn("HTTP 403", message)
        self.assertIn("Google AI Studio", message)
        self.assertNotIn("<html", message)
        self.assertNotIn("blocked</body>", message)

    def test_json_permission_denied_is_actionable(self):
        body = '{"error":{"code":403,"status":"PERMISSION_DENIED","message":"Your project has been denied access."}}'
        message = _error_message(403, body)
        self.assertIn("PERMISSION_DENIED", message)
        self.assertIn("Google Cloud Console", message)

    def test_retryable_error_message_remains_clear(self):
        self.assertIn("Quota", _error_message(429, '{"error":{"message":"quota"}}'))

    def test_history_roles_are_normalized(self):
        contents = _history_contents(
            [{"role": "assistant", "content": "Bonjour"}, {"role": "user", "content": "Salut"}],
            "Comment vas-tu ?",
        )
        self.assertEqual(contents[0]["role"], "user")
        self.assertEqual(contents[-1]["role"], "user")
        self.assertIn("Comment vas-tu ?", contents[-1]["parts"][0]["text"])


    def test_charge_les_dix_documents_fondamentaux_dans_ordre(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            for index, filename in enumerate(CORE_DOCUMENTS):
                (folder / filename).write_text(f"CONTENU-{index}-{filename}", encoding="utf-8")
            documents = charger_documents_fondamentaux(folder)
        self.assertEqual(documents.count("===== "), len(CORE_DOCUMENTS))
        for index, filename in enumerate(CORE_DOCUMENTS):
            self.assertIn(f"CONTENU-{index}-{filename}", documents)
        self.assertLess(documents.index(CORE_DOCUMENTS[0]), documents.index(CORE_DOCUMENTS[-1]))

    def test_instruction_systeme_repond_directement_aux_tests_de_presence(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            for filename in CORE_DOCUMENTS:
                (folder / filename).write_text(f"REGLE-{filename}", encoding="utf-8")
            instruction = construire_instruction_systeme(folder)
        texte = instruction["parts"][0]["text"]
        self.assertIn("Pote tu es là ?", texte)
        self.assertIn("Oui, je suis là ! Qu'est-ce qu'on fait ?", texte)
        self.assertIn("does not answer whether you are present", texte)

    def test_instruction_systeme_inclut_constitution_et_garde_fous(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            for filename in CORE_DOCUMENTS:
                (folder / filename).write_text(f"REGLE-{filename}", encoding="utf-8")
            instruction = construire_instruction_systeme(folder)
        texte = instruction["parts"][0]["text"]
        self.assertIn("REGLE-constitution.md", texte)
        self.assertIn("REGLE-decision_making.md", texte)
        self.assertIn("confirmation explicite", texte)
        self.assertIn("les lois, les autorisations réelles", texte)

    def test_chargeur_signale_et_ignore_les_documents_manquants(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / CORE_DOCUMENTS[0]).write_text("Identité disponible", encoding="utf-8")
            documents = charger_documents_fondamentaux(folder)
        self.assertIn("Identité disponible", documents)
        self.assertNotIn("constitution.md", documents)


if __name__ == "__main__":
    unittest.main()
