"""
core/voice_guard.py — AYAT personality/tone presets, Hinglish/Urdu settings,
wake-word & owner voiceprint enrollment (consent-gated) without modifying
protected brain logic.
"""
from __future__ import annotations

import json
import math
import threading
from pathlib import Path
from typing import Any

import numpy as np

from core.security_hub import audit_event, is_permitted, set_permission

from core.paths import data_dir

BASE_DIR = data_dir()
CONFIG_DIR = BASE_DIR / "config"
PERSONALITY_FILE = CONFIG_DIR / "ayat_personality.json"
VOICEPRINT_FILE = CONFIG_DIR / "owner_voiceprint.json"

_lock = threading.RLock()

PERSONALITY_MODES = ("affectionate", "cheerful", "playful", "caring", "serious")


from core.settings_service import (
    LANGUAGE_STYLE_LABELS,
    PERSONALITY_MODE_LABELS,
    SETTINGS_SCHEMA,
    default_settings,
    load_settings,
    update_settings,
)

LANGUAGE_STYLES = tuple(LANGUAGE_STYLE_LABELS)
DEFAULT_PERSONALITY: dict[str, Any] = default_settings()


def get_personality_config() -> dict[str, Any]:
    return load_settings(PERSONALITY_FILE)


def update_personality_config(**kwargs: Any) -> dict[str, Any]:
    """Validated, atomic update routed through core.settings_service (never discards kokoro_voice/tts_speed)."""
    cfg = update_settings(kwargs, path=PERSONALITY_FILE, strict=False)
    audit_event("personality_update", {"changed": sorted(k for k in kwargs if k in SETTINGS_SCHEMA)})
    return cfg


def build_personality_context() -> str:
    """Short runtime directive injected alongside prompt.txt."""
    cfg = get_personality_config()
    tone = {
        "affectionate": "Warm, gentle and personal; avoid repetitive endearments.",
        "cheerful": "Bright and encouraging, while matching serious moments.",
        "playful": "Light humour when welcome; never tease around distress or urgent tasks.",
        "caring": "Patient and reassuring; listen before offering practical help.",
        "serious": "Calm, respectful and task-focused; no forced banter.",
    }.get(cfg["mode"], "Natural, respectful and clear.")
    return (
        f"[AYAT STYLE]\n"
        f"Selected conversational tone: {cfg['mode']}. {tone} "
        f"Preferred language style: {LANGUAGE_STYLE_LABELS.get(cfg['language_style'], cfg['language_style'])}. "
        f"(use natural female Indian grammar, e.g., 'main kar rahi hoon'). "
        f"Response length: {cfg.get('response_length', 'balanced')}. "
        f"Reasoning depth: {cfg.get('reasoning_depth', 'smart')}. "
        f"Islamic warmth: {'on' if cfg['islamic_greetings'] else 'subtle'}. "
        "Respond to explicitly expressed feelings with context-sensitive warmth. "
        "Treat emotional cues as uncertain, never diagnose or infer feelings from silence, "
        "appearance, camera, or private background activity. Ask gently when uncertain. "
        "Stay honest that AYAT is an AI companion; express empathy without claiming human "
        "feelings, needs, or dependency. Respect the owner's preference for space and concise "
        "task-focused answers. Never let affectionate language authorize tool actions.\n"
    )


def detect_emotion(text: str) -> str:
    """Lightweight keyword-based emotion/sentiment cue detector."""
    low = str(text or "").lower()
    if any(w in low for w in ("sad", "tired", "stressed", "upset", "dukhi", "thak", "pareshan", "lonely")):
        return "tired_or_sad"
    if any(w in low for w in ("happy", "great", "awesome", "alhamdulillah", "mashaallah", "love", "khush")):
        return "happy_or_grateful"
    if any(w in low for w in ("angry", "annoyed", "frustrated", "gussa", "broken", "error")):
        return "frustrated"
    return "neutral"


_VOICE_FORMAT = "AYAT_VOICEPRINT_PROTECTED_1"
_VOICE_KEY = "local_owner_voiceprint_v1"
_VOICE_LIMIT = 16384


def _validate_voiceprint(data):
    vector = data.get("vector") if isinstance(data, dict) else None
    if (not isinstance(vector, list) or len(vector) != 32 or
            any(type(v) not in (int, float) or not math.isfinite(v) or v < 0 for v in vector) or
            not isinstance(data.get("enrolled"), bool) or not data["enrolled"] or not any(vector)):
        raise ValueError("Voiceprint is invalid")
    return data


def _protect_voiceprint(data):
    from core import secretstore
    raw = json.dumps(_validate_voiceprint(data), allow_nan=False, separators=(",", ":"))
    payload = secretstore.protect(raw, _VOICE_KEY)
    if not secretstore.is_protected(payload) or secretstore.reveal(payload, _VOICE_KEY, cache=False) != raw:
        raise ValueError("Voiceprint encryption unavailable")
    encoded = json.dumps({"format": _VOICE_FORMAT, "payload": payload}).encode("utf-8")
    if len(encoded) > _VOICE_LIMIT:
        raise ValueError("Protected voiceprint too large")
    return encoded


