import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from darkcodex import agent_mcp


class MCPConfigTests(unittest.TestCase):
    def test_add_and_list_server(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp) / "home"
            root = Path(temp) / "project"
            root.mkdir()
            with mock.patch.object(Path, "home", return_value=home):
                path = agent_mcp.ajouter("filesystem", "npx", ["-y", "@modelcontextprotocol/server-filesystem"], root)
                self.assertTrue(path.is_file())
                self.assertEqual(agent_mcp.lister(root), [("filesystem", "npx")])
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_reject_invalid_server_name(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(ValueError):
                agent_mcp.ajouter("../bad", "node", [], Path(temp))

    def test_reject_missing_command(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(ValueError):
                agent_mcp.ajouter("server", " ", [], Path(temp))

    def test_project_config_overrides_user_config(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp) / "home"
            root = Path(temp) / "project"
            root.mkdir()
            with mock.patch.object(Path, "home", return_value=home):
                agent_mcp.ajouter("demo", "node-user", [], root)
                project_file = root / ".darkcodex" / "mcp.json"
                project_file.parent.mkdir(parents=True)
                project_file.write_text(json.dumps({"mcpServers": {"demo": {"command": "node-project", "args": []}}}))
                self.assertEqual(dict(agent_mcp.lister(root))["demo"], "node-project")


if __name__ == "__main__":
    unittest.main()
