"""
Text-to-Speech engines for MARK XL.

EdgeTTS     – free Microsoft TTS (internet required, no API key)
Kokoro      – fully offline neural TTS (~330 MB model)
ElevenLabs  – cloud API (API key required, best quality)
"""
from __future__ import annotations

import asyncio
import os
import queue as _queue
import threading
from typing import Callable, Optional

import numpy as np
try:
    import sounddevice as sd
except Exception:
    # Installation is not the same as an available host audio service.
    # PortAudioError can be raised by sounddevice during module import
    # (e.g. an unavailable PulseAudio server, or a broken device driver).
    # Preserve text/TTS routing and settings; playback fails explicitly.
    sd = None



# USE_TF=0 stops transformers from importing TensorFlow (saves 4-8 s startup).
# Do NOT set USE_TORCH or USE_JAX explicitly — forcing those values breaks
# transformers' lazy-loader on certain versions, causing AutoModel and other
# classes to vanish from the public namespace.  Auto-detection is reliable.
os.environ.setdefault("USE_TF",                 "0")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")


# ---------------------------------------------------------------------------
# Audio playback helpers
# ---------------------------------------------------------------------------

def _to_numpy(samples) -> np.ndarray:
    """Convert samples to float32 numpy array.

    Handles both numpy arrays and PyTorch tensors (Kokoro >= 0.9).

    PyTorch built against numpy 1.x raises RuntimeError('Numpy is not available')
    when numpy 2.x is installed.  The .tolist() fallback always works regardless
    of PyTorch / numpy version pairing.
    """
    if hasattr(samples, "detach"):                  # PyTorch tensor
        t = samples.detach().cpu().float()
        try:
            return t.numpy()                        # fast path (compatible versions)
        except RuntimeError:
            # PyTorch/numpy version mismatch — convert via Python list (always safe)
            return np.asarray(t.tolist(), dtype=np.float32)
    return np.asarray(samples, dtype=np.float32)


def _compress_silence(
    arr: np.ndarray,
    sample_rate: int    = 24_000,
    max_silence_ms: int = 500,    # cap punctuation pauses — keeps natural rhythm
    threshold: float    = 0.003,  # RMS below this = silence; lower = less clipping
) -> np.ndarray:
    """
    Shorten Kokoro's very long punctuation pauses (1-2 s → ≤500 ms).
    Conservative settings preserve natural prosody; only trims extreme pauses.
    """
    max_samp  = int(max_silence_ms * sample_rate / 1000)
    frame_len = 240                   # ~10 ms at 24 kHz
    out: list[np.ndarray] = []
    silent_acc = 0

    for i in range(0, len(arr), frame_len):
        chunk = arr[i : i + frame_len]
        if np.sqrt(np.mean(chunk ** 2) + 1e-12) < threshold:
            silent_acc += len(chunk)
            if silent_acc <= max_samp:
                out.append(chunk)
        else:
            silent_acc = 0
            out.append(chunk)

    return np.concatenate(out) if out else arr


class SpeechInterrupted(RuntimeError):
    """An utterance was cancelled before completion."""


_audio_lock = threading.Lock()
_playback_lock = threading.Lock()
_active_audio: threading.Event | None = None


def _check_cancel(cancel: threading.Event) -> None:
    from core.security_hub import is_emergency_stopped
    if cancel.is_set() or is_emergency_stopped():
        cancel.set()
        raise SpeechInterrupted("Speech stopped by owner.")


def _stop_audio(cancel: threading.Event | None = None) -> None:
    # Serialize stop with the short playback-start critical section.
    with _audio_lock:
        active = _active_audio
        if active is not None and (cancel is None or active is cancel):
            active.set()
            if sd is not None:
                sd.stop()


