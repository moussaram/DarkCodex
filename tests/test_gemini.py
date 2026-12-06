import unittest

from server.gemini import _error_message, _history_contents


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


if __name__ == "__main__":
    unittest.main()
