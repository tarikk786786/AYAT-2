"""Remote session lifecycle tests; no real listener, device or provider."""
import ast
import asyncio
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient
from dashboard import server


class RemoteSessions(unittest.TestCase):
    def setUp(self):
        self.patches = [
            patch.object(server, "_local_ip", return_value="127.0.0.1"),
            patch("core.security_hub.tool_execution_blocked", return_value=False),
            patch("core.security_hub.is_permitted", return_value=True),
        ]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)
        self.srv = server.DashboardServer()
        self.client = TestClient(self.srv.app)
        self.addCleanup(self.client.close)

    def login(self):
        out = self.client.post("/login", json={"pin": self.srv.new_key()})
        self.assertEqual(out.status_code, 200)
        return out.json()["token"]

    def auth(self, token):
        return {"Authorization": f"Bearer {token}"}

    def endpoint(self, path):
        return next(r.endpoint for r in self.srv.app.routes if r.path == path)

    def test_revoke_invalidates_dequeued_command_and_audio(self):
        owner, remote = self.login(), self.login()
        g = self.srv._remote_generation
        self.assertTrue(self.srv._queue_remote_audio(b"\x00\x00", remote, g))
        audio = self.srv._phone_audio_queue.get_nowait()
        out = self.client.post("/api/command", headers=self.auth(remote), json={"text":"fixture"})
        self.assertEqual(out.json()["state"], "QUEUED")
        cmd = self.srv._command_queue.get_nowait()
        self.assertTrue(self.srv.remote_command_allowed(cmd))
        self.assertTrue(self.srv.remote_audio_allowed(audio))
        self.client.post("/api/revoke-devices", headers=self.auth(owner))
        self.assertFalse(self.srv.remote_command_allowed(cmd))
        self.assertFalse(self.srv.remote_audio_allowed(audio))
        self.assertFalse(self.srv.remote_command_allowed("unattributed"))
        self.assertEqual(self.client.post("/api/command", headers=self.auth(remote), json={"text":"fixture"}).status_code,401)

    def test_revoked_command_socket_rejects_frame_after_receive(self):
        tok = self.login()
        srv = self.srv
        class Socket:
            async def accept(self): pass
            async def receive_text(self):
                srv._tokens.pop(tok)
                return '{"type":"command","text":"fixture"}'
            async def close(self, code): self.closed = code
        ws = Socket()
        asyncio.run(self.endpoint("/ws")(ws, token=tok))
        self.assertEqual(ws.closed,4001)
        self.assertTrue(srv._command_queue.empty())
        self.assertNotIn(ws, srv._socket_sessions)

    def test_revoked_audio_socket_rejects_frame_after_receive(self):
        tok = self.login()
        srv = self.srv
        class Socket:
            async def accept(self): pass
            async def receive_bytes(self):
                srv._tokens.pop(tok)
                return b"\x00\x00"
            async def close(self, code): self.closed = code
        ws = Socket()
        asyncio.run(self.endpoint("/ws/phone-audio")(ws, token=tok))
        self.assertEqual(ws.closed,4001)
        self.assertTrue(srv._phone_audio_queue.empty())

    def test_broadcast_skips_revoked_socket(self):
        tok = self.login()
        class Socket:
            sent = False
            async def send_json(self, _): self.sent = True
        ws = Socket()
        self.srv._clients.add(ws)
        self.srv._socket_sessions[ws] = (tok, self.srv._remote_generation)
        self.srv._tokens.pop(tok)
        asyncio.run(self.srv.broadcast({"type":"fixture"}))
        self.assertFalse(ws.sent)

    def test_stop_and_mic_revocation_rechecked(self):
        tok = self.login()
        g = self.srv._remote_generation
        self.assertTrue(self.srv._queue_remote_audio(b"\x00\x00",tok,g))
        audio = self.srv._phone_audio_queue.get_nowait()
        with patch("core.security_hub.is_permitted", return_value=False):
            self.assertFalse(self.srv.remote_audio_allowed(audio))
            self.assertFalse(self.srv._queue_remote_audio(b"\x00\x00",tok,g))
        with patch("core.security_hub.tool_execution_blocked",return_value=True):
            self.assertEqual(self.client.post("/api/command",headers=self.auth(tok),json={"text":"fixture"}).status_code,409)
            self.assertFalse(self.srv.remote_audio_allowed(audio))
        asyncio.run(self.srv._invalidate_remote_streams())
        self.assertFalse(self.srv.remote_audio_allowed(audio))

    def test_queue_and_frame_limits(self):
        tok = self.login()
        g = self.srv._remote_generation
        for _ in range(64):
            self.assertTrue(self.srv._queue_remote_command("fixture",tok,g))
        self.assertFalse(self.srv._queue_remote_command("fixture",tok,g))
        self.assertFalse(self.srv._queue_remote_audio(b"x",tok,g))
        self.assertFalse(self.srv._queue_remote_audio(b"x"*32770,tok,g))
        self.assertTrue(self.srv._queue_remote_audio(b"\x00\x00",tok,g))
        asyncio.run(self.srv._invalidate_remote_streams())
        self.assertTrue(self.srv._command_queue.empty())
        self.assertTrue(self.srv._phone_audio_queue.empty())

    def controller_method(self, name):
        # Compile the real method without importing Windows-only GUI/audio modules.
        tree = ast.parse((Path(__file__).resolve().parents[1] / "main.py").read_text(encoding="utf-8"))
        method = next(n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef) and n.name == name)
        scope = {"asyncio": asyncio, "time": time, "inputlock": SimpleNamespace(held=lambda: False),
                 "types": SimpleNamespace(Blob=lambda **kw: kw)}
        exec(compile(ast.Module(body=[method], type_ignores=[]), "main.py", "exec"), scope)
        return scope[name]

    def test_controller_rejects_revoked_audio_at_provider_dispatch(self):
        async def scenario():
            tok = self.login()
            self.srv._queue_remote_audio(b"\x00\x00", tok, self.srv._remote_generation)
            chunk = self.srv._phone_audio_queue.get_nowait()
            self.srv._tokens.pop(tok)
            session = SimpleNamespace(send_realtime_input=AsyncMock())
            controller = SimpleNamespace(_dashboard=self.srv, ui=SimpleNamespace(muted=False),
                                         out_queue=asyncio.Queue(), session=session)
            controller.out_queue.put_nowait(chunk)
            with self.assertRaises(asyncio.TimeoutError):
                await asyncio.wait_for(self.controller_method("_send_realtime")(controller), 0.05)
            session.send_realtime_input.assert_not_awaited()
        asyncio.run(scenario())

    def test_controller_rejects_command_revoked_while_waiting(self):
        async def scenario():
            tok = self.login()
            self.srv._queue_remote_command("fixture", tok, self.srv._remote_generation)
            session = SimpleNamespace(send_client_content=AsyncMock())
            controller = SimpleNamespace(_dashboard=self.srv, session=None, _wake_enabled=False)
            async def revoke():
                await asyncio.sleep(0.03)
                self.srv._tokens.pop(tok)
                controller.session = session
            await asyncio.gather(revoke(), self.assert_timeout(self.controller_method("_process_dashboard_commands")(controller)))
            session.send_client_content.assert_not_awaited()
        asyncio.run(scenario())

    async def assert_timeout(self, coro):
        with self.assertRaises(asyncio.TimeoutError):
            await asyncio.wait_for(coro, 0.2)

    def test_bearer_time_expiry_invalidates_queued_item(self):
        tok = self.login()
        self.assertTrue(self.srv._queue_remote_command("fixture",tok,self.srv._remote_generation))
        cmd = self.srv._command_queue.get_nowait()
        self.srv._tokens[tok] = time.time() - server._TOKEN_TTL_SECONDS - 1
        self.assertFalse(self.srv.remote_command_allowed(cmd))


if __name__ == "__main__":
    unittest.main()
