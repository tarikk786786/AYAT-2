"""
Local wake-word detection for AYAT ("Hey AYAT").

Design goals:
  • ZERO cost when the feature is off — openwakeword is imported ONLY inside
    start()/install helpers, never at module load. If the user never enables
    wake word, none of this touches the app.
  • ZERO latency on the audio path — the microphone callback only ever does a
    cheap, non-blocking queue push (feed()); the actual model inference runs in
    this module's own background thread, so the real-time audio thread and the
    Gemini stream are never slowed.
  • Fully local & offline — audio fed here never leaves the machine; there is no
    network call except the one-time model download the user triggers from the UI.

openwakeword ships small ONNX models (a few MB each) and runs comfortably on a
CPU. AYAT requires an owner-enrolled experimental spectral template or a
compatible custom AYAT ONNX model; never silently switch to another phrase.
"""
from __future__ import annotations

import queue
import subprocess
import sys
import threading
from pathlib import Path
from typing import Callable

from core.paths import data_dir, resource

# Custom "Hey AYAT" ONNX path or enrolled spectral template path.
_CUSTOM_AYAT_MODEL = resource("models", "hey_ayat.onnx")
# Keep owner enrollment alongside the installed executable, never inside the
# temporary bundled resources directory. Source installs retain the same path.
_CUSTOM_AYAT_TMPL = data_dir() / "models" / "hey_ayat_template.npz"
WAKE_MODEL = str(_CUSTOM_AYAT_MODEL)


def _mic_allowed() -> bool:
    try:
        from core.security_hub import is_permitted
        return is_permitted("mic_enabled") is True
    except Exception:
        return False


def _load_template():
    """Validate only the small local feature template, not speech recognition quality."""
    try:
        import numpy as np
        if not _CUSTOM_AYAT_TMPL.is_file() or _CUSTOM_AYAT_TMPL.stat().st_size > 16384:
            return None
        with np.load(str(_CUSTOM_AYAT_TMPL), allow_pickle=False) as data:
            vector = np.asarray(data["vec"], dtype=np.float32)
            rate = data["sample_rate"]
            if rate.shape != () or rate.item() != 16000 or vector.shape != (48,):
                return None
            if not np.all(np.isfinite(vector)):
                return None
            norm = float(np.linalg.norm(vector))
            if not np.isfinite(norm) or norm <= 0:
                return None
            return vector / norm
    except Exception:
        return None


def _extract_wake_vec(pcm_int16):
    import numpy as np
    arr = np.asarray(pcm_int16, dtype=np.float32).flatten()
    if arr.size < 1600:
        return np.zeros(48, dtype=np.float32)
    spec = np.abs(np.fft.rfft(arr))
    bins = np.array_split(np.log1p(spec), 48)
    vec = np.array([float(np.mean(b)) for b in bins], dtype=np.float32)
    norm = float(np.linalg.norm(vec)) or 1.0
    return vec / norm


