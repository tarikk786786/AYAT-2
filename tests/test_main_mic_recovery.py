"""Exercise the restored dispatch function without importing Qt or network SDKs."""
import ast
import asyncio
from pathlib import Path
import time
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch


def load_mic_sender(inputlock, types):
    root = Path(__file__).resolve().parents[1]
    tree = ast.parse((root / "main.py").read_text(encoding="utf-8"))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "JarvisLive")
    method = next(n for n in cls.body if isinstance(n, ast.AsyncFunctionDef) and n.name == "_send_realtime")
    env = {"asyncio": asyncio, "time": time, "inputlock": inputlock, "types": types}
    exec(compile(ast.Module(body=[method], type_ignores=[]), "main.py", "exec"), env)
    return env[method.name]


class MainMicRecoveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_revocation_invalidates_retained_pipeline_audio(self):
        done = asyncio.Event()
        send = AsyncMock()
        live = SimpleNamespace(
            out_queue=asyncio.Queue(), ui=SimpleNamespace(muted=False),
            _engine=SimpleNamespace(discard_microphone=Mock(side_effect=done.set)),
            session=SimpleNamespace(send_realtime_input=send),
        )
        sender = load_mic_sender(SimpleNamespace(held=lambda: False),
                                 SimpleNamespace(Blob=SimpleNamespace))
        live.out_queue.put_nowait({"data": b"pcm"})
        with patch("core.security_hub.is_permitted", return_value=False):
            task = asyncio.create_task(sender(live))
            try:
                await asyncio.wait_for(done.wait(), 1)
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        live._engine.discard_microphone.assert_called_once()
        send.assert_not_awaited()

    async def test_allowed_current_audio_still_dispatches(self):
        done = asyncio.Event()

        async def send(**kwargs):
            self.assertEqual(kwargs["audio"].data, b"pcm")
            done.set()

        live = SimpleNamespace(
            out_queue=asyncio.Queue(), ui=SimpleNamespace(muted=False),
            _engine=SimpleNamespace(discard_microphone=Mock()),
            session=SimpleNamespace(send_realtime_input=send),
        )
        sender = load_mic_sender(SimpleNamespace(held=lambda: False),
                                 SimpleNamespace(Blob=SimpleNamespace))
        live.out_queue.put_nowait({"data": b"pcm", "captured_at": time.monotonic()})
        with patch("core.security_hub.is_permitted", return_value=True):
            task = asyncio.create_task(sender(live))
            try:
                await asyncio.wait_for(done.wait(), 1)
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        live._engine.discard_microphone.assert_not_called()
