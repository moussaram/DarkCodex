import unittest

from darkcodex import cli


class ContextBudgetTests(unittest.TestCase):
    def test_compact_context_preserves_short_context(self):
        source = "short project context"
        self.assertEqual(cli.compact_context(source, 4000), source)

    def test_compact_context_respects_configured_limit(self):
        source = "BEGIN" + ("x" * 50000) + "END"
        result = cli.compact_context(source, 8000)
        self.assertLessEqual(len(result), 8000)
        self.assertTrue(result.startswith("BEGIN"))
        self.assertTrue(result.endswith("END"))
        self.assertIn("Contexte compacté", result)

    def test_compact_context_clamps_tiny_limits(self):
        result = cli.compact_context("x" * 10000, 1)
        self.assertLessEqual(len(result), 4000)


if __name__ == "__main__":
    unittest.main()
