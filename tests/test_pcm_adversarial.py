"""Real PCM conversions: malformed transport frames cannot become loud playback."""
import numpy as np
import pytest

from providers import audio


def test_pcm_nonfinite_samples_are_silence_without_warning():
    with np.errstate(invalid="raise", over="raise"):
        result = audio.to_pcm16([0.5, float("nan"), float("inf"), -float("inf"), -2.0, 2.0])
    assert np.frombuffer(result, dtype="<i2").tolist() == [16383, 0, 0, 0, -32767, 32767]


@pytest.mark.parametrize("src,dst", [(0, 16000), (16000, 0), (-1, 16000),
                                     (16000, 10**12), (True, 16000), (float("nan"), 16000)])
def test_invalid_audio_rates_refuse_without_exception(src, dst, monkeypatch):
    # Prevent the deliberately absurd rate from allocating gigabytes in the red test.
    monkeypatch.setattr(np, "linspace", lambda *a, **kw: pytest.fail("Invalid rate reached allocation"))
    assert audio.resample(b"\x01\x00" * 20, src, dst) == b""


def test_same_rate_odd_transport_frame_is_aligned():
    pcm = b"\x13\x00\xff"
    assert audio.resample(pcm, 16000, 16000) == pcm[:2]
    assert list(audio.chunk(pcm, rate=16000)) == [pcm[:2]]


def test_invalid_mono_channel_metadata_and_odd_frame():
    assert audio.to_mono(b"\x01\x00\xff", 0) == b""
    assert audio.to_mono(b"\x01\x00\xff", 1) == b"\x01\x00"
    assert audio.to_mono(b"\x01\x00", 2) == b""


def test_truncated_partial_32_bit_pcm_is_safely_aligned():
    assert len(audio._requantise(b"\x00\x00\x00\x10\xff", 4)) == 2


@pytest.mark.parametrize("ms,rate", [(0, 16000), (-1, 16000), (50, 0), (float("nan"), 16000)])
def test_invalid_chunk_metadata_is_rejected(ms, rate):
    assert list(audio.chunk(b"\x00\x01" * 20, ms=ms, rate=rate)) == []