def _read_voiceprint_locked():
    from core import secretstore
    from memory.memory_manager import _atomic_bytes
    with VOICEPRINT_FILE.open("rb") as stream:
        raw = stream.read(_VOICE_LIMIT + 1)
    if len(raw) > _VOICE_LIMIT:
        raise ValueError("Voiceprint too large")
    data = json.loads(raw)
    if isinstance(data, dict) and ("format" in data or "payload" in data):
        if (set(data) != {"format", "payload"} or data["format"] != _VOICE_FORMAT or
                not secretstore.is_protected(data["payload"])):
            raise ValueError("Voiceprint envelope invalid")
        return _validate_voiceprint(json.loads(secretstore.reveal(data["payload"], _VOICE_KEY, cache=False)))
    data = _validate_voiceprint(data)
    _atomic_bytes(VOICEPRINT_FILE, _protect_voiceprint(data))
    return data


def _voice_vector(pcm_samples, sample_rate, *, enrollment=False):
    if type(sample_rate) is not int or not 8000 <= sample_rate <= 192000:
        raise ValueError("Unsupported voice sample rate")
    arr = np.asarray(pcm_samples, dtype=np.float32).flatten()
    minimum = sample_rate if enrollment else sample_rate // 2
    if arr.size < minimum:
        raise ValueError("Voice sample too short")
    arr = arr[:sample_rate]
    if not np.isfinite(arr).all() or not np.any(arr):
        raise ValueError("Voice sample is silent or invalid")
    spec = np.abs(np.fft.rfft(arr))
    profile = np.array([float(np.mean(b)) for b in np.array_split(spec, 32)], dtype=np.float64)
    norm = float(np.linalg.norm(profile))
    if not math.isfinite(norm) or norm <= 0:
        raise ValueError("Voice sample is invalid")
    return profile / norm


def enroll_owner_voiceprint(pcm_samples: np.ndarray, sample_rate: int = 16000, consent: bool = False) -> dict[str, Any]:
    """Enroll a protected local spectral profile only with explicit consent."""
    if not consent:
        return {"ok": False, "error": "Explicit owner consent is required for voice enrollment."}
    try:
        from memory.memory_manager import _atomic_bytes, _transaction
        profile = _voice_vector(pcm_samples, sample_rate, enrollment=True)
        vector = [round(float(v), 6) for v in profile]
        encoded = _protect_voiceprint({"enrolled": True, "vector": vector})
        with _transaction(VOICEPRINT_FILE):
            if VOICEPRINT_FILE.exists():
                _read_voiceprint_locked()
            _atomic_bytes(VOICEPRINT_FILE, encoded)
    except Exception:
        return {"ok": False, "error": "Voiceprint enrollment failed; existing data preserved."}
    audit_event("voiceprint_enrolled", {"dims": len(vector)})
    return {"ok": True, "dims": len(vector)}


def verify_owner_voiceprint(pcm_samples: np.ndarray, sample_rate: int = 16000) -> dict[str, Any]:
    if not VOICEPRINT_FILE.exists():
        return {"ok": False, "enrolled": False, "verified": False, "reason": "No owner voiceprint enrolled."}
    try:
        from memory.memory_manager import _transaction
        profile = _voice_vector(pcm_samples, sample_rate)
        with _transaction(VOICEPRINT_FILE):
            stored = _read_voiceprint_locked()["vector"]
        ref = np.array(stored, dtype=np.float64)
        sim = float(np.dot(profile, ref / np.linalg.norm(ref)))
        if not math.isfinite(sim):
            raise ValueError("Invalid voiceprint similarity")
        return {"ok": True, "enrolled": True, "verified": bool(sim >= 0.72), "similarity": round(sim, 3)}
    except Exception:
        return {"ok": False, "enrolled": True, "verified": False, "reason": "Voiceprint or sample unavailable."}


def get_voice_status() -> dict[str, Any]:
    cfg = get_personality_config()
    available = False
    if VOICEPRINT_FILE.exists():
        try:
            from memory.memory_manager import _transaction
            with _transaction(VOICEPRINT_FILE):
                _read_voiceprint_locked()
            available = True
        except Exception:
            pass
    return {
        "mic_enabled": is_permitted("mic_enabled"),
        "wake_phrase": cfg["wake_phrase"],
        "continuous_mode": cfg["continuous_mode"],
        "owner_enrolled": VOICEPRINT_FILE.exists(),
        "owner_voiceprint_available": available,
        "personality": cfg,
    }


def emergency_mute_mic() -> dict[str, Any]:
    set_permission("mic_enabled", False)
    audit_event("emergency_mic_mute", {})
    return {"ok": True, "mic_enabled": False}
