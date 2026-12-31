"""Fail-closed text routing: no paid calls, credentials or live network."""
import importlib
from pathlib import Path
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, MagicMock, patch

try:
    import httpx
except ImportError:
    httpx = None

ROOT = Path(__file__).resolve().parent.parent


class CostPolicyTests(unittest.TestCase):
    def test_only_documented_free_models_on_exact_endpoint(self):
        from core.model_cost_policy import allows_generation
        base = "https://openrouter.ai/api/v1"
        for model in ("openrouter/free", "vendor/model:free"):
            self.assertTrue(allows_generation(base, model))
        for endpoint, model in ((base, "vendor/paid"), (base, "openrouter/auto"),
                                ("http://127.0.0.1:20128/v1", "vendor/model:free"),
                                ("https://openrouter.ai.evil.example/api/v1", "openrouter/free")):
            self.assertFalse(allows_generation(endpoint, model))

    def test_request_limits_are_fresh(self):
        from core.model_cost_policy import free_request_options
        first = free_request_options()
        first["provider"]["max_price"]["request"] = 5
        second = free_request_options()
        self.assertEqual(set(second["provider"]["max_price"].values()), {0})
        self.assertFalse(second["provider"]["allow_fallbacks"])
        self.assertEqual(second["plugins"], [])


@unittest.skipIf(httpx is None, "httpx not installed")
class RouterTests(unittest.TestCase):
    def setUp(self):
        import importlib.util
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        paths = ModuleType("core.paths")
        paths.data_dir = lambda: Path(temp.name)
        sec = ModuleType("core.security_hub")
        sec.audit_event = Mock()
        sec.is_emergency_stopped = lambda: False
        voice = ModuleType("core.voice_guard")
        voice.build_personality_context = lambda: ""
        adaptive = ModuleType("core.adaptive_intelligence")
        adaptive.ACCURACY_POLICY = ""
        adaptive.plan_turn = lambda prompt: SimpleNamespace(fresh=False)
        events = ModuleType("core.event_bus")
        events.EVENT_BUS = SimpleNamespace(emit=Mock())
        self.modules = patch.dict(sys.modules, {"core.paths": paths, "core.security_hub": sec,
            "core.voice_guard": voice, "core.adaptive_intelligence": adaptive, "core.event_bus": events})
        self.modules.start()
        self.addCleanup(self.modules.stop)
        spec = importlib.util.spec_from_file_location("_routing_cost_tests", ROOT / "core/multi_brain.py")
        self.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.m)
        self.m._get_keys = lambda pid: ["dummy-key-123"]
        self.m._shared_system_prompt = lambda: "test"
        self.m.configured_omniroute_model = lambda: "some-unverified-alias"
        self.m._record_stat = Mock()

    def test_chain_does_not_trust_free_label_or_localhost(self):
        self.assertEqual(self.m.select_provider_chain(), ["openrouter"])
        self.assertEqual(self.m.select_provider_chain("offline"), [])

    def test_paid_preference_and_omniroute_are_not_dispatched(self):
        response = Mock(status_code=200)
        response.json.return_value = {"choices":[{"message":{"content":"hello"}}]}
        with patch.object(self.m.httpx, "Client", new_callable=MagicMock) as factory:
            client = factory.return_value.__enter__.return_value
            client.post.return_value = response
            result = self.m.chat_with_fallback("hello", preferred="deepseek")
        self.assertTrue(result["ok"])
        self.assertEqual(result["provider"], "openrouter")
        self.assertEqual(client.post.call_count, 1)
        args, kw = client.post.call_args
        self.assertEqual(args[0], "https://openrouter.ai/api/v1/chat/completions")
        self.assertEqual(kw["json"]["model"], "openrouter/free")
        self.assertEqual(set(kw["json"]["provider"]["max_price"].values()), {0})
        self.assertEqual(kw["json"]["plugins"], [])

    def test_rate_limit_does_not_switch_to_paid_route(self):
        with patch.object(self.m.httpx, "Client", new_callable=MagicMock) as factory:
            client = factory.return_value.__enter__.return_value
            client.post.return_value = Mock(status_code=429)
            result = self.m.chat_with_fallback("hello")
        self.assertFalse(result["ok"])
        self.assertEqual(client.post.call_count, 1)

    def test_unverified_sarvam_speech_blocked_before_network(self):
        with patch.object(self.m.httpx, "Client", side_effect=AssertionError("network forbidden")):
            self.assertFalse(self.m.sarvam_tts("hello")["ok"])
            self.assertFalse(self.m.sarvam_stt(b"audio")["ok"])

    def test_direct_omniroute_is_blocked_before_network(self):
        with patch.object(self.m.httpx, "Client", side_effect=AssertionError("network forbidden")):
            result = self.m.omniroute_chat("hello", "some-alias", client_key="dummy")
        self.assertEqual(result["status"], "BLOCKED")


@unittest.skipIf(httpx is None, "httpx not installed")
class CompatibleAdapterTests(unittest.TestCase):
    def test_paid_model_blocked_before_http_post(self):
        from providers.llm_openai import OpenAICompatLLM
        llm = OpenAICompatLLM({"base_url":"https://api.openai.com/v1", "model":"gpt-4o"})
        with patch.object(httpx, "Client") as factory:
            with self.assertRaisesRegex(RuntimeError, "Zero-cost"):
                llm.complete([{"role":"user","content":"hi"}])
            factory.return_value.__enter__.return_value.post.assert_not_called()

    def test_free_stream_request_body(self):
        from providers.llm_openai import OpenAICompatLLM
        llm = OpenAICompatLLM({"base_url":"https://openrouter.ai/api/v1", "model":"openrouter/free"})
        body = llm._body([], None, True, None)
        self.assertTrue(body["stream"])
        self.assertEqual(set(body["provider"]["max_price"].values()), {0})
        self.assertFalse(body["provider"]["allow_fallbacks"])


if __name__ == "__main__":
    unittest.main()
