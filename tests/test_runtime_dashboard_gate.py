"""Run actual controller methods with isolated provider and audio fixtures."""
import ast
import asyncio
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

SOURCE = Path(__file__).resolve().parents[1] / "main.py"


def controller_methods(*names, **namespace):
    cls = next(node for node in ast.parse(SOURCE.read_text(encoding="utf8")).body
               if isinstance(node, ast.ClassDef) and node.name == "JarvisLive")
    methods = [m for m in cls.body if getattr(m, "name", "") in names]
    assert len(methods) == len(names)
    ns = {"asyncio": asyncio, "time": time, **namespace}
    exec(compile(ast.Module(methods, []), str(SOURCE), "exec"), ns)
    return {m.name: ns[m.name] for m in methods}


class RuntimeCommandTests(unittest.TestCase):
    def test_stop_and_reconnect_are_rechecked_at_actual_send(self):
        send = controller_methods("_on_text_command")["_on_text_command"]
        session = SimpleNamespace(send_client_content=AsyncMock())
        controller = SimpleNamespace(ui=SimpleNamespace(write_log=Mock()),
            _wake_enabled=False, _awake=True, _loop=object(), session=session)
        blocked = [True]
        pending = []
        with patch("core.security_hub.tool_execution_blocked", side_effect=lambda: blocked[0]), \
             patch("asyncio.run_coroutine_threadsafe", side_effect=lambda coro, loop: pending.append(coro)):
            send(controller, "Blocked")
            self.assertEqual(pending, [])
            blocked[0] = False
            send(controller, "Revoked")
            blocked[0] = True
            asyncio.run(pending.pop())
            session.send_client_content.assert_not_called()
            blocked[0] = False
            send(controller, "Stale session")
            controller.session = SimpleNamespace(send_client_content=AsyncMock())
            asyncio.run(pending.pop())
            session.send_client_content.assert_not_called()
            controller.session = session
            send(controller, "Allowed")
            asyncio.run(pending.pop())
            session.send_client_content.assert_awaited_once_with(
                turns={"role": "user", "parts": [{"text": "Allowed"}]}, turn_complete=True)


class RuntimeSpeakerTests(unittest.IsolatedAsyncioTestCase):
    async def test_actual_playback_uses_local_mute_and_central_stop(self):
        class Stream:
            def start(self): pass
            def abort(self): pass
            def close(self): pass
            def write(self, data): self.writes.append(data)
            latency = 0.02
            def __init__(self): self.writes = []

        class OneChunk:
            def __init__(self): self.first = True
            async def get(self):
                if self.first:
                    self.first = False
                    return b"\0" * 320
                raise asyncio.CancelledError
            def get_nowait(self): raise asyncio.QueueEmpty

        for muted, stopped, speaker_writes, phone_writes in (
            (True, False, 0, 1), (False, True, 0, 0), (False, False, 1, 1)):
            with self.subTest(muted=muted, stopped=stopped):
                stream = Stream()
                play = controller_methods("_play_audio", get_output_device=lambda: None,
                    audio_devices=SimpleNamespace(resolve=lambda *_: None),
                    sd=SimpleNamespace(RawOutputStream=lambda **_: stream),
                    RECEIVE_SAMPLE_RATE=24000, CHANNELS=1, CHUNK_SIZE=1024)["_play_audio"]
                controller = SimpleNamespace(ui=SimpleNamespace(speaker_muted=muted,write_log=Mock()),
                    _playback_epoch=0, _out_latency=.02, audio_in_queue=OneChunk(),
                    _turn_done_event=None, set_speaking=Mock(),
                    _dashboard=SimpleNamespace(push_phone_outbound_audio=Mock()))
                with patch("core.security_hub.tool_execution_blocked",return_value=stopped):
                    with self.assertRaises(asyncio.CancelledError):
                        await asyncio.wait_for(play(controller), timeout=5)
                self.assertEqual(len(stream.writes), speaker_writes)
                self.assertEqual(controller._dashboard.push_phone_outbound_audio.call_count, phone_writes)
