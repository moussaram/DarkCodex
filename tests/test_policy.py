import unittest
from pathlib import Path

from darkcodex import policy


class PolicyTests(unittest.TestCase):
    def test_safe_build_command_does_not_force_confirmation(self):
        self.assertEqual(policy.classifier_commande("python -m pytest"), ("sûre", ""))

    def test_file_deletion_requires_confirmation(self):
        level, reason = policy.classifier_commande("rm -f output.log")
        self.assertEqual(level, "sensible")
        self.assertIn("suppression", reason)

    def test_git_push_requires_confirmation(self):
        level, reason = policy.classifier_commande("git push origin main")
        self.assertEqual(level, "sensible")
        self.assertIn("Git", reason)

    def test_privilege_escalation_requires_confirmation(self):
        self.assertEqual(policy.classifier_commande("sudo apt install nginx")[0], "sensible")

    def test_database_destructive_query_requires_confirmation(self):
        self.assertEqual(policy.classifier_commande("DELETE FROM users")[0], "sensible")

    def test_env_and_credentials_are_sensitive(self):
        self.assertTrue(policy.fichier_sensible(Path("/project/.env.production")))
        self.assertTrue(policy.fichier_sensible(Path("/project/config/credentials.json")))
        self.assertTrue(policy.fichier_sensible(Path("/project/certs/server.pem")))

    def test_unknown_shell_command_fails_closed(self):
        level, reason = policy.classifier_commande("python app.py")
        self.assertEqual(level, "sensible")
        self.assertIn("non classifiée", reason)

    def test_safe_test_command_remains_automatable(self):
        self.assertEqual(policy.classifier_commande("python -m pytest -q"), ("sûre", ""))

    def test_shell_chaining_requires_confirmation(self):
        self.assertEqual(policy.classifier_commande("python -m pytest && rm -f x")[0], "sensible")

    def test_regular_source_file_is_not_sensitive(self):
        self.assertFalse(policy.fichier_sensible(Path("/project/src/main.py")))


if __name__ == "__main__":
    unittest.main()
