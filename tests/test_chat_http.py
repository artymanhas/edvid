import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "helpers"))
from chat_bridge import ChatBridge
from preview_server import Handler


class HTTPTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        class TestHandler(Handler):
            def log_message(self, *args): pass
        self.bridge = ChatBridge(self.tmp.name)
        TestHandler.root, TestHandler.chat = Path(self.tmp.name), self.bridge
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), TestHandler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.tmp.cleanup()

    def post(self, body, token=None, origin=None):
        headers = {"Content-Type": "application/json"}
        if token: headers["X-Edvid-Token"] = token
        if origin: headers["Origin"] = origin
        return urllib.request.urlopen(urllib.request.Request(self.url + "/api/chat/new", json.dumps(body).encode(), headers), timeout=3)

    def test_cross_origin_cannot_read_chat_token(self):
        request = urllib.request.Request(self.url + "/api/chat/state", headers={"Host": "other.example"})
        with self.assertRaises(urllib.error.HTTPError) as error: urllib.request.urlopen(request)
        self.assertEqual(error.exception.code, 403)

    def test_token_and_same_origin_are_both_required(self):
        with self.assertRaises(urllib.error.HTTPError) as error: self.post({"provider": "codex"})
        self.assertEqual(error.exception.code, 403)
        with self.assertRaises(urllib.error.HTTPError) as error: self.post({"provider": "codex"}, self.bridge.token, "https://other.example")
        self.assertEqual(error.exception.code, 403)
        with self.post({"provider": "codex"}, self.bridge.token, self.url) as response:
            self.assertTrue(json.load(response)["ok"])

    def test_invalid_input_does_not_mutate_history(self):
        with self.assertRaises(urllib.error.HTTPError): self.post(["invalid"], self.bridge.token)
        self.assertEqual(self.bridge.sessions["codex"]["messages"], [])


if __name__ == "__main__": unittest.main()
