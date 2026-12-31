"""Regression: profile encryption must not break other JSON consumers."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import mcp_registry as mcp, oskey, protected_profile, secretstore, settings_service


class RegistryContractTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "mcp.json"
        for obj, name, val in (
            (mcp, "REG_FILE", self.path), (mcp, "audit_event", lambda *_: None),
            (secretstore, "os_key", True), (oskey, "key", lambda: b"x" * 32),
        ):
            p = patch.object(obj, name, val)
            p.start()
            self.addCleanup(p.stop)

    def test_generic_json_helper_preserves_shared_contract(self):
        settings_service._atomic_write_json(self.path, {"servers": []})
        self.assertEqual(json.loads(self.path.read_bytes()), {"servers": []})

    def test_ordinary_registration_round_trip(self):
        self.assertTrue(mcp.register_server("fixture", "stdio", "test-command")["ok"])
        self.assertEqual(mcp.list_servers()[0]["name"], "fixture")
        self.assertFalse(mcp.list_servers()[0]["approved"])
        self.assertEqual(json.loads(self.path.read_bytes())["servers"][0]["name"], "fixture")
        with patch("core.security_hub.tool_execution_blocked", return_value=False):
            self.assertTrue(mcp.set_server_approved("fixture", True)["ok"])
        self.assertTrue(mcp.list_servers()[0]["enabled"])
        self.assertTrue(mcp.set_server_enabled("fixture", False)["ok"])
        self.assertFalse(mcp.list_servers()[0]["enabled"])

    def test_candidate_envelope_remains_readable_and_protected(self):
        self.path.write_bytes(protected_profile.encode({"servers": [{
            "name": "first", "transport": "stdio", "endpoint": "fixture",
            "approved": False, "enabled": False}]}))
        self.assertEqual(mcp.list_servers()[0]["name"], "first")
        self.assertTrue(mcp.register_server("second", "stdio", "fixture2")["ok"])
        data, protected = protected_profile.decode(self.path.read_bytes())
        self.assertTrue(protected)
        self.assertEqual([s["name"] for s in data["servers"]], ["first", "second"])

    def test_unreadable_registry_preserved_on_mutation(self):
        original = b'{"servers":'
        self.path.write_bytes(original)
        self.assertEqual(mcp.list_servers(), [])
        self.assertFalse(mcp.register_server("fixture", "stdio", "test-command")["ok"])
        with patch("core.security_hub.tool_execution_blocked", return_value=False):
            self.assertFalse(mcp.set_server_approved("fixture", True)["ok"])
        self.assertFalse(mcp.set_server_enabled("fixture", True)["ok"])
        self.assertFalse(mcp.remove_server("fixture")["ok"])
        self.assertEqual(self.path.read_bytes(), original)

    def test_profile_still_protected(self):
        profile = self.root / "profile.json"
        settings_service.update_settings({"mode": "caring"}, path=profile)
        self.assertEqual(settings_service.load_settings(profile)["mode"], "caring")
        self.assertEqual(json.loads(profile.read_bytes())["format"], protected_profile.FORMAT)


if __name__ == "__main__":
    unittest.main()
