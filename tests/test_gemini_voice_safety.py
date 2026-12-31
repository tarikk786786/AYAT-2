"""Offline regression tests for owner-attested Gemini and voice maintenance."""
import asyncio
import hashlib
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
from types import ModuleType
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parent.parent


class GeminiCostTests(unittest.TestCase):
    def setUp(self):
        from core import model_cost_policy
        self.policy = model_cost_policy
        upgrader = ModuleType("core.upgrader")
        upgrader.load_cached_models = lambda: {}
        spec = importlib.util.spec_from_file_location("_gemini_cost_test", ROOT / "core/gemini.py")
        self.g = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"core.upgrader": upgrader}):
            spec.loader.exec_module(self.g)

    def test_key_attestation_is_explicit_and_bound_to_key(self):
        with patch.dict(os.environ, {"AYAT_GEMINI_FREE_KEY_SHA256": ""}):
            self.assertFalse(self.policy.gemini_owner_attested_free("example"))
        digest = hashlib.sha256(b"example").hexdigest()
        with patch.dict(os.environ, {"AYAT_GEMINI_FREE_KEY_SHA256": digest}):
            self.assertTrue(self.policy.gemini_owner_attested_free("example"))
            self.assertFalse(self.policy.gemini_owner_attested_free("changed"))

    def test_unattested_sdk_client_and_live_blocked(self):
        with patch.dict(os.environ, {"AYAT_GEMINI_FREE_KEY_SHA256": ""}):
            with self.assertRaisesRegex(RuntimeError, "billing unverified"):
                self.g.client(key="dummy")
            with self.assertRaisesRegex(RuntimeError, "billing unverified"):
                asyncio.run(self.g._live_turn([], "", "dummy", 1))

    def test_unattested_rest_uses_permitted_fallback_only(self):
        with patch.dict(os.environ, {"AYAT_GEMINI_FREE_KEY_SHA256": ""}), patch.object(self.g, "_provider_settings", return_value=("", False)), patch.object(self.g, "_multibrain_fallback", return_value="fallback") as fallback, patch.object(self.g, "client") as client:
            self.assertEqual(self.g.call("hello", key="dummy"), "fallback")
        fallback.assert_called_once()
        client.assert_not_called()


class VoiceMaintenanceTests(unittest.TestCase):
    def setUp(self):
        try:
            import numpy
        except ImportError:
            self.skipTest("numpy unavailable")
        spec = importlib.util.spec_from_file_location("_tts_maintenance", ROOT / "core/tts.py")
        self.tts = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"sounddevice": None}):
            spec.loader.exec_module(self.tts)

    def test_missing_kokoro_does_not_install(self):
        with patch.dict(sys.modules, {"kokoro": None}), patch.object(subprocess, "run") as run:
            with self.assertRaisesRegex(RuntimeError, "approved maintenance"):
                self.tts._import_kokoro_pipeline()
            run.assert_not_called()

    def test_only_approved_hindi_female_kokoro_models(self):
        with patch.object(self.tts.KokoroTTSEngine, "_init"):
            self.assertEqual(self.tts.KokoroTTSEngine("hm_omega").voice, "hf_alpha")
            self.assertEqual(self.tts.KokoroTTSEngine("hf_beta").voice, "hf_beta")

    def test_unverified_elevenlabs_blocks_without_http(self):
        with self.assertRaisesRegex(RuntimeError, "billing unverified"):
            self.tts.ElevenLabsTTSEngine("dummy").speak("hello")

    def test_stop_without_audio_device(self):
        player = self.tts.TTSPlayer(Mock())
        player._playing = True
        player.stop()
        self.assertFalse(player.is_playing)


if __name__ == "__main__":
    unittest.main()
