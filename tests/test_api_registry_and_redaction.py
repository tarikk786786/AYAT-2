"""Regression tests for provider redaction, cost-policy preservation, and multi-key failover."""
from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from core import api_key_health, legacy_migration, model_cost_policy, multi_brain as mb
from memory import memory_manager as mm


def _synthetic_keys() -> list[tuple[str, str]]:
    return [
        ("google_aq", "AQ." + "Ab8RN6" + "X" * 34),
        ("google_aiza", "AIza" + "Sy" + "B" * 30),
        ("openai_sk", "sk-" + "a1b2c3d4" * 4),
        ("nvidia", "nvapi-" + "Z" * 32),
        ("groq", "gsk_" + "Y" * 32),
        ("huggingface", "hf_" + "W" * 32),
        ("vercel", "vcp_" + "V" * 32),
        ("gh_classic", "ghp_" + "U" * 36),
        ("gh_pat", "github_pat_" + "T" * 30),
    ]


class ApiRegistryAndRedactionTests(unittest.TestCase):
    def test_all_provider_key_prefixes_redacted_and_blocked(self):
        for label, fake in _synthetic_keys():
            with self.subTest(prefix=label):
                redacted = api_key_health.redact_error(f"upstream failed with {fake}")
                self.assertNotIn(fake, redacted)
                self.assertIn("[REDACTED]", redacted)

                migrated = legacy_migration.sanitize_export({"facts": {"note": f"val {fake}"}})
                self.assertEqual(migrated["importedCount"], 0)
                self.assertEqual(len(migrated["skipped"]), 1)

                msg = mm.remember("test_key_guard", f"secret {fake}", "notes")
                self.assertIn("Refused", msg)

    def test_defaults_preserve_openrouter_free_and_cost_policy(self):
        self.assertEqual(mb.PROVIDERS["openrouter"]["default_model"], "openrouter/free")
        self.assertEqual(mb.PROVIDERS["openrouter"]["vision_model"], "nvidia/nemotron-3.5-super-vl:free")
        self.assertEqual(mb.PROVIDERS["nvidia"]["default_model"], "nvidia/nemotron-3.5-super-vl-120b-a12b")
        self.assertEqual(mb.PROVIDERS["deepseek"]["default_model"], "deepseek-v4-pro")
        self.assertFalse(mb.PROVIDERS["deepseek"]["free_or_local"])
        self.assertFalse(mb.PROVIDERS["aimlapi"]["free_or_local"])
        self.assertTrue(model_cost_policy.allows_generation(
            mb.PROVIDERS["openrouter"]["base_url"], mb.PROVIDERS["openrouter"]["default_model"]))
        self.assertTrue(model_cost_policy.allows_generation(
            mb.PROVIDERS["openrouter"]["base_url"], mb.PROVIDERS["openrouter"]["vision_model"]))
        self.assertFalse(model_cost_policy.allows_generation(
            mb.PROVIDERS["deepseek"]["base_url"], mb.PROVIDERS["deepseek"]["default_model"]))

    def test_multi_key_failover_recovers_from_401(self):
        k1, k2 = "sk-" + "dead" * 6, "sk-" + "live" * 6
        resp_401 = MagicMock(status_code=401)
        resp_200 = MagicMock(status_code=200)
        resp_200.json.return_value = {"choices": [{"message": {"content": "Recovered!"}}]}

        with patch.object(mb, "select_provider_chain", return_value=["openrouter"]), \
             patch.object(mb, "_shared_system_prompt", return_value=""), \
             patch.object(mb, "_record_stat"), \
             patch.object(mb, "_cooldowns", {}), \
             patch.object(mb, "_get_keys", return_value=[k1, k2]), \
             patch.object(mb, "_next_key", return_value=k1), \
             patch("httpx.Client") as client:
            post = client.return_value.__enter__.return_value.post
            post.side_effect = [resp_401, resp_200]
            res = mb.chat_with_fallback("hello", task_type="reasoning")

        self.assertTrue(res["ok"])
        self.assertEqual(res["text"], "Recovered!")
        self.assertEqual(post.call_count, 2)
        self.assertIn(k2, post.call_args_list[1].kwargs["headers"]["Authorization"])

    def test_openrouter_uses_free_vision_model_for_images(self):
        resp_200 = MagicMock(status_code=200)
        resp_200.json.return_value = {"choices": [{"message": {"content": "Saw image"}}]}

        with patch.object(mb, "select_provider_chain", return_value=["openrouter"]), \
             patch.object(mb, "_shared_system_prompt", return_value=""), \
             patch.object(mb, "_record_stat"), \
             patch.object(mb, "_next_key", return_value="test-key"), \
             patch("httpx.Client") as client:
            post = client.return_value.__enter__.return_value.post
            post.return_value = resp_200
            res = mb.chat_with_fallback("what is this?", images=[{"url": "https://example.com/p.jpg"}])

        self.assertTrue(res["ok"])
        self.assertEqual(res["model"], "nvidia/nemotron-3.5-super-vl:free")
        self.assertEqual(post.call_args.kwargs["json"]["model"], "nvidia/nemotron-3.5-super-vl:free")


if __name__ == "__main__":
    unittest.main()