def _play_np(samples, sample_rate: int, cancel: threading.Event | None = None) -> None:
    """Play float32 mono (or stereo) audio via sounddevice.
    Accepts numpy arrays or PyTorch tensors.
    """
    if sd is None:
        raise RuntimeError("Audio playback unavailable: PortAudio is not installed or could not load.")
    global _active_audio
    cancel = cancel if cancel is not None else threading.Event()
    samples = _to_numpy(samples)
    _check_cancel(cancel)
    # sounddevice.play/wait use a process-wide stream; do not overlap them.
    if not _playback_lock.acquire(blocking=False):
        raise RuntimeError("Audio playback is already active.")
    try:
        with _audio_lock:
            _check_cancel(cancel)
            _active_audio = cancel
            sd.play(samples, sample_rate)
        sd.wait()
        _check_cancel(cancel)
    except Exception:
        # A driver exception can occur after the stream was opened.
        try:
            _stop_audio(cancel)
        except Exception as exc:
            print(f"[TTS] Playback cleanup failed: {exc}")
        raise
    finally:
        with _audio_lock:
            _active_audio = None
        _playback_lock.release()


def _play_audio_bytes(audio_bytes: bytes, cancel: threading.Event | None = None) -> None:
    """Decode MP3/WAV/OGG bytes and play via sounddevice (uses miniaudio)."""
    import miniaudio
    decoded = miniaudio.decode(
        audio_bytes,
        output_format=miniaudio.SampleFormat.FLOAT32,
        nchannels=1,
    )
    samples = np.array(decoded.samples, dtype=np.float32)
    _play_np(samples, decoded.sample_rate, cancel)


# ---------------------------------------------------------------------------
# Engines
# ---------------------------------------------------------------------------

def pick_indian_female_edge_voice(text: str, default: str = "en-IN-NeerjaNeural") -> str:
    """Select only an allowed Indian female neural voice for the text."""
    from core.language_policy import FEMALE_EDGE_VOICES
    from core.voice_routing_policy import resolve_voice_route
    voices = {"hi-IN": FEMALE_EDGE_VOICES["hi"],
              "ur-IN": FEMALE_EDGE_VOICES["ur"],
              "en-IN": FEMALE_EDGE_VOICES["hinglish"]}
    if any("\u0900" <= ch <= "\u097f" for ch in text):
        locale = "hi-IN"
    elif any("\u0600" <= ch <= "\u06ff" for ch in text):
        locale = "ur-IN"
    else:
        locale = next((k for k, v in voices.items() if v == default), "en-IN")
    # This caller is the explicitly selected Edge cloud adapter, not a silent
    # machine-voice fallback. The policy maps locale to the exact neural route.
    route = resolve_voice_route(locale, neural_cloud_authorized=True)
    return voices[route["locale"]]


class EdgeTTSEngine:
    """Microsoft EdgeTTS – free, requires internet (Indian girl voice default)."""

    def __init__(self, voice: str = "en-IN-NeerjaNeural"):
        self.voice = voice

    def speak(self, text: str) -> None:
        self.speak_cancellable(text, threading.Event())

    async def _synth_cancellable(self, text: str, cancel: threading.Event) -> bytes:
        task = asyncio.create_task(asyncio.wait_for(self._synth(text), timeout=15))
        try:
            while not task.done():
                _check_cancel(cancel)
                await asyncio.wait({task}, timeout=0.05)
            _check_cancel(cancel)
            return task.result()
        finally:
            if not task.done():
                task.cancel()
            # Retrieve exceptions even when cancellation races with completion.
            await asyncio.gather(task, return_exceptions=True)

    def speak_cancellable(self, text: str, cancel: threading.Event) -> None:
        from core.event_bus import EVENT_BUS
        try:
            _check_cancel(cancel)
            audio_bytes = asyncio.run(self._synth_cancellable(text, cancel))
            _check_cancel(cancel)
            if not audio_bytes:
                raise RuntimeError("Neural voice returned no audio.")
            EVENT_BUS.emit("SPEAKING", source="edge_tts", message="Neural audio playback started")
            _play_audio_bytes(audio_bytes, cancel)
        except SpeechInterrupted:
            EVENT_BUS.emit("INTERRUPTED", source="edge_tts", message="Neural speech interrupted")
            raise
        except Exception:
            EVENT_BUS.emit("FAILED", source="edge_tts", message="Neural speech failed")
            raise
        EVENT_BUS.emit("COMPLETED", source="edge_tts", message="Neural audio playback finished")

    async def _synth(self, text: str) -> bytes:
        from core.security_hub import is_emergency_stopped
        if is_emergency_stopped():
            raise RuntimeError("Speech stopped by owner.")
        import edge_tts
        chosen_voice = pick_indian_female_edge_voice(text, self.voice)
        comm = edge_tts.Communicate(normalize_hinglish_urdu(text), chosen_voice)
        buf  = bytearray()
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                buf.extend(chunk["data"])
        return bytes(buf)


