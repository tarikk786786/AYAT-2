"""Exercise the actual fallback voice engine using deterministic PCM and providers."""
import asyncio
import struct
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from providers.engine_pipeline import PipelineEngine, _pcm_of


def frame(value=2000, ms=100):
    return struct.pack("<h", value) * (16 * ms)


class SpeechRecognition:
    def __init__(self):
        self.entered = asyncio.Event()
        self.release = asyncio.Event()
        self.calls = []
        self.active = 0
        self.peak = 0

    async def transcribe(self, pcm, rate):
        self.calls.append((pcm, rate))
        self.active += 1
        self.peak = max(self.peak, self.active)
        try:
            if len(self.calls) == 1:
                self.entered.set()
                await self.release.wait()
            return "heard"
        finally:
            self.active -= 1


class VoiceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.stt = SpeechRecognition()
        self.logs = []
        self.engine = PipelineEngine(SimpleNamespace(caps={}), self.stt, log=self.logs.append)
        self.engine.auto_turn = True
        self.engine.send_client_content = AsyncMock()

    async def asyncTearDown(self):
        self.stt.release.set()
        await self.engine.close()

    async def utterance(self, value):
        for _ in range(4):
            await self.engine.send_realtime_input(audio=frame(value))
        for _ in range(8):
            await self.engine.send_realtime_input(audio=frame(0))

    async def test_second_complete_utterance_waits_for_busy_stt(self):
        await self.utterance(2000)
        await asyncio.wait_for(self.stt.entered.wait(), 1)
        await self.utterance(3000)
        self.stt.release.set()
        await asyncio.wait_for(self.engine._stt_job, 1)
        self.assertEqual(len(self.stt.calls), 2)
        self.assertEqual(self.stt.peak, 1)
        self.assertIn(frame(3000), self.stt.calls[1][0])
        self.assertEqual(self.engine.send_client_content.await_count, 2)

    async def test_overload_keeps_only_latest_complete_utterance(self):
        await self.utterance(2000)
        await asyncio.wait_for(self.stt.entered.wait(), 1)
        await self.utterance(3000)
        await self.utterance(4000)
        self.stt.release.set()
        await asyncio.wait_for(self.engine._stt_job, 1)
        self.assertEqual(len(self.stt.calls), 2)
        self.assertIn(frame(4000), self.stt.calls[1][0])
        self.assertNotIn(frame(3000), self.stt.calls[1][0])
        self.assertTrue(any("replaced" in line.lower() for line in self.logs))

    async def test_close_discards_waiting_audio_and_buffer(self):
        await self.utterance(2000)
        await asyncio.wait_for(self.stt.entered.wait(), 1)
        await self.utterance(3000)
        await self.engine.send_realtime_input(audio=frame(4000))
        await self.engine.close()
        self.assertEqual(len(self.stt.calls), 1)
        self.assertEqual(self.engine._mic_bytes, 0)
        self.assertEqual(self.engine._mic, [])
        self.assertIsNone(self.engine._pending_stt)
        self.assertEqual(self.engine.send_client_content.await_count, 0)

    async def test_invalid_pcm_does_not_accumulate_or_raise(self):
        for data in ({"data": 4000}, {"data": -1}, {"data": "not base64!"}, {"data": [1, 2]}, b"\x01"):
            with self.subTest(data=data):
                await self.engine.send_realtime_input(audio=data)
        self.assertEqual(self.engine._mic_bytes, 0)
        await self.engine.send_realtime_input(audio=frame() + b"\xff")
        self.assertEqual(self.engine._mic_bytes, len(frame()))

    async def test_oversize_frame_is_not_transcribed(self):
        await self.engine.send_realtime_input(audio=b"\x00\x00" * (16000 * 31))
        self.assertEqual(self.engine._mic_bytes, 0)
        self.assertIsNone(self.engine._stt_job)

    async def test_idle_silence_retains_only_exact_preroll(self):
        await self.engine.send_realtime_input(audio=frame(0, 10000))
        self.assertEqual(self.engine._mic_bytes, 9600)
        self.assertIsNone(self.engine._stt_job)

    async def test_revoked_before_worker_starts_is_not_replayed_after_resume(self):
        await self.utterance(2000)
        self.engine.discard_microphone()
        await asyncio.wait_for(self.engine._stt_job, 1)
        self.assertEqual(self.stt.calls, [])

    async def test_gate_exception_fails_closed(self):
        def unavailable():
            raise OSError("permission store unavailable")
        self.engine._mic_allowed = unavailable
        await self.utterance(2000)
        self.assertEqual(self.engine._mic_bytes, 0)
        self.assertIsNone(self.engine._stt_job)

    async def test_permission_revoked_during_recognition_discards_result_and_pending(self):
        allowed = True
        self.engine._mic_allowed = lambda: allowed
        await self.utterance(2000)
        await asyncio.wait_for(self.stt.entered.wait(), 1)
        await self.utterance(3000)
        allowed = False
        self.stt.release.set()
        await asyncio.wait_for(self.engine._stt_job, 1)
        self.assertEqual(len(self.stt.calls), 1)
        self.assertEqual(self.engine.send_client_content.await_count, 0)
        self.assertEqual(self.engine._mic_bytes, 0)

    async def test_permission_denied_before_ptt_flush(self):
        self.engine.auto_turn = False
        allowed = True
        self.engine._mic_allowed = lambda: allowed
        await self.engine.send_realtime_input(audio=frame())
        allowed = False
        self.stt.release.set()
        self.assertEqual(await self.engine.flush_microphone(), "")
        self.assertEqual(self.stt.calls, [])
        self.assertEqual(self.engine._mic_bytes, 0)

    def test_pcm_sdk_blob_and_dict_contract(self):
        self.assertEqual(_pcm_of(SimpleNamespace(data=frame())), frame())
        self.assertEqual(_pcm_of({"data": frame()}), frame())
        self.assertEqual(_pcm_of({"data": "AQI="}), b"\x01\x02")
        self.assertEqual(_pcm_of({"data": 12}), b"")


if __name__ == "__main__":
    unittest.main()
