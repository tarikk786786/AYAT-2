"""Call isolation regressions with real CallManager and in-process dashboard."""
import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from dashboard import server
from core import call_manager


class CallIsolation(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.manager = call_manager.CallManager()
        patches = [
            patch.object(call_manager, "CALL_MANAGER", self.manager),
            patch.object(call_manager, "HISTORY_FILE", Path(temp.name) / "history.json"),
            patch.object(call_manager, "POLICY_FILE", Path(temp.name) / "policy.json"),
            patch.object(call_manager, "audit_event"),
            patch.object(call_manager, "is_emergency_stopped", return_value=False),
            patch.object(call_manager, "is_permitted", return_value=True),
            patch("core.security_hub.tool_execution_blocked", return_value=False),
            patch("core.security_hub.is_permitted", return_value=True),
            patch.object(server, "_local_ip", return_value="127.0.0.1"),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.srv = server.DashboardServer()
        self.client = TestClient(self.srv.app)
        self.addCleanup(self.client.close)
        self.owner = self.login()
        self.other = self.login()

    def login(self):
        return self.client.post("/login", json={"pin": self.srv.new_key()}).json()["token"]

    def post(self, path, token=None, **kwargs):
        return self.client.post(path, headers={"Authorization": f"Bearer {token or self.owner}"}, **kwargs)

    def start(self):
        r = self.post("/api/call/start", json={"direction": "incoming"})
        self.assertEqual(r.status_code, 200)
        return r.json()["call_id"]

    def grant(self):
        r = self.post("/api/call/audio-token")
        self.assertEqual(r.status_code, 200)
        return r.json()["call_token"]

    def endpoint(self):
        return next(r.endpoint for r in self.srv.app.routes if r.path == "/ws/call-audio")

    def attach(self, cid, connection="fixture"):
        ws = object()
        self.srv._socket_sessions[ws] = (self.owner, self.srv._remote_generation)
        self.srv._call_socket = (ws, cid, connection)
        self.manager.mark_connected(cid)
        return ws

    def test_other_dashboard_cannot_join_or_control_owned_call(self):
        self.start()
        self.assertEqual(self.post("/api/call/audio-token", self.other).status_code, 403)
        for action in ("accept", "reject", "mute", "unmute", "resume", "hold", "hangup"):
            self.assertEqual(self.post(f"/api/call/{action}", self.other).status_code, 403)

    def test_outgoing_ring_must_be_accepted_before_media_grant(self):
        cid = self.manager.start_call(direction="outgoing")["call_id"]
        self.assertEqual(self.post("/api/call/audio-token").status_code, 403)
        self.assertTrue(self.post("/api/call/accept").json()["ok"])
        self.assertEqual(self.post("/api/call/audio-token").json()["call_id"], cid)
        self.assertEqual(self.post("/api/call/audio-token", self.other).status_code, 403)

    def test_missing_wrong_call_and_replayed_grants(self):
        cid = self.start()
        class Socket:
            accepted = False
            async def accept(self): self.accepted = True
            async def close(self, code): self.code = code
            async def receive_bytes(self): raise server.WebSocketDisconnect()
        async def scenario():
            endpoint = self.endpoint()
            for grant in ("", "x:1:y:é", self.manager.issue_call_token("other-call")):
                ws = Socket()
                await endpoint(ws, token=self.owner, call_token=grant)
                self.assertEqual(ws.code, 4003)
                self.assertFalse(ws.accepted)
            grant = self.manager.issue_call_token(cid)
            wrong_owner = Socket()
            await endpoint(wrong_owner, token=self.other, call_token=grant)
            self.assertEqual(wrong_owner.code, 4001)
            first = Socket()
            await endpoint(first, token=self.owner, call_token=grant)
            self.assertTrue(first.accepted)
            replay = Socket()
            await endpoint(replay, token=self.owner, call_token=grant)
            self.assertEqual(replay.code, 4003)
            new = Socket()
            await endpoint(new, token=self.owner, call_token=self.manager.issue_call_token(cid))
            self.assertTrue(new.accepted)
        asyncio.run(scenario())

    def test_second_socket_cannot_attach_even_with_fresh_grant(self):
        cid = self.start()
        self.attach(cid)
        class Socket:
            async def accept(self): raise AssertionError("Second socket must not be accepted")
            async def close(self, code): self.code = code
        ws = Socket()
        asyncio.run(self.endpoint()(ws, token=self.owner, call_token=self.grant()))
        self.assertEqual(ws.code, 4001)

    def test_ordinary_mic_frame_does_not_survive_call_start_and_end(self):
        self.assertTrue(self.srv._queue_remote_audio(b"\x00\x00", self.owner, self.srv._remote_generation))
        chunk = self.srv._phone_audio_queue.get_nowait()
        self.assertTrue(self.srv.remote_audio_allowed(chunk))
        self.start()
        self.manager.hang_up()
        self.assertFalse(self.srv.remote_audio_allowed(chunk))

    def test_single_socket_and_epoch_prevents_stale_audio(self):
        cid = self.start()
        ws = self.attach(cid)
        epoch = self.manager.snapshot()["media_epoch"]
        identity = (cid, epoch, "fixture")
        self.assertTrue(self.srv._queue_remote_audio(b"\x00\x00", self.owner,
                        self.srv._remote_generation, call_media=identity))
        chunk = self.srv._phone_audio_queue.get_nowait()
        self.assertTrue(self.srv.remote_audio_allowed(chunk))
        # Normal phone microphone may not bypass call state.
        self.assertFalse(self.srv._queue_remote_audio(b"\x00\x00", self.owner, self.srv._remote_generation))
        self.assertTrue(self.manager.hold()["ok"])
        self.assertTrue(self.manager.resume()["ok"])
        self.assertFalse(self.srv.remote_audio_allowed(chunk))
        identity = (cid, self.manager.snapshot()["media_epoch"], "fixture")
        self.assertTrue(self.srv._call_frame_allowed(identity, inbound=False))
        self.srv._call_socket = (ws, cid, "new-connection")
        self.assertFalse(self.srv._call_frame_allowed(identity, inbound=False))
        self.manager.hang_up()
        self.start()
        self.assertFalse(self.srv._call_frame_allowed(identity, inbound=False))

    def test_mute_or_hold_during_receive_drops_frame(self):
        cid = self.start()
        manager = self.manager
        class Socket:
            async def accept(self): pass
            async def receive_bytes(self):
                if not getattr(self, "once", False):
                    self.once = True
                    manager.mute()
                    manager.unmute()
                    return b"\x00\x00"
                raise server.WebSocketDisconnect()
        asyncio.run(self.endpoint()(Socket(), token=self.owner, call_token=self.grant()))
        self.assertTrue(self.srv._phone_audio_queue.empty())
        self.assertEqual(manager.snapshot()["call_id"], cid)

    def test_revoke_terminates_browser_call_and_discards_queued_audio(self):
        cid = self.start()
        self.attach(cid)
        identity = (cid, self.manager.snapshot()["media_epoch"], "fixture")
        self.assertTrue(self.srv._queue_remote_audio(b"\x00\x00", self.owner,
                        self.srv._remote_generation, call_media=identity))
        chunk = self.srv._phone_audio_queue.get_nowait()
        self.assertEqual(self.post("/api/revoke-devices").status_code, 200)
        self.assertIsNone(self.manager.snapshot()["call_id"])
        self.assertFalse(self.srv.remote_audio_allowed(chunk))
        self.assertEqual(self.post("/api/call/audio-token").status_code, 403)

    def test_reconnect_does_not_unmute_or_resume_held_call(self):
        cid = self.start()
        self.attach(cid)
        for pause, expected in ((self.manager.mute, "MUTED"), (self.manager.hold, "ON_HOLD")):
            self.assertTrue(pause()["ok"])
            self.assertTrue(self.manager.mark_reconnecting(cid)["ok"])
            self.assertTrue(self.manager.mark_connected(cid)["ok"])
            self.assertEqual(self.manager.snapshot()["state"], expected)
            self.assertFalse(self.manager.can_accept_audio())
            self.assertTrue((self.manager.unmute if expected == "MUTED" else self.manager.resume)()["ok"])

    def test_outbound_tags_are_invalid_after_hold_and_connection_replacement(self):
        cid = self.start()
        ws = self.attach(cid)
        async def push(pcm): self.srv.push_phone_outbound_audio(pcm)
        asyncio.run(push(b"\x01\x00"))
        pcm, identity, captured = self.srv._phone_outbound_queue.get_nowait()
        self.assertEqual(pcm, b"\x01\x00")
        self.assertTrue(self.srv._call_frame_allowed(identity, inbound=False))
        self.manager.hold()
        self.manager.resume()
        self.assertFalse(self.srv._call_frame_allowed(identity, inbound=False))
        asyncio.run(push(b"\x02\x00"))
        _, identity, _ = self.srv._phone_outbound_queue.get_nowait()
        self.srv._call_socket = (ws, cid, "replacement")
        self.assertFalse(self.srv._call_frame_allowed(identity, inbound=False))


if __name__ == "__main__":
    unittest.main()
