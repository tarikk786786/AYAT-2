"""Conservative generation admission policy for OpenAI-compatible model routes.

A model catalog, API credential or localhost address is not evidence of free
inference. Permit only documented free OpenRouter IDs at the official HTTPS
endpoint, and send explicit zero-price provider limits on each request.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import re

OPENROUTER_BASE = "https://openrouter.ai/api/v1"
_FREE_MODEL = re.compile(r"[A-Za-z0-9._-]+/[A-Za-z0-9._-]+:free")


def allows_generation(base_url: str, model: str) -> bool:
    return (base_url.rstrip("/") == OPENROUTER_BASE and
            (model == "openrouter/free" or bool(_FREE_MODEL.fullmatch(model))))


def free_request_options() -> dict:
    return {
        "provider": {"allow_fallbacks": False,
                     "max_price": {"prompt": 0, "completion": 0, "request": 0, "image": 0}},
        "plugins": [],
    }


def gemini_owner_attested_free(key: str) -> bool:
    """Explicit owner assertion, not a live billing check.

    An exact key fingerprint is required; switching keys invalidates the
    assertion. The owner must confirm the project has no linked billing or
    prepaid credits and remove the assertion if its billing status changes.
    """
    fingerprint = os.environ.get("AYAT_GEMINI_FREE_KEY_SHA256", "").strip().lower()
    if not isinstance(key, str) or not key.strip() or not re.fullmatch(r"[0-9a-f]{64}", fingerprint):
        return False
    return hmac.compare_digest(hashlib.sha256(key.strip().encode("utf-8")).hexdigest(), fingerprint)


def require_gemini_owner_attestation(key: str) -> None:
    if not gemini_owner_attested_free(key):
        raise RuntimeError("Gemini billing unverified; configure an owner-attested free project or a permitted pipeline.")
