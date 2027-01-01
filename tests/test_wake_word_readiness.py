"""Offline readiness and microphone privacy for the experimental Hey AYAT enrollment."""
import sys
import threading
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from core import wake_word as wake


@pytest.fixture
def enrolled(tmp_path, monkeypatch):
    monkeypatch.setattr(wake, "_CUSTOM_AYAT_MODEL", tmp_path / "hey_ayat.onnx")
    monkeypatch.setattr(wake, "_CUSTOM_AYAT_TMPL", tmp_path / "hey_ayat_template.npz")
    monkeypatch.setattr(wake, "is_installed", lambda: False)
    monkeypatch.setattr("core.security_hub.is_permitted", lambda name: True)
    vec = np.ones(48, dtype=np.float32) / np.sqrt(48)
    np.savez(wake._CUSTOM_AYAT_TMPL, vec=vec, sample_rate=16000)
    return tmp_path


def test_enrollment_reports_ready_without_openwakeword(enrolled):
    assert wake.is_ready()
    detector = wake.WakeWordDetector(Mock())
    try:
        assert detector.start()
        assert detector.ready
    finally:
        detector.stop()
        detector._thread.join(timeout=2)


@pytest.mark.parametrize("vector,rate", [
    (np.ones(47), 16000),
    (np.full(48, np.nan), 16000),
    (np.zeros(48), 16000),
    (np.ones(48), 8000),
])
def test_corrupt_template_never_reports_ready(enrolled, vector, rate):
    np.savez(wake._CUSTOM_AYAT_TMPL, vec=vector, sample_rate=rate)
    assert not wake.is_ready()
    detector = wake.WakeWordDetector(Mock())
    assert not detector.start()


def test_enrollment_does_not_record_while_muted(enrolled, monkeypatch):
    record = Mock(side_effect=AssertionError("must not record"))
    monkeypatch.setitem(sys.modules, "sounddevice", SimpleNamespace(InputStream=record, rec=record))
    monkeypatch.setattr("core.security_hub.is_permitted", lambda name: False)
    assert not wake.record_and_enroll_hey_ayat()["ok"]
    record.assert_not_called()


def test_permission_error_drops_wake_audio(enrolled, monkeypatch):
    detector = wake.WakeWordDetector(Mock())
    detector._running = True
    monkeypatch.setattr("core.security_hub.is_permitted", Mock(side_effect=RuntimeError("unavailable")))
    detector.feed(np.ones(1280, dtype=np.int16))
    assert detector._queue.empty()


def test_revoked_while_inference_running_does_not_wake(enrolled, monkeypatch):
    allowed = threading.Event()
    allowed.set()
    entered = threading.Event()
    resume = threading.Event()
    callback = Mock()
    detector = wake.WakeWordDetector(callback)
    detector._running = True
    def predict(_):
        entered.set()
        assert resume.wait(2)
        return {"hey_ayat": 1.0}
    detector._model = Mock(predict=predict)
    monkeypatch.setattr("core.security_hub.is_permitted", lambda name: allowed.is_set())
    detector.feed(np.ones(1280, dtype=np.int16))
    thread = threading.Thread(target=detector._loop, daemon=True)
    thread.start()
    try:
        assert entered.wait(2)
        allowed.clear()
        resume.set()
        detector._queue.put_nowait(None)
        thread.join(timeout=2)
        assert not thread.is_alive()
        callback.assert_not_called()
    finally:
        detector.stop()
        resume.set()
        thread.join(timeout=2)


def test_missing_ayat_model_does_not_install_an_unrelated_phrase(enrolled, monkeypatch):
    wake._CUSTOM_AYAT_TMPL.unlink()
    install = Mock(side_effect=AssertionError("must not install another phrase"))
    monkeypatch.setattr(wake.subprocess, "run", install)
    ok, message = wake.install_and_download()
    assert not ok
    assert "Hey AYAT" in message
    install.assert_not_called()


def test_enrollment_revocation_closes_only_its_own_capture(enrolled, monkeypatch):
    from unittest.mock import MagicMock
    allowed = True
    stream = MagicMock()
    def read(_):
        nonlocal allowed
        allowed = False
        return np.ones((800, 1), dtype=np.int16), False
    stream.__enter__.return_value.read.side_effect = read
    monkeypatch.setitem(sys.modules, "sounddevice", SimpleNamespace(InputStream=Mock(return_value=stream)))
    monkeypatch.setattr("core.security_hub.is_permitted", lambda name: allowed)
    original = wake._CUSTOM_AYAT_TMPL.read_bytes()
    result = wake.record_and_enroll_hey_ayat()
    assert not result["ok"]
    stream.__exit__.assert_called_once()
    assert wake._CUSTOM_AYAT_TMPL.read_bytes() == original


def test_stop_restart_does_not_replay_stale_frames(enrolled):
    detector = wake.WakeWordDetector(Mock())
    assert detector.start()
    detector.stop()
    detector._thread.join(timeout=2)
    assert not detector._thread.is_alive()
    detector._queue.put_nowait(np.ones(1280, dtype=np.int16))
    assert detector.start()
    try:
        assert detector._thread.is_alive()
    finally:
        detector.stop()
        detector._thread.join(timeout=2)


def test_valid_enrollment_saves_complete_template_atomically(enrolled):
    pcm = (np.sin(np.linspace(0, 1000, 16000)) * 3000).astype(np.int16)
    assert wake.enroll_hey_ayat_sample(pcm)["ok"]
    assert wake.is_ready()
    assert not list(enrolled.glob(".hey_ayat_template.*.tmp"))


def test_template_path_is_owner_data_not_bundle(monkeypatch):
    from core.paths import data_dir
    # Tests use monkeypatched paths only within the enrolled fixture.
    assert wake._CUSTOM_AYAT_TMPL == data_dir() / "models" / "hey_ayat_template.npz"
