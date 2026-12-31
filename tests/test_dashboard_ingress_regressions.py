"""In-process dashboard integration tests (real FastAPI, simulated controller)."""
import importlib.util
from pathlib import Path
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch

try:
    from fastapi.testclient import TestClient
except ImportError:
    TestClient = None

ROOT = Path(__file__).resolve().parent.parent


@unittest.skipIf(TestClient is None, "FastAPI test dependencies unavailable")
class DashboardIngressTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        security = ModuleType("core.security_hub")
        self.stopped = False
        security.tool_execution_blocked = lambda: self.stopped
        def stop(_reason):
            self.stopped = True
        security.trigger_emergency_stop = stop
        devices = ModuleType("core.device_status_v1")
        devices.DEVICE_STATUS_HUB = SimpleNamespace(clear_all=lambda _reason: 0)
        self.modules = patch.dict(sys.modules, {
            "core.security_hub": security, "core.device_status_v1": devices,
        })
        self.modules.start()
        self.addCleanup(self.modules.stop)
        spec = importlib.util.spec_from_file_location("_dashboard_ingress", ROOT / "dashboard/server.py")
        module = importlib.util.module_from_spec(spec)
        with patch.object(Path, "home", return_value=Path(self.temp.name)):
            spec.loader.exec_module(module)
        with patch.object(module, "_local_ip", return_value="127.0.0.1"):
            self.server = module.DashboardServer()
        self.client = TestClient(self.server.app)
        self.addCleanup(self.client.close)
        self.wake = Mock()
        self.server.set_wake_callback(self.wake)

    def login(self):
        pin = self.server.new_key()
        response = self.client.post("/login", json={"pin": pin})
        self.assertEqual(response.status_code, 200)
        return {"Authorization": "Bearer " + response.json()["token"]}

    def test_login_one_time_and_unauthorized_command(self):
        self.assertEqual(self.client.post("/api/command", json={"text":"hi"}).status_code, 401)
        pin = self.server.new_key()
        self.assertEqual(self.client.post("/login", json={"pin": pin}).status_code, 200)
        self.assertEqual(self.client.post("/login", json={"pin": pin}).status_code, 401)

    def test_stop_drains_queues_and_blocks_new_commands(self):
        auth = self.login()
        self.assertEqual(self.client.post("/api/command", headers=auth, json={"text":"hello"}).status_code, 200)
        self.server._phone_audio_queue.put_nowait({"data": b"audio"})
        self.assertEqual(self.client.post("/api/controller/stop", headers=auth).status_code, 200)
        self.assertTrue(self.server._command_queue.empty())
        self.assertTrue(self.server._phone_audio_queue.empty())
        self.assertEqual(self.client.post("/api/command", headers=auth, json={"text":"again"}).status_code, 409)
        self.assertEqual(self.client.post("/api/wake", headers=auth).status_code, 409)
        self.wake.assert_called_once()
        self.stopped = False
        self.assertEqual(self.client.post("/api/command", headers=auth, json={"text":"resumed"}).status_code, 200)

    def test_full_queue_rejects_without_blocking(self):
        auth = self.login()
        for _ in range(self.server._command_queue.maxsize):
            self.server._command_queue.put_nowait("queued")
        self.assertEqual(self.client.post("/api/command", headers=auth, json={"text":"extra"}).status_code, 429)
        self.wake.assert_not_called()

    def test_websocket_stop_prevents_command(self):
        auth = self.login()
        token = auth["Authorization"].split()[1]
        self.stopped = True
        with self.client.websocket_connect("/ws?token=" + token) as ws:
            ws.send_json({"type":"command", "text":"no"})
            while True:
                msg = ws.receive_json()
                if msg.get("type") == "error":
                    break
            self.assertIn("Emergency stop", msg["text"])
        self.assertTrue(self.server._command_queue.empty())

    def test_invalid_body_rejected(self):
        auth = self.login()
        self.assertEqual(self.client.post("/api/command", headers=auth, json={"text":123}).status_code, 400)
        self.assertEqual(self.client.post("/api/command", headers=auth, json={"text":"x"*70000}).status_code, 413)
        self.assertTrue(self.server._command_queue.empty())

    def test_phone_mic_rejected_during_stop(self):
        from starlette.websockets import WebSocketDisconnect
        auth = self.login()
        token = auth["Authorization"].split()[1]
        self.stopped = True
        with self.assertRaises(WebSocketDisconnect):
            with self.client.websocket_connect("/ws/phone-audio?token=" + token):
                pass
        self.assertTrue(self.server._phone_audio_queue.empty())

    def test_revoked_token_cannot_send(self):
        first = self.login()
        second = self.login()
        self.assertEqual(self.client.post("/api/revoke-devices", headers=first).status_code, 200)
        self.assertEqual(self.client.post("/api/command", headers=second, json={"text":"no"}).status_code, 401)


if __name__ == "__main__":
    unittest.main()
