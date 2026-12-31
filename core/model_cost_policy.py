"""Conservative generation admission policy for OpenAI-compatible model routes.

A model catalog, API credential or localhost address is not evidence of free
inference. Permit only documented free OpenRouter IDs at the official HTTPS
endpoint, and send explicit zero-price provider limits on each request.
"""
from __future__ import annotations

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
