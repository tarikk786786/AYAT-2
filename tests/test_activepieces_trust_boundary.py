"""Regression tests for the connector trust lifecycle (no live network)."""
from contextlib import ExitStack
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from core import activepieces_gateway as gateway, connection_settings as settings, mcp_registry as mcp
from core import security_hub
from memory import config_manager


class ActivepiecesTrustBoundary(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.cfg = {}
        folder = self.stack.enter_context(tempfile.TemporaryDirectory())
        self.stack.enter_context(patch.object(mcp, "REG_FILE", Path(folder) / "registry.json"))
        self.stack.enter_context(patch.object(gateway, "HISTORY_FILE", Path(folder) / "history.json"))
        for module in (gateway, settings, config_manager):
            self.stack.enter_context(patch.object(module, "load_api_keys", side_effect=lambda: self.cfg.copy()))
        def update(values, remove=()):
            self.cfg.update(values)
            for key in remove:
                self.cfg.pop(key, None)
        for module in (settings, config_manager):
            self.stack.enter_context(patch.object(module, "update_config_values", side_effect=update))
        for module in (gateway, settings, mcp):
            self.stack.enter_context(patch.object(module, "audit_event"))
        self.stack.enter_context(patch.object(security_hub, "tool_execution_blocked", return_value=False))
        self.stack.enter_context(patch.object(settings, "tool_execution_blocked", return_value=False))
        self.stack.enter_context(patch.object(gateway, "is_emergency_stopped", return_value=False))
        self.endpoint = "https://connector.example.invalid/mcp"

    def test_explicit_stage_approval_then_remove_no_recreation(self):
        self.assertTrue(settings.save_service("activepieces", {
            "activepieces_mcp_url": self.endpoint, "activepieces_token": "fixture-not-a-secret"
        })["ok"])
        server, = mcp.list_servers()
        self.assertFalse(server["approved"])
        self.assertFalse(server["enabled"])
        with patch.object(mcp, "list_server_tools", return_value={"ok": True, "tools": []}) as probe:
            self.assertFalse(gateway.discover_activepieces_tools()["ok"])
            probe.assert_not_called()
            self.assertTrue(mcp.set_server_approved("activepieces", True)["ok"])
            self.assertTrue(gateway.discover_activepieces_tools()["ok"])
            probe.assert_called_once_with("activepieces")
            probe.reset_mock()
            self.assertTrue(mcp.remove_server("activepieces")["ok"])
            self.assertFalse(gateway.discover_activepieces_tools()["ok"])
            self.assertEqual(gateway.get_gateway_status()["state"], "PERMISSION DENIED")
            probe.assert_not_called()
        self.assertEqual(mcp.list_servers(), [])

    def test_missing_registration_never_auto_trusts_config(self):
        self.cfg["activepieces_mcp_url"] = self.endpoint
        with patch.object(mcp, "list_server_tools") as probe:
            self.assertFalse(gateway.discover_activepieces_tools()["ok"])
            probe.assert_not_called()
        self.assertEqual(mcp.list_servers(), [])

    def test_service_token_bound_to_configured_exact_remote_endpoint(self):
        self.cfg.update(activepieces_mcp_url=self.endpoint, activepieces_token="fixture-not-a-secret")
        for endpoint, transport in ((self.endpoint + "/different", "streamable-http"),
                                    ("https://elsewhere.example.invalid/mcp", "streamable-http"),
                                    (self.endpoint, "stdio")):
            with self.subTest(endpoint=endpoint, transport=transport):
                self.assertNotIn("Authorization", mcp._remote_headers_for_server({
                    "name": "activepieces", "endpoint": endpoint, "transport": transport}))
        self.assertEqual(mcp._remote_headers_for_server({
            "name": "activepieces", "endpoint": self.endpoint, "transport": "streamable-http"
        })["Authorization"], "Bearer fixture-not-a-secret")

    def test_endpoint_rotation_requires_explicit_credential_and_reapproval(self):
        self.assertTrue(settings.save_service("activepieces", {
            "activepieces_mcp_url": self.endpoint, "activepieces_token": "fixture-not-a-secret"
        })["ok"])
        self.assertTrue(mcp.set_server_approved("activepieces", True)["ok"])
        target = "https://different.example.invalid/mcp"
        self.assertFalse(settings.save_service("activepieces", {"activepieces_mcp_url": target})["ok"])
        self.assertEqual(self.cfg["activepieces_mcp_url"], self.endpoint)
        self.assertTrue(settings.save_service("activepieces", {
            "activepieces_mcp_url": target, "activepieces_token": "different-fixture"
        })["ok"])
        server, = mcp.list_servers()
        self.assertEqual(server["endpoint"], target)
        self.assertFalse(server["approved"])
        self.assertFalse(server["enabled"])
        self.assertTrue(settings.disconnect_service("activepieces")["ok"])
        self.assertEqual(mcp.list_servers(), [])
        self.assertNotIn("activepieces_token", self.cfg)

    def test_no_redirect_on_legacy_service_probe(self):
        self.cfg.update(activepieces_url="https://connector.example.invalid", activepieces_token="fixture-not-a-secret")
        with patch("urllib.request.build_opener") as opener:
            opener.return_value.open.side_effect = OSError("offline")
            self.assertEqual(gateway.get_gateway_status()["state"], "OFFLINE")
            redirect_handler = opener.call_args.args[1]
            self.assertIsNone(redirect_handler.redirect_request(None, None, 302, "", {}, "https://elsewhere.example.invalid"))


if __name__ == "__main__":
    unittest.main()