# ---------------------------------------------------------------------------
# Kokoro import helper — explicit maintenance only
# ---------------------------------------------------------------------------

def _import_kokoro_pipeline():
    """Load the installed engine without altering the active environment."""
    try:
        from kokoro import KPipeline
        return KPipeline
    except Exception as exc:
        raise RuntimeError(
            "Kokoro unavailable or incompatible. Install or repair the optional "
            "voice dependency only through an approved maintenance step."
        ) from exc


# Kokoro voice prefix → KPipeline lang_code mapping
_KOKORO_LANG_CODES = {
    "a": "a",   # American English  (af_*, am_*)
    "b": "b",   # British English   (bf_*, bm_*)
    "j": "j",   # Japanese          (jf_*, jm_*)
    "z": "z",   # Mandarin Chinese  (zf_*, zm_*)
    "s": "s",   # Spanish           (sf_*, sm_*)
    "f": "f",   # French            (ff_*, fm_*)
    "h": "h",   # Hindi             (hf_*, hm_*)
    "i": "i",   # Italian           (if_*, im_*)
    "p": "p",   # Brazilian Portuguese
    "r": "r",   # Russian           (rf_*, rm_*)
    "e": "e",   # German            (ef_*, em_*)
}


# Kokoro Hindi/Indian female & male voices (hf_alpha default)
KOKORO_INDIAN_VOICES = ("hf_alpha", "hf_beta")
DEFAULT_KOKORO_VOICE = "hf_alpha"

import re as _re

_URDU_HINGLISH_MAP = {
    "inshaallah": "insha allah",
    "mashallah": "masha allah",
    "alhamdulillah": "alhamdu lillah",
    "subhanallah": "subhaan allah",
    "jazakallah": "jazaak allah",
    "bismillah": "bismil laah",
    "allah hafiz": "allaah haafiz,",
    "assalamu alaikum": "assalamu alaikum,",
    "walaikum assalam": "walaikum assalam,",
    "khayal rakhiye": "khayaal rakhiye,",
    "subah bakhair": "subah bakhair,",
    "shab bakhair": "shab bakhair,",
    "shukriya": "shukriya,",
    "ameen": "aameen,",
    "ramadan": "ramazaan",
    "namaz": "namaaz",
    "dua": "duaa",
    "balasore": "baalaasore",
    "baleshwar": "baaleshwar",
    "bhubaneswar": "bhubaneshwar",
    "odisha": "odeesha",
    "tarik": "taariq",
    "ayat": "aayat",
    "jaan": "jaan,",
    "zaroor": "zaroor",
    "bilkul": "bilkul",
    "theek hai": "theek hai,",
    "suniye": "suniye,",
    "achha": "achha,",
    "haanji": "haan ji,",
}
_COMPILED_URDU_MAP = tuple(
    (_re.compile(rf"\b{_re.escape(src)}\b", flags=_re.I), dst)
    for src, dst in _URDU_HINGLISH_MAP.items()
)
_MULTI_WS_RE = _re.compile(r"\s+")


def normalize_hinglish_urdu(text: str) -> str:
    """Normalize Hinglish/Urdu/English mixed text for natural Indian female prosody."""
    out = _MULTI_WS_RE.sub(" ", str(text or "")).strip()
    for pat, dst in _COMPILED_URDU_MAP:
        out = pat.sub(dst, out)
    # Gentle pauses on Urdu/Devanagari stops
    out = out.replace("۔", ". ").replace("।", ". ")
    return out


