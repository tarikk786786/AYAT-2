import ast
import asyncio
import threading
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from core import extension_tasks as tasks, watch_link
from memory import config_manager


@pytest.fixture
def allowed(monkeypatch):
    monkeypatch.setattr(tasks.policy, "is_permitted", lambda _: True)
    monkeypatch.setattr(tasks.policy, "tool_execution_blocked", lambda: False)
    monkeypatch.setattr(tasks.policy, "verify_brain_integrity", lambda: {"ok": True})
    monkeypatch.setattr(tasks.policy, "audit_event", lambda *a, **kw: None)
    monkeypatch.setattr(config_manager, "load_api_keys", lambda: {
        **{k + "_token": "fixture" for k in ["hermes", "openclaw", "letta"]},
        "letta_agent_id": "agent-123"})


def test_denied(monkeypatch, allowed):
    with pytest.raises(PermissionError):
        tasks.run_job("Hermes", "test", threading.Event())
    monkeypatch.setattr(tasks.policy, "tool_execution_blocked", lambda: True)
    with pytest.raises(PermissionError):
        tasks.check_access()


@pytest.mark.parametrize("action,port,verb", [
    ("Hermes", 8642, "POST"), ("OpenClaw", 18789, "POST"),
    ("Read Letta", 8283, "GET"), ("Replace Letta", 8283, "PATCH")])
def test_agent_protocol(action, port, verb, monkeypatch, allowed):
    pytest.importorskip("langgraph.graph")
    seen = []
    def handler(req):
        seen.append((req.url.host, req.url.port, req.method))
        assert req.headers["Authorization"] == "Bearer fixture"
        if port == 8283:
            assert req.url.path == "/v1/agents/agent-123/core-memory/blocks/ayat"
            return httpx.Response(200, json={"label": "ayat", "value": "example"})
        assert req.url.path == "/v1/chat/completions"
        return httpx.Response(200, json={"choices": [{"message": {"content": "example"}}]})
    original = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kw: original(transport=httpx.MockTransport(handler), **kw))
    answer = tasks.run_job(action, "example", threading.Event(), approved=True)
    assert seen == [("127.0.0.1", port, verb)]
    assert "UNTRUSTED" in answer and "example" in answer


def test_cancelled_task_never_sends(allowed):
    pytest.importorskip("langgraph.graph")
    event = threading.Event()
    event.set()
    with pytest.raises(InterruptedError):
        tasks.run_job("Hermes", "test", event, approved=True)


def test_watch_ticket(allowed, monkeypatch):
    clock = [12]
    monkeypatch.setattr(watch_link, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    header = "Bearer " + watch_link.issue()
    assert watch_link.status(header)["scope"] == "status"
    assert not watch_link.status(header + "x")
    clock[0] += 1800
    assert not watch_link.status(header)
    fresh = "Bearer " + watch_link.issue()
    watch_link.revoke()
    assert not watch_link.status(fresh)


def test_audio_frame_boundaries():
    import numpy as np
    pytest.importorskip("livekit.rtc")
    from core.webrtc_audio import Duplex
    processor = Duplex()
    for n in (1024, 480, 160, 960, 512, 1024):
        processor.playback(bytes(4800))
        audio = np.zeros((n, 1), dtype=np.int16)
        assert processor.capture(audio).shape == audio.shape
        assert len(processor.pending[0]) < 320
    processor.clear()
    assert not any(processor.output)


@pytest.mark.asyncio
async def test_listener_reopens_failed_start(monkeypatch):
    source = Path(__file__).resolve().parents[1] / "main.py"
    cls = next(x for x in ast.parse(source.read_text(encoding="utf8")).body
               if isinstance(x, ast.ClassDef) and x.name == "JarvisLive")
    methods = [m for m in cls.body if getattr(m, "name", "") in ("_listen_audio", "_supervise_microphone")]
    opened = []
    class Stream:
        def __init__(self, **kw):
            opened.append(self)
        def start(self):
            if len(opened) == 1:
                raise RuntimeError("simulated device loss")
            raise asyncio.CancelledError
        def close(self):
            self.closed = True
    monkeypatch.setattr(config_manager, "load_api_keys", lambda: {})
    ns = dict(asyncio=asyncio, sd=SimpleNamespace(InputStream=Stream), get_input_device=lambda: None,
              audio_devices=SimpleNamespace(resolve=lambda *a: None), CHANNELS=1, SEND_SAMPLE_RATE=16000, CHUNK_SIZE=1024)
    exec(compile(ast.Module(methods, []), str(source), "exec"), ns)
    obj = type("Listener", (), {m.name: ns[m.name] for m in methods})()
    obj.ui = SimpleNamespace(write_log=lambda *_: None)
    obj.out_queue = None
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(obj._supervise_microphone(), timeout=5)
    assert len(opened) == 2 and all(s.closed for s in opened)
