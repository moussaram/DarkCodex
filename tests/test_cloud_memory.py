import unittest
import uuid
import tempfile
from pathlib import Path
from unittest import mock

from server import cloud_memory, memory_api
from darkcodex import cli


USER_ID = "11111111-1111-4111-8111-111111111111"
CONVERSATION_ID = "22222222-2222-4222-8222-222222222222"
MESSAGE_ID = "33333333-3333-4333-8333-333333333333"
MEMORY_ID = "44444444-4444-4444-8444-444444444444"


class CloudMemoryTests(unittest.TestCase):
    def test_push_forces_authenticated_owner_and_upserts_rows(self):
        payload = {
            "conversation_id": CONVERSATION_ID,
            "title": "Projet test",
            "messages": [{
                "id": MESSAGE_ID, "role": "user", "content": "Créer un script",
                "created_at": "2026-12-06T10:00:00Z",
            }],
            "memories": [{
                "id": MEMORY_ID, "category": "project", "content": "Projet DarkCodex",
                "importance": 5,
            }],
        }
        with mock.patch.object(cloud_memory, "_request", return_value=[]) as request:
            counts = cloud_memory.push(USER_ID, payload)

        self.assertEqual(counts, {"conversations": 1, "messages": 1, "memories": 1})
        conversation_payload = request.call_args_list[0].kwargs["payload"]
        message_payload = request.call_args_list[1].kwargs["payload"][0]
        memory_payload = request.call_args_list[2].kwargs["payload"][0]
        self.assertEqual(conversation_payload["user_id"], USER_ID)
        self.assertEqual(message_payload["user_id"], USER_ID)
        self.assertEqual(memory_payload["user_id"], USER_ID)
        self.assertEqual(message_payload["conversation_id"], CONVERSATION_ID)

    def test_push_rejects_unknown_role(self):
        payload = {
            "conversation_id": CONVERSATION_ID,
            "messages": [{"id": MESSAGE_ID, "role": "admin", "content": "x"}],
        }
        with mock.patch.object(cloud_memory, "_request", return_value=[]):
            with self.assertRaises(ValueError):
                cloud_memory.push(USER_ID, payload)

    def test_pull_is_scoped_to_authenticated_user_and_caps_limit(self):
        with mock.patch.object(cloud_memory, "_request", return_value=[]) as request:
            result = cloud_memory.pull(USER_ID, limit=9999)
        self.assertEqual(set(result), {"conversations", "messages", "memories"})
        for call in request.call_args_list:
            self.assertEqual(call.kwargs["params"]["user_id"], f"eq.{USER_ID}")
            self.assertEqual(call.kwargs["params"]["limit"], "500")

    def test_api_sync_uses_user_from_device_token_not_payload(self):
        payload = memory_api.MemorySyncIn(conversation_id=CONVERSATION_ID)
        authenticated = {"user_id": USER_ID}
        with mock.patch.object(memory_api.device, "verifier_token", return_value=authenticated), \
             mock.patch.object(cloud_memory, "push", return_value={"conversations": 1, "messages": 0, "memories": 0}) as push:
            result = memory_api.sync_memory(payload, authorization="Bearer device-token")
        self.assertTrue(result["ok"])
        push.assert_called_once()
        self.assertEqual(push.call_args.args[0], USER_ID)


    def test_sqlite_sync_schema_preserves_old_messages_and_assigns_cloud_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = cli.Store(Path(tmp) / "darkcodex.sqlite")
            session_id = store.new_session(Path(tmp), "darkcodex")
            store.add_message(session_id, "user", "ancien message")
            row = store.pending_cloud_messages(Path(tmp), limit=10)[0]
            self.assertTrue(row["cloud_id"])
            self.assertEqual(row["role"], "user")
            self.assertEqual(store.conversation_id(Path(tmp)), store.conversation_id(Path(tmp)))
            store.close()

    def test_merge_cloud_message_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = cli.Store(Path(tmp) / "darkcodex.sqlite")
            session_id = store.new_session(Path(tmp), "darkcodex")
            row = {"id": MESSAGE_ID, "role": "assistant", "content": "Réponse cloud",
                   "created_at": "2026-12-06T10:00:00Z", "metadata": {}}
            self.assertEqual(store.merge_cloud_messages(session_id, [row]), 1)
            self.assertEqual(store.merge_cloud_messages(session_id, [row]), 0)
            self.assertEqual(len(store.recent_messages(Path(tmp), limit=10)), 1)
            store.close()

    def test_pending_cloud_memories_includes_tags_used_by_sync(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = cli.Store(Path(tmp) / "darkcodex.sqlite")
            store.add_memory("project", "Souvenir à synchroniser", "important")
            rows = store.pending_cloud_memories(limit=10)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["tags"], "important")
            store.close()

    def test_sync_cloud_memory_merges_only_current_conversation_messages(self):
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            store = cli.Store(cwd / "darkcodex.sqlite")
            session_id = store.new_session(cwd, "darkcodex")
            conversation_id = str(uuid.uuid4())
            other_conversation_id = str(uuid.uuid4())
            pull_data = {"data": {
                "conversations": [{"id": conversation_id, "updated_at": "2026-12-07T10:00:00Z"}],
                "messages": [
                    {"id": MESSAGE_ID, "conversation_id": conversation_id, "role": "assistant",
                     "content": "Message de cette conversation", "created_at": "2026-12-07T10:00:00Z"},
                    {"id": str(uuid.uuid4()), "conversation_id": other_conversation_id, "role": "user",
                     "content": "Message d'une autre conversation", "created_at": "2026-12-07T10:01:00Z"},
                ],
                "memories": [],
            }}
            with mock.patch.object(cli, "import_legacy_memory"), \
                 mock.patch.object(cli, "api_call_session", return_value=(200, pull_data)):
                ok, message = cli.sync_cloud_memory({"token": "dkx_test"}, cwd, store, session_id)
            self.assertTrue(ok, message)
            rows = store.recent_messages(cwd, limit=10)
            self.assertEqual([row["content"] for row in rows],
                             ["Message de cette conversation"])
            store.close()

    def test_cli_sends_local_history_to_chat_api(self):
        history = [{"role": "user", "content": "Nous créons un scraper."},
                   {"role": "assistant", "content": "Le fichier sera scraper.py."}]
        with mock.patch.object(cli, "api_call_session", return_value=(200, {"reponse": "suite"})) as call:
            code, answer, _ = cli.server_answer({"token": "dkx_test"}, "Continue le fichier.", history)
        self.assertEqual((code, answer), (0, "suite"))
        self.assertEqual(call.call_args.kwargs["payload"]["historique"], history)


if __name__ == "__main__":
    unittest.main()