class KokoroTTSEngine:
    """Fully offline Kokoro-82M neural TTS (defaults to hf_alpha Indian female voice).

    Model (~330 MB) is downloaded from HuggingFace on first use,
    then cached locally — subsequent starts load from disk.
    """

    def __init__(self, voice: str = DEFAULT_KOKORO_VOICE, speed: float = 0.98):
        self.voice     = voice if voice in KOKORO_INDIAN_VOICES else DEFAULT_KOKORO_VOICE
        self.speed     = max(0.5, min(1.8, float(speed)))
        self._pipeline = None
        self._lock     = threading.Lock()
        self._speak_lock = threading.Lock()
        self._init()   # blocking, but called from background thread

    @staticmethod
    def stop() -> None:
        """Immediate interruption support — stop active audio playback."""
        try:
            _stop_audio()
        except Exception:
            pass

    @property
    def _lang_code(self) -> str:
        prefix = self.voice[0].lower() if self.voice else "a"
        return _KOKORO_LANG_CODES.get(prefix, "a")

    def _init(self) -> None:
        if self._pipeline is not None:
            return

        lang = self._lang_code

        # Prefer GPU — Kokoro on CUDA is ~10x faster than CPU.
        try:
            import torch
            device = "cuda" if torch.cuda.is_available() else "cpu"
            if device == "cpu":
                import os as _os
                n_threads = max(1, min(4, (_os.cpu_count() or 4) // 2))
                try:
                    torch.set_num_threads(n_threads)
                    torch.set_num_interop_threads(2)
                except RuntimeError:
                    pass
                print(
                    f"[TTS] Kokoro on CPU — for faster speech install CUDA PyTorch:\n"
                    "      pip install torch --index-url https://download.pytorch.org/whl/cu118"
                )
        except Exception:
            device = "cpu"

        print(f"[TTS] Kokoro — loading (lang='{lang}', device='{device}')…")

        KPipeline = _import_kokoro_pipeline()

        def _create_pipeline():
            try:
                return KPipeline(lang_code=lang, device=device)
            except TypeError:
                return KPipeline(lang_code=lang)   # older build — no device param

        try:
            self._pipeline = _create_pipeline()
        except Exception as exc:
            raise RuntimeError(
                "Kokoro model unavailable. Offline settings are preserved; "
                "prepare the optional voice model explicitly or use EdgeTTS."
            ) from exc

        print("[TTS] Kokoro compiling (first-time only)…")
        # Warmup: compiles PyTorch JIT graph so first real speak() call is instant.
        try:
            for _ in self._pipeline("hello", voice=self.voice, speed=self.speed):
                pass
            print("[TTS] Kokoro ready.")
        except Exception as e:
            print(f"[TTS] Kokoro warmup warning: {e}")

    def speak(self, text: str) -> None:
        self.speak_cancellable(text, threading.Event())

    def speak_cancellable(self, text: str, cancel: threading.Event) -> None:
        _check_cancel(cancel)
        if not self._speak_lock.acquire(blocking=False):
            raise RuntimeError("Kokoro speech is already active.")
        audio_q: "_queue.Queue[np.ndarray | None]" = _queue.Queue(maxsize=4)
        synth_error: list[Exception] = []
        synthesis_done = threading.Event()
        text = normalize_hinglish_urdu(text)

        def _put(item) -> bool:
            while not cancel.is_set():
                try:
                    audio_q.put(item, timeout=0.05)
                    return True
                except _queue.Full:
                    continue
            return False

        def _synth():
            # An uninterruptible native inference must never overlap a new
            # call on the same pipeline, even after the consumer returns.
            if not self._lock.acquire(blocking=False):
                synth_error.append(RuntimeError("Previous Kokoro synthesis is still stopping."))
                synthesis_done.set()
                return
            try:
                _check_cancel(cancel)
                if self._pipeline is None:
                    self._init()
                for _, _, audio in self._pipeline(text, voice=self.voice, speed=self.speed):
                    _check_cancel(cancel)
                    if audio is not None:
                        arr = _compress_silence(_to_numpy(audio))
                        if arr.size and not _put(arr):
                            break
            except Exception as exc:
                synth_error.append(exc)
            finally:
                self._lock.release()
                synthesis_done.set()

        synth_thread = threading.Thread(target=_synth, daemon=True, name="AYAT-Kokoro")
        try:
            synth_thread.start()
            played = False
            while True:
                _check_cancel(cancel)
                try:
                    arr = audio_q.get(timeout=0.05)
                except _queue.Empty:
                    if synthesis_done.is_set() and audio_q.empty():
                        break
                    continue
                _play_np(arr, 24000, cancel)
                played = True
            if synth_error:
                raise synth_error[0]
            _check_cancel(cancel)
            if not played:
                raise RuntimeError("Kokoro returned no audio.")
        finally:
            cancel.set()
            if synth_thread.ident is not None:
                synth_thread.join(timeout=0.25)
            self._speak_lock.release()


class ElevenLabsTTSEngine:
    """ElevenLabs cloud TTS – API key required."""

    def __init__(self, api_key: str, voice_id: str = "pNInz6obpgDQGcFmaJgB"):
        self.api_key  = api_key
        self.voice_id = voice_id

    def speak(self, text: str) -> None:
        raise RuntimeError("ElevenLabs billing unverified; speech request blocked.")

# ---------------------------------------------------------------------------
# Thread-safe player wrapper
# ---------------------------------------------------------------------------

class TTSPlayer:
    """
    Wraps any *Engine. Exposes a blocking speak() method
    meant to be called from a dedicated background thread.
    """

    def __init__(self, engine):
        self._engine  = engine
        self._playing = False
        self._lock    = threading.Lock()
        self._cancel: threading.Event | None = None

    @property
    def is_playing(self) -> bool:
        with self._lock:
            return self._playing

    def speak(
        self,
        text:     str,
        on_start: Optional[Callable] = None,
        on_done:  Optional[Callable] = None,
    ) -> None:
        """Synthesise and play text. BLOCKING – call from a dedicated thread."""
        with self._lock:
            if self._cancel is not None:
                # Do not queue stale utterances or overlap a stopping engine.
                return
            cancel = self._cancel = threading.Event()
            self._playing = True
        try:
            _check_cancel(cancel)
            if on_start:
                on_start()
            _check_cancel(cancel)
            cancellable = getattr(type(self._engine), "speak_cancellable", None)
            if callable(cancellable):
                self._engine.speak_cancellable(text, cancel)
            else:
                self._engine.speak(text)
        except SpeechInterrupted:
            pass
        except Exception as e:
            print(f"[TTS] Error: {e}")
        finally:
            with self._lock:
                self._playing = False
            try:
                if on_done:
                    on_done()
            finally:
                with self._lock:
                    self._cancel = None

    def stop(self) -> None:
        with self._lock:
            cancel = self._cancel
            if cancel is not None:
                cancel.set()
            self._playing = False
        if cancel is not None:
            try:
                _stop_audio(cancel)
            except Exception as exc:
                print(f"[TTS] Stop failed: {exc}")


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

def create_tts_player(config: dict) -> TTSPlayer:
    engine_name = config.get("tts_engine", "edgetts").lower()
    if engine_name == "kokoro":
        voice  = config.get("tts_voice", DEFAULT_KOKORO_VOICE)
        speed  = float(config.get("tts_speed", 1.0))
        engine = KokoroTTSEngine(voice=voice, speed=speed)
    elif engine_name == "elevenlabs":
        api_key  = config.get("elevenlabs_api_key", "")
        voice_id = config.get("tts_voice", "pNInz6obpgDQGcFmaJgB")
        engine   = ElevenLabsTTSEngine(api_key=api_key, voice_id=voice_id)
    else:   # edgetts (default)
        voice  = config.get("tts_voice", "en-IN-NeerjaNeural")
        engine = EdgeTTSEngine(voice=voice)
    return TTSPlayer(engine)
