"""Deterministic speech lifecycle regressions; no audio device or cloud needed."""
import asyncio
import importlib.util
from pathlib import Path
import sys
import threading
import time
from types import ModuleType
import unittest
from unittest.mock import Mock, patch


class SpeechLifecycleTests(unittest.TestCase):
    def setUp(self):
        try:
            import numpy
        except ImportError:
            self.skipTest("numpy unavailable")
        self.np = numpy
        self.security = ModuleType("core.security_hub")
        self.security.is_emergency_stopped = Mock(return_value=False)
        self.events = ModuleType("core.event_bus")
        self.events.EVENT_BUS = Mock()
        self.modules = patch.dict(sys.modules, {
            "core.security_hub": self.security, "core.event_bus": self.events,
            "sounddevice": None,
        })
        self.modules.start()
        self.addCleanup(self.modules.stop)
        spec = importlib.util.spec_from_file_location(
            "_tts_lifecycle", Path(__file__).resolve().parents[1] / "core/tts.py")
        self.tts = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.tts)

    def worker(self, fn):
        thread = threading.Thread(target=fn, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        return thread

    def kokoro(self):
        with patch.object(self.tts.KokoroTTSEngine, "_init"):
            return self.tts.KokoroTTSEngine()

    def test_edge_cancel_during_synthesis_no_stale_audio(self):
        engine = self.tts.EdgeTTSEngine()
        started, exited = threading.Event(), threading.Event()

        async def slow(_text):
            started.set()
            try:
                await asyncio.sleep(30)
            finally:
                exited.set()

        engine._synth = slow
        player = self.tts.TTSPlayer(engine)
        done = Mock()
        with patch.object(self.tts, "_play_audio_bytes") as play:
            thread = self.worker(lambda: player.speak("hello", on_done=done))
            self.assertTrue(started.wait(2))
            player.stop()
            thread.join(2)
            self.assertFalse(thread.is_alive())
            self.assertTrue(exited.is_set())
            play.assert_not_called()
        done.assert_called_once()
        self.assertFalse(player.is_playing)
        self.assertEqual(self.events.EVENT_BUS.emit.call_args.args[0], "INTERRUPTED")

    def test_stop_between_synthesis_and_playback_rejects_audio(self):
        engine = self.tts.EdgeTTSEngine()
        player = self.tts.TTSPlayer(engine)

        async def synth(_):
            player.stop()
            return b"audio"

        engine._synth = synth
        with patch.object(self.tts, "_play_audio_bytes") as play:
            player.speak("hello")
            play.assert_not_called()

    def test_stop_blocks_second_speak_until_first_done(self):
        entered, release = threading.Event(), threading.Event()
        calls = []

        class Engine:
            def speak_cancellable(self, text, cancel):
                calls.append(text)
                entered.set()
                release.wait(2)

        player = self.tts.TTSPlayer(Engine())
        thread = self.worker(lambda: player.speak("first"))
        try:
            self.assertTrue(entered.wait(2))
            player.stop()
            player.speak("overlap")
            self.assertEqual(calls, ["first"])
        finally:
            release.set()
        thread.join(2)
        self.assertFalse(thread.is_alive())
        player.speak("next")
        self.assertEqual(calls, ["first", "next"])

    def test_kokoro_playback_failure_releases_full_queue_producer(self):
        engine = self.kokoro()
        produced = threading.Event()
        exited = threading.Event()

        def pipeline(*args, **kwargs):
            try:
                for i in range(100):
                    if i == 5:
                        produced.set()
                    yield None, None, self.np.ones(240, dtype=self.np.float32)
            finally:
                exited.set()

        def fail(*args):
            self.assertTrue(produced.wait(2))
            raise OSError("simulated device failure")

        engine._pipeline = pipeline
        with patch.object(self.tts, "_play_np", side_effect=fail):
            with self.assertRaisesRegex(OSError, "device failure"):
                engine.speak("hello")
        self.assertTrue(exited.wait(2))
        self.assertFalse(engine._lock.locked())

    def test_kokoro_stop_during_playback_drops_queued_chunks(self):
        engine = self.kokoro()
        engine._pipeline = lambda *a, **kw: iter(
            [(None, None, self.np.ones(240, dtype=self.np.float32))] * 20)
        player = self.tts.TTSPlayer(engine)

        def play(*args):
            player.stop()

        with patch.object(self.tts, "_play_np", side_effect=play) as audio:
            player.speak("hello")
            audio.assert_called_once()
        self.assertFalse(player.is_playing)

    def test_stuck_native_synthesis_does_not_overlap_pipeline(self):
        engine = self.kokoro()
        entered, release = threading.Event(), threading.Event()
        calls = []

        def pipeline(*args, **kwargs):
            calls.append(1)
            entered.set()
            release.wait(3)
            yield None, None, self.np.ones(240, dtype=self.np.float32)

        engine._pipeline = pipeline
        player = self.tts.TTSPlayer(engine)
        thread = self.worker(lambda: player.speak("first"))
        try:
            self.assertTrue(entered.wait(2))
            player.stop()
            thread.join(2)
            self.assertFalse(thread.is_alive())
            with self.assertRaisesRegex(RuntimeError, "still stopping"):
                engine.speak("second")
            self.assertEqual(calls, [1])
        finally:
            release.set()
        deadline = time.monotonic() + 2
        while engine._lock.locked() and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertFalse(engine._lock.locked())

    def test_emergency_stop_prevents_synthesis(self):
        self.security.is_emergency_stopped.return_value = True
        engine = self.tts.EdgeTTSEngine()
        engine._synth = Mock()
        with self.assertRaises(self.tts.SpeechInterrupted):
            engine.speak("hello")
        engine._synth.assert_not_called()

    def test_cancelled_playback_never_starts_device(self):
        cancel = threading.Event()
        cancel.set()
        self.tts.sd = Mock()
        with self.assertRaises(self.tts.SpeechInterrupted):
            self.tts._play_np([0.0], 24000, cancel)
        self.tts.sd.play.assert_not_called()

    def test_stop_during_device_wait_interrupts_active_stream(self):
        engine = self.kokoro()
        engine._pipeline = lambda *a, **kw: iter(
            [(None, None, self.np.ones(240, dtype=self.np.float32))] * 8)
        waiting, released = threading.Event(), threading.Event()
        self.tts.sd = Mock()

        def wait():
            waiting.set()
            released.wait(2)

        self.tts.sd.wait.side_effect = wait
        self.tts.sd.stop.side_effect = released.set
        player = self.tts.TTSPlayer(engine)
        thread = self.worker(lambda: player.speak("hello"))
        self.assertTrue(waiting.wait(2))
        player.stop()
        thread.join(2)
        self.assertFalse(thread.is_alive())
        self.tts.sd.play.assert_called_once()
        self.assertTrue(self.tts.sd.stop.called)

    def test_kokoro_empty_audio_is_failure(self):
        engine = self.kokoro()
        engine._pipeline = lambda *a, **kw: iter(())
        with self.assertRaisesRegex(RuntimeError, "no audio"):
            engine.speak("hello")

    def test_stop_only_interrupts_own_playback(self):
        cancel, other = threading.Event(), threading.Event()
        self.tts.sd = Mock()
        self.tts._active_audio = other
        self.tts._stop_audio(cancel)
        self.tts.sd.stop.assert_not_called()
        self.assertFalse(other.is_set())
        self.tts._stop_audio(other)
        self.tts.sd.stop.assert_called_once()
        self.assertTrue(other.is_set())


if __name__ == "__main__":
    unittest.main()