def enroll_hey_ayat_sample(pcm_int16, sample_rate: int = 16000) -> dict:
    """Save a custom 'Hey AYAT' spectral template from recorded int16 PCM."""
    import numpy as np
    if not _mic_allowed():
        return {"ok": False, "error": "Microphone permission denied or emergency stop active."}
    if type(sample_rate) is not int or sample_rate != 16000:
        return {"ok": False, "error": "Wake enrollment needs 16 kHz mono PCM."}
    arr = np.asarray(pcm_int16, dtype=np.float32).flatten()
    if arr.size > sample_rate * 5 or not np.all(np.isfinite(arr)):
        return {"ok": False, "error": "Invalid or oversized wake sample."}
    rms = float(np.sqrt(np.mean(arr * arr))) if arr.size else 0.0
    if arr.size < sample_rate // 2 or rms < 40.0:
        return {"ok": False, "error": f"Audio too quiet or short (RMS={rms:.1f}). Speak 'Hey AYAT' clearly."}
    vec = _extract_wake_vec(arr)
    if not _mic_allowed():
        return {"ok": False, "error": "Microphone permission revoked."}
    import os
    import tempfile
    tmp = None
    try:
        _CUSTOM_AYAT_TMPL.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=_CUSTOM_AYAT_TMPL.parent, prefix=".hey_ayat_template.",
                                         suffix=".tmp", delete=False) as stream:
            tmp = Path(stream.name)
            np.savez(stream, vec=vec, sample_rate=sample_rate)
            stream.flush()
            os.fsync(stream.fileno())
        if not _mic_allowed():
            return {"ok": False, "error": "Microphone permission revoked."}
        os.replace(tmp, _CUSTOM_AYAT_TMPL)
        return {"ok": True, "path": str(_CUSTOM_AYAT_TMPL), "rms": round(rms, 1),
                "experimental": True}
    except OSError as exc:
        return {"ok": False, "error": f"Wake template could not be saved ({type(exc).__name__})."}
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def record_and_enroll_hey_ayat(seconds: float = 2.5) -> dict:
    """Record from default mic and enroll custom 'Hey AYAT' wake template."""
    if not _mic_allowed():
        return {"ok": False, "error": "Microphone permission denied or emergency stop active."}
    if not isinstance(seconds, (int, float)) or not 0.5 <= seconds <= 5:
        return {"ok": False, "error": "Wake enrollment must be 0.5 to 5 seconds."}
    # Own the capture stream; sounddevice.rec()/stop() operate on a global
    # convenience stream and can interrupt unrelated playback.
    try:
        import numpy as np
        import sounddevice as sd
        remaining = int(seconds * 16000)
        frames = []
        with sd.InputStream(samplerate=16000, channels=1, dtype="int16", blocksize=800) as stream:
            while remaining:
                if not _mic_allowed():
                    return {"ok": False, "error": "Microphone permission revoked."}
                count = min(800, remaining)
                chunk, overflowed = stream.read(count)
                if not _mic_allowed():
                    return {"ok": False, "error": "Microphone permission revoked."}
                if overflowed or chunk.shape != (count, 1):
                    return {"ok": False, "error": "Wake enrollment audio capture incomplete."}
                frames.append(chunk[:, 0].copy())
                remaining -= count
        return enroll_hey_ayat_sample(np.concatenate(frames), 16000)
    except Exception as exc:
        return {"ok": False, "error": f"Wake enrollment unavailable ({type(exc).__name__})."}

# Score in [0,1]; above this counts as a detection. Tunable per environment.
DEFAULT_THRESHOLD = 0.5
# Mic frames arrive at 16 kHz int16; this is just the detector's input rate.
SAMPLE_RATE = 16000


def is_installed() -> bool:
    """True if the openwakeword package is importable (no model check)."""
    try:
        import importlib.util
        return importlib.util.find_spec("openwakeword") is not None
    except Exception:
        return False


def is_ready() -> bool:
    """True if an enrolled template is valid or custom model resources exist.

    This is a cheap, DETERMINISTIC file-existence check. It deliberately does NOT
    construct a Model to probe readiness — doing that is slow and, worse, can clash
    with the detector's own Model when it's already running, which intermittently
    returned False and made the UI flicker to 'not downloaded'. Never raises.
    """
    if not _CUSTOM_AYAT_MODEL.is_file():
        return _load_template() is not None
    if not is_installed():
        return False
    try:
        import openwakeword
        models_dir = Path(openwakeword.__file__).resolve().parent / "resources" / "models"
        return (any(models_dir.glob("melspectrogram*.onnx"))
                and any(models_dir.glob("embedding_model*.onnx")))
    except Exception:
        return False


