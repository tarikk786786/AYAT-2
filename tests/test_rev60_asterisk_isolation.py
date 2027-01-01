"""Offline/loopback-independent SIP adapter boundary regressions."""
import asyncio
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from core import asterisk_bridge as sip, call_manager as calls
from dashboard import server


class Writer:
    def __init__(self, peer="127.0.0.1"):
        self.peer = peer
        self.closed = False
        self.sent = []
    def get_extra_info(self, _): return (self.peer, 1234)
    def close(self): self.closed = True
    async def wait_closed(self): pass
    def write(self, data): self.sent.append(data)
    async def drain(self): pass


class AsteriskIsolation(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cm = calls.CallManager()
        self.sip = sip.AudioSocketServer()
        self.sip._outbound_q = asyncio.Queue(maxsize=8)
        for p in (
            patch.object(calls, "CALL_MANAGER", self.cm),
            patch.object(calls, "is_permitted", return_value=True),
            patch.object(calls, "is_emergency_stopped", return_value=False),
            patch.object(calls, "audit_event"),
            patch.object(calls, "HISTORY_FILE", Path(tmp.name) / "history.json"),
            patch.object(calls, "POLICY_FILE", Path(tmp.name) / "policy.json"),
            patch.object(sip, "AUDIOSOCKET_SERVER", self.sip),
        ):
            p.start()
            self.addCleanup(p.stop)

    async def connect(self, data, peer="127.0.0.1"):
        reader = asyncio.StreamReader()
        reader.feed_data(data)
        reader.feed_eof()
        writer = Writer(peer)
        await self.sip._handle_client(reader, writer)
        return writer

    def hello(self):
        return sip.pack_audiosocket_frame(sip.KIND_UUID, uuid.uuid4().bytes)

    def test_listener_requires_loopback_or_pinned_private_addresses(self):
        self.assertEqual(self.sip.host, "127.0.0.1")
        for host, peer in (("0.0.0.0", "192.168.1.9"), ("::", "::1"),
                           ("192.168.1.8", "8.8.8.8"), ("127.0.0.1", "192.168.1.9")):
            self.assertFalse(self.sip.configure(host, peer))
        self.assertTrue(self.sip.configure("172.20.0.1", "172.20.0.2"))
        denied = asyncio.run(self.connect(self.hello(), "172.20.0.3"))
        self.assertTrue(denied.closed)
        self.assertIsNone(self.cm.snapshot()["call_id"])

    def test_peer_must_send_initial_uuid_before_call_state_changes(self):
        for frame in (b"", sip.pack_audiosocket_frame(sip.KIND_AUDIO_8K, b"\x00\x00")):
            w = asyncio.run(self.connect(frame))
            self.assertTrue(w.closed)
            self.assertIsNone(self.cm.snapshot()["call_id"])

    def test_browser_call_cannot_be_hijacked_or_hung_up(self):
        cid = self.cm.start_call()["call_id"]
        self.cm.mark_connected(cid)
        w = asyncio.run(self.connect(self.hello()))
        self.assertTrue(w.closed)
        self.assertEqual(self.cm.snapshot()["call_id"], cid)
        self.assertEqual(self.cm.snapshot()["state"], "ACTIVE")

    def test_second_connection_cannot_replace_active_sip_connection(self):
        existing = Writer()
        self.sip._active_writer = existing
        w = asyncio.run(self.connect(self.hello()))
        self.assertTrue(w.closed)
        self.assertIs(self.sip._active_writer, existing)
        self.assertFalse(existing.closed)

    def test_inbound_packets_tagged_and_invalid_after_disconnect(self):
        received = []
        self.sip.set_inbound_packet_callback(lambda *a: received.append(a))
        frames = self.hello() + sip.pack_audiosocket_frame(sip.KIND_AUDIO_8K, b"\x00\x01"*160)
        w = asyncio.run(self.connect(frames))
        self.assertTrue(w.closed)
        self.assertEqual(len(received), 1)
        pcm, identity, captured = received[0]
        self.assertEqual(len(pcm), 640)
        self.assertFalse(self.sip.media_allowed(identity, inbound=True))
        with patch.object(server, "_local_ip", return_value="127.0.0.1"):
            dash = server.DashboardServer()
        self.assertFalse(dash.remote_audio_allowed({"_sip_media": identity}))

    def test_unreserved_outgoing_call_cannot_be_answered_by_sip(self):
        cid = self.cm.start_call(direction="outgoing")["call_id"]
        w = asyncio.run(self.connect(self.hello()))
        self.assertTrue(w.closed)
        self.assertEqual(self.cm.snapshot()["state"], "RINGING")
        self.sip._running = True
        self.assertTrue(self.sip.expect_outbound(cid))
        w = asyncio.run(self.connect(self.hello()))
        self.assertTrue(w.closed)
        self.assertIsNone(self.cm.snapshot()["call_id"])

    def test_failed_call_start_never_reaches_adapter(self):
        self.cm.start_call()
        with patch("memory.config_manager.load_api_keys", side_effect=AssertionError("must not dial")), \
             patch.object(sip.ARI_CLIENT, "originate_to_mobile") as dial:
            result = calls.notify_by_call(event_type="emergencies", reason="fixture")
        self.assertFalse(result["ok"])
        dial.assert_not_called()

    def test_old_epoch_rejected_after_hold_resume(self):
        cid = self.cm.start_call()["call_id"]
        self.cm.mark_connected(cid)
        self.sip._active_call_id = cid
        self.sip._active_uuid = "fixture"
        self.sip._active_writer = Writer()
        ident = (cid, self.cm.snapshot()["media_epoch"], "fixture")
        self.assertTrue(self.sip.media_allowed(ident, inbound=True))
        self.cm.hold()
        self.cm.resume()
        self.assertFalse(self.sip.media_allowed(ident, inbound=True))
        self.sip._enqueue_frame(b"\x01\x00", ident, 0.0)
        self.assertTrue(self.sip._outbound_q.empty())


if __name__ == "__main__":
    unittest.main()
