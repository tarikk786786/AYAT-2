"""Offline tests for LiveKit token scope, registry integrity and revocation."""
import base64
import concurrent.futures
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import livekit_calling as lk
from dashboard import server
from fastapi.testclient import TestClient


class LiveKitRoomSecurity(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "paired.json"
        for p in (
            patch.object(lk, "DEVICES_FILE", self.path),
            patch.object(lk, "audit_event"),
            patch.object(lk, "is_emergency_stopped", return_value=False),
            patch.object(lk, "is_permitted", return_value=True),
            patch.object(lk, "_approval_tickets", {}),
            patch.object(lk, "_used_nonces", {}),
            patch.object(lk, "get_livekit_config", return_value={
                "url": "wss://fixture.invalid", "api_key": "fixture", "api_secret": "fixture-secret"}),
        ):
            p.start()
            self.addCleanup(p.stop)

    def pair(self, name="fixture"):
        result = lk.pair_mobile_device(name)
        self.assertTrue(result["ok"], result)
        return result

    def token(self, dev, room="", **kw):
        return lk.issue_livekit_token(dev["device_id"], room, device_secret=dev["device_secret"], **kw)

    @staticmethod
    def payload(token):
        segment = token.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(segment + "=" * (-len(segment) % 4)))

    def test_device_can_only_join_assigned_room(self):
        a, b = self.pair("A"), self.pair("B")
        self.assertNotEqual(a["room"], b["room"])
        self.assertFalse(self.token(a, b["room"])["ok"])
        self.assertFalse(self.token(a, "arbitrary-room")["ok"])
        tok = self.token(a)
        self.assertEqual(tok["room"], a["room"])
        self.assertEqual(self.payload(tok["token"])["video"]["room"], a["room"])

    def test_grants_are_mic_only_no_data_and_ttl_clamped(self):
        a = self.pair()
        tok = self.token(a, ttl_sec=99999)
        payload = self.payload(tok["token"])
        self.assertEqual(tok["ttl_sec"], 300)
        self.assertEqual(payload["exp"] - payload["nbf"], 305)
        self.assertTrue(payload["video"]["canPublish"])
        self.assertEqual(payload["video"]["canPublishSources"], ["microphone"])
        self.assertFalse(payload["video"]["canPublishData"])
        with patch.object(lk, "is_permitted", return_value=False):
            payload = self.payload(self.token(a)["token"])
            self.assertFalse(payload["video"]["canPublish"])
            self.assertFalse(payload["video"]["canPublishData"])

    def test_insecure_remote_url_refused_loopback_developer_allowed(self):
        a = self.pair()
        for url, allowed in (("ws://192.168.1.8:7880", False), ("ws://127.0.0.1:7880", True),
                             ("ws://localhost:7880", True), ("https://fixture.invalid", False),
                             ("wss://user:pass@fixture.invalid", False)):
            with self.subTest(url=url), patch.object(lk, "get_livekit_config", return_value={
                    "url": url, "api_key": "fixture", "api_secret": "fixture"}):
                self.assertEqual(self.token(a)["ok"], allowed)

    def test_legacy_record_migration_never_adopts_caller_room(self):
        a = self.pair()
        raw = json.loads(self.path.read_text())
        del raw[a["device_id"]]["room"]
        self.path.write_text(json.dumps(raw))
        self.assertFalse(self.token(a, "attacker-room")["ok"])
        first = self.token(a)
        self.assertTrue(first["ok"])
        self.assertEqual(self.token(a)["room"], first["room"])
        self.assertNotEqual(first["room"], a["room"])

    def test_concurrent_pairing_preserves_all_records(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            devices = list(pool.map(lambda i: self.pair(str(i)), range(20)))
        raw = json.loads(self.path.read_text())
        self.assertEqual(len(raw), 20)
        self.assertEqual(len({d["room"] for d in devices}), 20)
        self.assertEqual(list(self.path.parent.glob(".paired-*")), [])

    def test_corrupt_registry_not_overwritten_and_revocation_fails_closed(self):
        a = self.pair()
        self.path.write_bytes(b"{bad json")
        self.assertFalse(lk.pair_mobile_device("new")["ok"])
        self.assertFalse(self.token(a)["ok"])
        self.assertFalse(lk.revoke_mobile_device(a["device_id"])["ok"])
        self.assertEqual(self.path.read_bytes(), b"{bad json")

    def test_failed_registry_replace_leaves_previous_bytes(self):
        a = self.pair()
        before = self.path.read_bytes()
        with patch("core.livekit_calling.os.replace", side_effect=OSError("fixture")):
            self.assertFalse(lk.pair_mobile_device("new")["ok"])
            self.assertFalse(lk.revoke_mobile_device(a["device_id"])["ok"])
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.path.parent.glob(".paired-*")), [])

    def test_revoke_during_issue_is_rechecked(self):
        a = self.pair()
        def config_after_revoke():
            lk.revoke_mobile_device(a["device_id"])
            return {"url": "wss://fixture.invalid", "api_key": "fixture", "api_secret": "fixture"}
        with patch.object(lk, "get_livekit_config", side_effect=config_after_revoke):
            self.assertFalse(self.token(a)["ok"])

    def test_revoke_all_blocks_issue_and_clears_approval_tickets(self):
        a, b = self.pair("A"), self.pair("B")
        ticket = lk.create_approval_ticket(a["device_id"], "shutdown", {})
        self.assertTrue(ticket["ok"])
        self.assertEqual(lk.revoke_all_mobile_devices()["revoked"], 2)
        self.assertFalse(self.token(a)["ok"])
        self.assertFalse(self.token(b)["ok"])
        self.assertFalse(lk._approval_tickets)

    def test_authenticated_revoke_routes(self):
        a, b = self.pair("A"), self.pair("B")
        with patch.object(server, "_local_ip", return_value="127.0.0.1"):
            srv = server.DashboardServer()
        with TestClient(srv.app) as client:
            self.assertEqual(client.post("/api/call/livekit/revoke-all").status_code, 401)
            bearer = client.post("/login", json={"pin": srv.new_key()}).json()["token"]
            headers = {"Authorization": "Bearer " + bearer}
            result = client.post("/api/call/livekit/revoke", headers=headers, json={"device_id": a["device_id"]})
            self.assertTrue(result.json()["ok"])
            self.assertFalse(self.token(a)["ok"])
            self.assertTrue(self.token(b)["ok"])
            result = client.post("/api/call/livekit/revoke-all", headers=headers)
            self.assertEqual(result.json()["revoked"], 1)
            self.assertFalse(self.token(b)["ok"])


if __name__ == "__main__":
    unittest.main()
