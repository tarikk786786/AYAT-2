"""AYAT Unified Rev31 — On-Demand Isolated Python 3.12 Worker (ayat.worker.v1).

Strict security contract:
  - Never imports or runs Legacy-AYAT main.py, GUI, sockets, or credential files.
  - Communicates ONLY over newline-delimited JSON on stdin/stdout.
  - Every frame is authenticated with HMAC-SHA256 using an ephemeral per-process
    hex key passed in AYAT_WORKER_KEY (never logged or persisted).
  - Handles exactly one bounded request at a time with strict allowlisted ops.
  - Optional donor capability packs are deterministic, offline, and fail-closed.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import sys
from typing import Any
from urllib.parse import urlparse

PROTOCOL = "ayat.worker.v1"
MAX_FRAME_BYTES = 64 * 1024
_NONCE_RE = re.compile(r"^[A-Za-z0-9_-]{8,128}$")
_SAFE_SCHEMES = {"https"}
_BLOCKED_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0", "::1"}
_ALLOWED_OPS = {
    "health",
    "capabilities",
    "resource.evaluate",
    "live_tv.validate_url",
    "life.rank",
    "connectors.catalog",
}

# Read-only capability catalog inventoried from Legacy-AYAT (zero credentials/tokens).
_CONNECTOR_CATALOG = (
    {"id": "oauth_google", "pack": "accounts", "capabilities": ["gmail.readonly", "calendar.readonly"], "state": "NEEDS_AUTH", "cost": "free_tier_quota", "writes_enabled": False},
    {"id": "oauth_outlook", "pack": "accounts", "capabilities": ["mail.read"], "state": "NEEDS_AUTH", "cost": "free_tier_quota", "writes_enabled": False},
    {"id": "whatsapp_business", "pack": "messaging", "capabilities": ["cloud_api_manual"], "state": "NEEDS_AUTH", "cost": "provider_terms", "writes_enabled": False},
    {"id": "telegram_bot", "pack": "messaging", "capabilities": ["bot_api"], "state": "NEEDS_AUTH", "cost": "free_tier_quota", "writes_enabled": False},
    {"id": "github", "pack": "dev", "capabilities": ["repos.read"], "state": "NEEDS_AUTH", "cost": "free_tier_quota", "writes_enabled": False},
    {"id": "vercel", "pack": "dev", "capabilities": ["projects.read"], "state": "NEEDS_AUTH", "cost": "free_tier_quota", "writes_enabled": False},
    {"id": "mcp_local", "pack": "mcp", "capabilities": ["stdio.discovery", "readonly.staged_call"], "state": "DISABLED_BY_DEFAULT", "cost": "local_free", "writes_enabled": False},
    {"id": "live_tv", "pack": "media", "capabilities": ["public_iptv_url_validate"], "state": "OPT_IN_PACK", "cost": "public_catalog", "writes_enabled": False},
    {"id": "knowledge_fts", "pack": "knowledge", "capabilities": ["local_fts5_search"], "state": "OPT_IN_PACK", "cost": "local_free", "writes_enabled": False},
    {"id": "calling_livekit", "pack": "calling", "capabilities": ["webrtc_pairing_disabled"], "state": "BLOCKED_NEEDS_HOST_AND_SERVICE", "cost": "provider_terms", "writes_enabled": False},
    {"id": "routines", "pack": "automation", "capabilities": ["local_schedule_policy"], "state": "OPT_IN_PACK", "cost": "local_free", "writes_enabled": False},
    {"id": "resource_governor", "pack": "system", "capabilities": ["ram_cpu_mode_advisory"], "state": "AVAILABLE", "cost": "local_free", "writes_enabled": False},
    {"id": "life_intelligence", "pack": "companion", "capabilities": ["contextual_quiet_ranker"], "state": "OPT_IN_PACK", "cost": "local_free", "writes_enabled": False},
    {"id": "personalization", "pack": "companion", "capabilities": ["voice_locale_guidance"], "state": "AVAILABLE", "cost": "local_free", "writes_enabled": False},
    {"id": "devices_v1", "pack": "devices", "capabilities": ["ed25519_local_status"], "state": "AVAILABLE", "cost": "local_free", "writes_enabled": False},
)


def _canonical(obj: dict[str, Any]) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _sign(key: bytes, payload: dict[str, Any]) -> str:
    return hmac.new(key, _canonical(payload), hashlib.sha256).hexdigest()


def _resource_evaluate(args: dict[str, Any]) -> dict[str, Any]:
    """Deterministic resource governor mode adapted from Legacy-AYAT core/resource_governor.py."""
    free_mb = args.get("freeRamMiB")
    total_mb = args.get("totalRamMiB")
    cpu_pct = args.get("cpuPercent", 0)
    if (
        type(free_mb) not in (int, float)
        or type(total_mb) not in (int, float)
        or total_mb <= 0
        or free_mb < 0
        or type(cpu_pct) not in (int, float)
    ):
        raise ValueError("Invalid numeric RAM/CPU inputs.")
    free_pct = (free_mb / total_mb) * 100.0
    if free_mb < 768 or free_pct < 8.0:
        mode, anim, poll_s = "CRITICAL_MEMORY", "still", 120
    elif free_mb < 1536 or free_pct < 16.0 or cpu_pct >= 85:
        mode, anim, poll_s = "LOW_POWER", "calm", 60
    elif free_mb < 2560 or free_pct < 25.0 or cpu_pct >= 65:
        mode, anim, poll_s = "BALANCED", "calm", 30
    else:
        mode, anim, poll_s = "NORMAL", "full", 15
    return {
        "mode": mode,
        "freeRamPercent": round(free_pct, 1),
        "recommendedMotion": anim,
        "recommendedPollSeconds": poll_s,
        "offlineLlmAllowed": False,
    }


def _validate_live_tv_url(args: dict[str, Any]) -> dict[str, Any]:
    """Strict public stream URL check adapted from Legacy-AYAT core/live_tv.py."""
    raw = args.get("url")
    if not isinstance(raw, str) or not (1 <= len(raw) <= 512):
        return {"valid": False, "reason": "URL must be 1-512 characters."}
    u = raw.strip()
    if any(ord(c) < 32 or c.isspace() for c in u):
        return {"valid": False, "reason": "Control characters or spaces rejected."}
    parsed = urlparse(u)
    host = (parsed.hostname or "").lower()
    if parsed.scheme.lower() not in _SAFE_SCHEMES:
        return {"valid": False, "reason": "HTTPS stream URL required."}
    if not host or host in _BLOCKED_HOSTS or parsed.username or parsed.password:
        return {"valid": False, "reason": "Private, loopback, or credentialed URL blocked."}
    if re.fullmatch(r"\d+\.\d+\.\d+\.\d+", host):
        return {"valid": False, "reason": "Raw IP stream URL blocked."}
    return {"valid": True, "scheme": "https", "host": host, "rightsVerified": False}


def _life_rank(args: dict[str, Any]) -> dict[str, Any]:
    """Deterministic quiet-hours/safety-gated contextual ranker adapted from core/life_intelligence.py."""
    if args.get("emergencyStopped") is True or args.get("quietHours") is True or args.get("busy") is True:
        return {"shouldSuggest": False, "reason": "GUARD_SILENT", "suggestion": None}
    candidates = args.get("candidates")
    if not isinstance(candidates, list) or len(candidates) > 16:
        raise ValueError("candidates must be a list of at most 16 items.")
    allowed_kinds = {"hydration": 1, "meal": 2, "rest": 3, "prayer_reminder": 4, "weather": 5, "followup": 6}
    ranked = []
    for item in candidates:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("kind") or "")
        priority = item.get("priority", 0)
        if kind in allowed_kinds and type(priority) is int and 1 <= priority <= 100:
            ranked.append({"kind": kind, "priority": priority, "tie": allowed_kinds[kind]})
    if not ranked:
        return {"shouldSuggest": False, "reason": "NO_RELEVANT_EVENT", "suggestion": None}
    ranked.sort(key=lambda x: (-x["priority"], x["tie"]))
    top = ranked[0]
    return {"shouldSuggest": True, "reason": "RANKED_LOCAL_POLICY", "suggestion": {"kind": top["kind"], "priority": top["priority"]}}


def handle_request(req: dict[str, Any]) -> dict[str, Any]:
    op = req.get("op")
    args = req.get("args") if isinstance(req.get("args"), dict) else {}
    if op == "health":
        return {"protocol": PROTOCOL, "state": "READY", "python": sys.version.split()[0], "legacyMainLoaded": False, "offlineLlm": False}
    if op == "capabilities":
        return {"protocol": PROTOCOL, "ops": sorted(_ALLOWED_OPS), "packs": len(_CONNECTOR_CATALOG), "licenseNotice": "Legacy-AYAT donor ideas CC BY-NC 4.0 (non-commercial)"}
    if op == "resource.evaluate":
        return _resource_evaluate(args)
    if op == "live_tv.validate_url":
        return _validate_live_tv_url(args)
    if op == "life.rank":
        return _life_rank(args)
    if op == "connectors.catalog":
        return {"connectors": list(_CONNECTOR_CATALOG), "credentialsStored": False, "liveConnectionsVerified": False}
    raise ValueError(f"Unsupported worker op: {op!r}")


def main() -> int:
    key_hex = os.environ.get("AYAT_WORKER_KEY", "").strip()
    if len(key_hex) != 64 or not re.fullmatch(r"[a-f0-9]{64}", key_hex):
        sys.stderr.write("Missing or invalid AYAT_WORKER_KEY\n")
        return 2
    key = bytes.fromhex(key_hex)
    seen_nonces: set[str] = set()

    for line in sys.stdin:
        raw = line.encode("utf-8")
        if len(raw) > MAX_FRAME_BYTES:
            return 3
        line = line.strip()
        if not line:
            continue
        try:
            env = json.loads(line)
            if not isinstance(env, dict):
                raise ValueError("Object frame required")
            payload = env.get("payload")
            sig = env.get("hmac")
            if not isinstance(payload, dict) or not isinstance(sig, str):
                raise ValueError("Missing payload or hmac")
            expected = _sign(key, payload)
            if not hmac.compare_digest(expected, sig):
                raise ValueError("HMAC verification failed")
            if payload.get("protocol") != PROTOCOL:
                raise ValueError("Protocol mismatch")
            req_id = payload.get("id")
            nonce = payload.get("nonce")
            if not isinstance(req_id, str) or not isinstance(nonce, str) or not _NONCE_RE.match(nonce):
                raise ValueError("Invalid id or nonce")
            if nonce in seen_nonces or len(seen_nonces) >= 4096:
                raise ValueError("Replay or nonce cap exceeded")
            seen_nonces.add(nonce)

            result = handle_request(payload)
            resp_payload = {"protocol": PROTOCOL, "id": req_id, "nonce": nonce, "ok": True, "result": result}
        except Exception as exc:
            rid = env.get("payload", {}).get("id", "") if "env" in locals() and isinstance(env, dict) and isinstance(env.get("payload"), dict) else ""
            rnonce = env.get("payload", {}).get("nonce", "") if "env" in locals() and isinstance(env, dict) and isinstance(env.get("payload"), dict) else ""
            resp_payload = {"protocol": PROTOCOL, "id": str(rid), "nonce": str(rnonce), "ok": False, "error": str(exc)[:240]}

        frame = {"payload": resp_payload, "hmac": _sign(key, resp_payload)}
        sys.stdout.write(json.dumps(frame, separators=(",", ":"), ensure_ascii=False) + "\n")
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
