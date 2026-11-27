import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "helpers"))
from chat_bridge import ChatBridge, ProjectLease


class ChatTests(unittest.TestCase):
    def test_two_editor_processes_cannot_acquire_the_same_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = ProjectLease(Path(tmp))
            try:
                with self.assertRaises(ValueError): ProjectLease(Path(tmp))
            finally:
                first.close()
            next_lease = ProjectLease(Path(tmp))
            next_lease.close()

    def test_rejects_parallel_editing_and_untrusted_provider(self):
        with tempfile.TemporaryDirectory() as tmp:
            bridge = ChatBridge(tmp)
            with self.assertRaises(ValueError): bridge.send("invalid", "hello")
            with patch("chat_bridge.executable", return_value="codex.exe"):
                bridge.busy = True
                with self.assertRaisesRegex(ValueError, "Aguarde"): bridge.send("codex", "hello")

    def test_histories_survive_restart_and_are_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            bridge = ChatBridge(tmp)
            bridge.sessions["codex"] = {"sessionId": "codex-session", "messages": [{"role": "assistant", "text": "C", "status": "running"}]}
            bridge.sessions["claude"] = {"sessionId": "claude-session", "messages": [{"role": "assistant", "text": "A", "status": "completed"}]}
            bridge._save()
            restored = ChatBridge(tmp)
            self.assertEqual(restored.sessions["codex"]["messages"][0]["status"], "interrupted")
            self.assertEqual(restored.sessions["claude"]["sessionId"], "claude-session")
            self.assertNotEqual(restored.token, bridge.token)
            restored.reset("codex")
            self.assertIsNone(restored.sessions["codex"]["sessionId"])
            self.assertEqual(restored.sessions["claude"]["sessionId"], "claude-session")
            self.assertEqual(restored.sessions["codex"]["messages"][0]["text"], "C")

    def test_approval_is_not_accepted_before_human_response(self):
        class RPC:
            def __init__(self): self.writes = []
            def write(self, value): self.writes.append(value)
        with tempfile.TemporaryDirectory() as tmp:
            bridge = ChatBridge(tmp); bridge.rpc = RPC()
            bridge._codex_request({"id": 71, "method": "item/commandExecution/requestApproval", "params": {"command": "test command"}})
            self.assertEqual(bridge.rpc.writes, [])
            identifier = bridge.snapshot()["approvals"][0]["id"]
            bridge.respond(identifier, False)
            self.assertEqual(bridge.rpc.writes[-1], {"id": 71, "result": {"decision": "decline"}})
            with self.assertRaises(ValueError): bridge.respond(identifier, True)

    def test_permission_scope_is_only_the_requested_turn(self):
        class RPC:
            def write(self, value): self.value = value
        with tempfile.TemporaryDirectory() as tmp:
            bridge = ChatBridge(tmp); bridge.rpc = RPC()
            requested = {"network": {"enabled": True}}
            bridge._codex_request({"id": 8, "method": "item/permissions/requestApproval", "params": {"permissions": requested}})
            bridge.respond(bridge.snapshot()["approvals"][0]["id"], True)
            self.assertEqual(bridge.rpc.value["result"], {"permissions": requested, "scope": "turn"})

    def test_unknown_rpc_is_denied_instead_of_hanging(self):
        class RPC:
            def write(self, value): self.value = value
        with tempfile.TemporaryDirectory() as tmp:
            bridge = ChatBridge(tmp); bridge.rpc = RPC()
            bridge._codex_request({"id": 9, "method": "unknown"})
            self.assertIn("error", bridge.rpc.value)

    def test_project_path_cannot_be_overridden_by_ui_context(self):
        with tempfile.TemporaryDirectory() as tmp:
            bridge = ChatBridge(tmp)
            prompt = bridge.prompt("hello", {"root": "UNTRUSTED_DIRECTORY", "phase": 1})
            self.assertNotIn("UNTRUSTED_DIRECTORY", prompt)
            self.assertIn(str(Path(tmp).resolve()), prompt)

    def test_failed_turn_is_not_marked_successful(self):
        with tempfile.TemporaryDirectory() as tmp:
            bridge = ChatBridge(tmp)
            bridge.busy, bridge.provider = True, "codex"
            bridge.current_message = {"text": "", "status": "running"}
            bridge._codex_event({"method": "turn/completed", "params": {"turn": {"status": "failed", "error": {"message": "No access"}}}})
            self.assertEqual(bridge.current_message["status"], "failed")
            self.assertEqual(bridge.current_message["error"], "No access")

    def test_user_input_answer_wire_shape(self):
        class RPC:
            def write(self, value): self.value = value
        with tempfile.TemporaryDirectory() as tmp:
            bridge = ChatBridge(tmp); bridge.rpc = RPC()
            bridge._codex_request({"id": 14, "method": "item/tool/requestUserInput", "params": {"questions": [{"id": "color", "question": "Cor?"}]}})
            bridge.respond(bridge.snapshot()["approvals"][0]["id"], True, {"color": "Laranja"})
            self.assertEqual(bridge.rpc.value["result"]["answers"]["color"]["answers"], ["Laranja"])


if __name__ == "__main__":
    unittest.main()