def install_and_download(logger: Callable[[str], None] = print,
                         notify: Callable[[str], None] | None = None) -> tuple[bool, str]:
    """
    One-click setup for the UI button: pip-install openwakeword if missing, then
    download the wake model. Returns (ok, message). Never raises — every failure
    is reported through the returned message and the logger.
    """
    if not _CUSTOM_AYAT_MODEL.is_file() and _load_template() is not None:
        return True, "Hey AYAT experimental enrolled template is ready."
    if not _CUSTOM_AYAT_MODEL.is_file():
        return False, "No Hey AYAT model enrolled. Use ENROLL 'HEY AYAT' in Voice & Communication."
    _tell = notify or (lambda _msg: None)
    try:
        if not is_installed():
            logger("Wake word: installing openwakeword (one-time)…")
            _tell("Wake word: installing openwakeword (one-time)…")
            r = subprocess.run(
                [sys.executable, "-m", "pip", "install", "openwakeword"],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
            )
            if r.returncode != 0:
                tail = (r.stderr or r.stdout or "").strip().splitlines()[-1:] or [""]
                return False, f"pip install failed: {tail[0][:160]}"
        # Download the pretrained melspectrogram/embedding + wake models.
        logger("Wake word: downloading models…")
        _tell("Wake word: downloading models…")
        try:
            import openwakeword.utils as _u
            try:
                _u.download_models([])
            except TypeError:
                _u.download_models()   # older signature downloads the default set
        except Exception as e:
            return False, f"model download failed: {e}"

        if not is_ready():
            return False, "installed, but the wake model could not be loaded."
        logger("Wake word: ready.")
        return True, "Wake word installed and ready."
    except Exception as e:
        return False, f"setup error: {e}"


