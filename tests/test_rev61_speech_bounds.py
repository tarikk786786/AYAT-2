"""Deterministic regression tests for the production voice pipeline."""
import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from core.voice_routing_policy import split_speech_chunks
from providers.engine_pipeline import PipelineEngine, _take_sentences


class ChunkTests(unittest.TestCase):
    def test_multi_chunk_unbroken_token(self):
        source = "x" * 1500
        chunks, pending = _take_sentences(source)
        self.assertEqual("".join(chunks) + pending, source)
        self.assertTrue(all(0 < len(c) <= 320 for c in chunks))
        self.assertLessEqual(len(pending), 320)

    def test_punctuation_after_limit_does_not_bypass_limit(self):
        chunks, pending = _take_sentences("hello " * 150 + "done. ")
        self.assertTrue(chunks)
        self.assertTrue(all(len(c) <= 320 for c in chunks))
        self.assertEqual(" ".join([*chunks, pending]).split(),
                         ("hello " * 150 + "done. ").split())

    def test_hindi_urdu_punctuation_and_short_tail(self):
        chunks, pending = _take_sentences("नमस्ते।آپ کیسے ہیں؟ unfinished")
        self.assertEqual(chunks, ["नमस्ते।", "آپ کیسے ہیں؟"])
        self.assertEqual(pending, "unfinished")

    def test_bad_public_chunk_sizes_rejected(self):
        for value in (0, -1, False, 1.5, "10"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                split_speech_chunks("hello", value)
        self.assertEqual(split_speech_chunks("hello", 1), list("hello"))


class VoiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_empty_provider_reports_voice_not_model_error(self):
        async def speak(text):
            yield b""
        engine = PipelineEngine(SimpleNamespace(caps={}), tts=SimpleNamespace(speak=speak))
        engine._report = Mock()
        self.assertFalse(await engine._speak("Namaste"))
        self.assertEqual(engine._report.call_args.args[0], "the voice")
        self.assertIn("no audio", str(engine._report.call_args.args[2]))
        self.assertTrue(engine._queue.empty())
        await engine.close()

    async def test_audio_and_cancellation(self):
        async def speak(text):
            yield b"\x01\x00"
            if text == "cancel":
                raise asyncio.CancelledError
        engine = PipelineEngine(SimpleNamespace(caps={}), tts=SimpleNamespace(speak=speak))
        engine._report = Mock()
        self.assertTrue(await engine._speak("Namaste"))
        with self.assertRaises(asyncio.CancelledError):
            await engine._speak("cancel")
        engine._report.assert_not_called()
        await engine.close()

    async def test_generation_preserves_exact_unbroken_model_text(self):
        source = "x" * 900 + "। अंतिम"
        async def chat(messages, tools):
            yield {"text": source}
        spoken = []
        async def speak(text):
            spoken.append(text)
            yield b"\x01\x00"
        engine = PipelineEngine(SimpleNamespace(caps={}, chat=chat),
                                tts=SimpleNamespace(speak=speak))
        await engine._generate()
        self.assertTrue(spoken)
        self.assertTrue(all(len(piece) <= 320 for piece in spoken))
        self.assertEqual(engine._history[-1]["content"], source)
        await engine.close()
