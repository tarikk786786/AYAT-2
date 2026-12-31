"""Deterministic free-first routing tests: no real account or network."""
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import Mock, patch

import httpx
from core import multi_brain as mb, connection_settings as cs
from memory import config_manager as cm


REAL_RECORD_STAT = mb._record_stat
REAL_ROUTER_CHAT = mb.omniroute_chat


class RoutingTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.cfg = {}
        stack.enter_context(patch.object(cm, "load_api_keys", side_effect=lambda: dict(self.cfg)))
        stack.enter_context(patch.object(cs, "load_api_keys", side_effect=lambda: dict(self.cfg)))
        stack.enter_context(patch("core.security_hub.is_emergency_stopped", return_value=False))
        stack.enter_context(patch.object(cs, "tool_execution_blocked", return_value=False))
        stack.enter_context(patch.object(cs, "audit_event"))
        stack.enter_context(patch.object(mb, "_shared_system_prompt", return_value="fixture"))
        stack.enter_context(patch.object(mb, "_cache", {}))
        stack.enter_context(patch.object(mb, "_cooldowns", {}))
        stack.enter_context(patch.object(mb, "_key_idx", {}))
        stack.enter_context(patch.object(mb, "_get_keys", side_effect=self.keys))
        self.calls = []
        def handler(request):
            self.calls.append(request)
            return httpx.Response(200, json={"choices": [{"message": {"content": "fixture answer"}}]})
        client = httpx.Client(transport=httpx.MockTransport(handler))
        stack.callback(client.close)
        stack.enter_context(patch.object(mb, "_get_shared_http_client", return_value=client))
        stack.enter_context(patch.object(mb, "_record_stat"))
        self.router = stack.enter_context(patch.object(mb, "omniroute_chat", return_value={"ok": True, "text": "router answer"}))

    def keys(self, pid):
        return self.cfg.get("keys", {}).get(pid, [])

    def save(self, values, remove=()):
        for key in remove:
            self.cfg.pop(key, None)
        self.cfg.update(values)

    def test_paid_preference_cannot_override_free_candidate(self):
        self.cfg["keys"] = {"deepseek": ["fixture-paid-key"], "groq": ["fixture-free-key"]}
        result = mb.chat_with_fallback("fixture", preferred="deepseek")
        self.assertTrue(result["ok"])
        self.assertEqual(result["provider"], "groq")
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.calls[0].url.host, "api.groq.com")

    def test_disabled_ollama_discovery_does_not_probe_local_server(self):
        with patch.object(httpx, "Client") as network:
            result = mb.discover_provider_models("ollama")
        self.assertFalse(result["ok"])
        network.assert_not_called()

    def test_no_ollama_and_no_paid_only_fallback(self):
        self.cfg["keys"] = {"aimlapi": ["fixture-paid-key"]}
        for preferred, task in (("aimlapi", "reasoning"), ("ollama", "reasoning"), (None, "offline")):
            with self.subTest(preferred=preferred, task=task):
                self.assertFalse(mb.chat_with_fallback("fixture", preferred=preferred, task_type=task)["ok"])
        self.assertEqual(self.calls, [])
        self.router.assert_not_called()

    def test_preferred_selection_does_not_rotate_key_before_dispatch(self):
        self.cfg["keys"] = {"groq": ["fixture-first-key", "fixture-second-key"]}
        result = mb.chat_with_fallback("fixture", preferred="groq")
        self.assertTrue(result["ok"])
        self.assertEqual(self.calls[0].headers["authorization"], "Bearer fixture-first-key")
        self.assertEqual(mb._key_idx["groq"], 1)

    def test_openrouter_unknown_price_model_is_not_sent(self):
        self.cfg["keys"] = {"openrouter": ["fixture-free-key"]}
        with patch.dict(mb.PROVIDERS["openrouter"], {"default_model": "vendor/paid-model"}):
            self.assertFalse(mb.chat_with_fallback("fixture", preferred="openrouter")["ok"])
        self.assertEqual(self.calls, [])

    def _configure_router(self):
        self.cfg.update({"omniroute_port": "20128", "omniroute_model": "router/free-model",
                         "provider_omniroute_api_key": "fixture-router-key",
                         "keys": {"omniroute": ["fixture-router-key"]}})

    def test_router_alias_without_cost_confirmation_is_not_activated(self):
        self._configure_router()
        self.assertFalse(mb.chat_with_fallback("fixture")["ok"])
        self.router.assert_not_called()

    def test_router_confirmation_binds_exact_port_key_and_alias(self):
        self._configure_router()
        with patch.object(cs, "update_config_values", side_effect=self.save):
            result = cs.save_service("omniroute", {"omniroute_free_model_confirmation": "router/free-model"})
        self.assertTrue(result["ok"], result)
        result = mb.chat_with_fallback("fixture")
        self.assertTrue(result["ok"])
        self.router.assert_called_once()
        self.assertEqual(self.router.call_args.args, ("fixture", "router/free-model"))
        self.assertEqual(self.router.call_args.kwargs["port"], 20128)
        self.assertEqual(self.router.call_args.kwargs["client_key"], "fixture-router-key")
        for field, changed in (("omniroute_port", "20129"), ("omniroute_model", "other/model"),
                               ("provider_omniroute_api_key", "different-router-key")):
            with self.subTest(field=field):
                old = self.cfg[field]
                self.cfg[field] = changed
                self.assertFalse(mb.chat_with_fallback("fixture")["ok"])
                self.cfg[field] = old
        self.assertEqual(self.router.call_count, 1)

    def test_invalid_confirmation_cannot_be_saved(self):
        self._configure_router()
        with patch.object(cs, "update_config_values", side_effect=self.save) as save:
            result = cs.save_service("omniroute", {"omniroute_free_model_confirmation": "wrong/model"})
        self.assertFalse(result["ok"])
        save.assert_not_called()

    def test_router_env_cannot_override_confirmed_route(self):
        self._configure_router()
        with patch.object(cs, "update_config_values", side_effect=self.save):
            self.assertTrue(cs.save_service("omniroute", {"omniroute_free_model_confirmation": "router/free-model"})["ok"])
        with patch.dict("os.environ", {"OMNIROUTE_PORT": "25000", "OMNIROUTE_CLIENT_KEY": "unapproved-key"}):
            self.assertTrue(mb.chat_with_fallback("fixture")["ok"])
        self.assertEqual(self.router.call_args.kwargs["port"], 20128)
        self.assertEqual(self.router.call_args.kwargs["client_key"], "fixture-router-key")

    def test_default_router_helper_refuses_unconfirmed_route(self):
        self._configure_router()
        with patch.object(httpx, "Client") as network:
            result = REAL_ROUTER_CHAT("fixture", "router/free-model")
        self.assertFalse(result["ok"])
        network.assert_not_called()

    def test_discovery_does_not_enable_route_or_send_prompt(self):
        self._configure_router()
        with patch.object(mb, "omniroute_discover", return_value={"ok": True, "models": ["router/free-model"]}) as discover:
            result = cs.check_service("omniroute")
        self.assertTrue(result["ok"])
        self.assertFalse(result["free_route_confirmed"])
        discover.assert_called_once_with(port=20128, client_key="fixture-router-key")
        self.router.assert_not_called()

    def test_successful_completion_survives_telemetry_io_failure(self):
        self.cfg["keys"] = {"groq": ["fixture-free-key"], "openrouter": ["fixture-another-key"]}
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(mb, "STATS_FILE", Path(directory) / "stats.json"), patch.object(mb, "_record_stat", REAL_RECORD_STAT), patch.object(Path, "write_text", side_effect=OSError("fixture disk full")):
                result = mb.chat_with_fallback("fixture", task_type="fast")
        self.assertTrue(result["ok"])
        self.assertEqual(result["provider"], "groq")
        self.assertEqual(len(self.calls), 1)

    def test_changed_service_clears_confirmation(self):
        self._configure_router()
        with patch.object(cs, "update_config_values", side_effect=self.save):
            self.assertTrue(cs.save_service("omniroute", {"omniroute_free_model_confirmation": "router/free-model"})["ok"])
            self.assertTrue(cs.save_service("omniroute", {"omniroute_port": "20129"})["ok"])
        self.assertFalse(mb.chat_with_fallback("fixture")["ok"])
        self.router.assert_not_called()

if __name__ == "__main__":
    unittest.main()