class WakeWordDetector:
    """
    Runs the wake model in a dedicated thread. The mic thread calls feed() with
    raw int16 frames; detections invoke on_detect() (called from this thread —
    the callback must marshal to whatever loop/UI it needs).
    """

    def __init__(self, on_detect: Callable[[], None],
                 threshold: float = DEFAULT_THRESHOLD,
                 logger: Callable[[str], None] = print,
                 notify: Callable[[str], None] | None = None):
        self._on_detect = on_detect
        self._threshold = threshold
        self._logger    = logger
        # See PluginRegistry: `logger` is the console and gets everything,
        # `notify` is the activity log and gets only what the user must act on.
        self._notify    = notify or (lambda _msg: None)
        self._queue: queue.Queue = queue.Queue(maxsize=50)
        self._thread: threading.Thread | None = None
        self._running = False
        self._model = None
        self._ready = False
        self._reset_pending = False

    def start(self) -> bool:
        """Load the model and spawn the inference thread. Returns True on success.
        Safe to call again — a no-op if already running. Never raises."""
        if self._running:
            return True
        if self._thread is not None and self._thread.is_alive():
            return False  # previous worker must exit before reusing its queue
        self._drain()
        self._reset_pending = False
        # Prefer an explicitly enrolled AYAT template; a custom ONNX model
        # is optional. An unrelated wake phrase must never stand in for AYAT.
        self._tmpl_vec = _load_template()
        if self._tmpl_vec is not None and not _CUSTOM_AYAT_MODEL.is_file():
            self._ready = True
            self._running = True
            self._thread = threading.Thread(target=self._loop_template, daemon=True, name="WakeWordAyat")
            self._thread.start()
            self._logger("Wake word: listening for 'Hey AYAT' (experimental enrolled template).")
            return True
        if not _CUSTOM_AYAT_MODEL.is_file():
            self._notify("Hey AYAT not enrolled — use Voice & Communication or WAKE NOW.")
            return False
        try:
            from openwakeword.model import Model
            self._model = Model(wakeword_models=[str(_CUSTOM_AYAT_MODEL)], inference_framework="onnx")
        except Exception as e:
            self._logger(f"Wake word: could not load model — {e}")
            self._notify("Wake word unavailable — use the WAKE NOW button.")
            self._model = None
            return False
        self._running = True
        self._ready = True
        self._thread = threading.Thread(target=self._loop, daemon=True, name="WakeWordThread")
        self._thread.start()
        self._logger("Wake word: listening for 'Hey AYAT' (custom model).")
        return True

    def stop(self) -> None:
        self._running = False
        self._drain()
        # unblock the thread if it's waiting on the queue
        try:
            self._queue.put_nowait(None)
        except Exception:
            pass
        self._model = None
        self._ready = False

    @property
    def ready(self) -> bool:
        return self._ready

    def reset(self) -> None:
        """Forget what was heard so far — call it when the assistant goes to sleep.
        Done on the detector's own thread, which is the only one that touches
        the model."""
        self._reset_pending = True
        self._drain()

    def _reset_model(self) -> None:
        # The model keeps its recent audio features and scores. Left alone, one
        # "Hey Jarvis" fired a dozen times in a row (measured: 12), and audio
        # from before the assistant woke was still in there when it went back
        # to sleep — so it could wake again on words said minutes earlier.
        try:
            self._model.reset()
        except Exception:
            pass

    def feed(self, frame_int16) -> None:
        """Called from the mic callback (real-time thread). Must stay cheap and
        never block — the frame is copied and dropped if the queue is backed up."""
        if not self._running:
            return
        if not _mic_allowed():
            self._reset_pending = True
            self._drain()
            return
        try:
            # frame_int16 is a numpy int16 array (possibly 2-D mono) — flatten to 1-D
            data = frame_int16[:, 0].copy() if getattr(frame_int16, "ndim", 1) > 1 else frame_int16.copy()
            self._queue.put_nowait(data)
        except queue.Full:
            pass
        except Exception:
            pass

    def _loop(self) -> None:
        import numpy as np
        while self._running:
            try:
                frame = self._queue.get()
                if frame is None or not self._running:
                    break
                if not _mic_allowed():
                    self._reset_pending = True
                    self._drain()
                    continue
                if self._reset_pending:
                    self._reset_pending = False
                    self._reset_model()
                    continue  # frame may predate the reset
                scores = self._model.predict(np.asarray(frame, dtype=np.int16))
                score = 0.0
                if isinstance(scores, dict):
                    # The detector loads exactly one explicitly selected model.
                    if scores:
                        score = max(float(v) for v in scores.values())
                if (score >= self._threshold and self._running
                        and not self._reset_pending and _mic_allowed()):
                    # drain any backlog and clear the model, so one utterance is one wake
                    self._drain()
                    self._reset_model()
                    if not self._running or self._reset_pending or not _mic_allowed():
                        continue
                    try:
                        self._on_detect()
                    except Exception as e:
                        self._logger(f"Wake word: on_detect error — {e}")
            except Exception as e:
                self._logger(f"Wake word: inference error — {e}")

    def _loop_template(self) -> None:
        import numpy as np
        buf = np.zeros(16000, dtype=np.int16)
        cooldown = 0
        while self._running:
            try:
                frame = self._queue.get()
                if frame is None or not self._running:
                    break
                if self._reset_pending or not _mic_allowed():
                    self._reset_pending = False
                    buf.fill(0)
                    cooldown = 0
                    self._drain()
                    continue
                f = np.asarray(frame, dtype=np.int16).flatten()
                if f.size == 0:
                    continue
                if f.size >= buf.size:
                    buf = f[-buf.size:]
                else:
                    buf = np.concatenate([buf[f.size:], f])
                if cooldown > 0:
                    cooldown -= 1
                    continue
                rms = float(np.sqrt(np.mean(buf.astype(np.float32) ** 2)))
                if rms < 120.0:
                    continue
                sim = float(np.dot(_extract_wake_vec(buf), self._tmpl_vec))
                if (sim >= 0.88 and self._running
                        and not self._reset_pending and _mic_allowed()):
                    cooldown = 20
                    self._drain()
                    try:
                        self._on_detect()
                    except Exception as e:
                        self._logger(f"Wake word: on_detect error — {e}")
            except Exception as e:
                self._logger(f"Wake word: template error — {e}")

    def _drain(self) -> None:
        try:
            while True:
                self._queue.get_nowait()
        except Exception:
            pass
