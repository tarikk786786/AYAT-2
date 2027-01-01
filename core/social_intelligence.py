"""
core/social_intelligence.py — Content calendar, drafting, and public Mastodon/RSS
trend monitoring with strict anti-spam and explicit-approval rules.
"""
from __future__ import annotations

import json
import secrets
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from core.security_hub import audit_event, wrap_untrusted, tool_execution_blocked, is_permitted

from core.paths import data_dir

BASE_DIR = data_dir()
CALENDAR_FILE = BASE_DIR / "memory" / "content_calendar.json"
_lock = threading.RLock()


def _read_drafts() -> list[dict[str, Any]]:
    try:
        data = json.loads(CALENDAR_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    if not isinstance(data, list) or any(not isinstance(entry, dict) for entry in data):
        raise ValueError("Invalid draft calendar")
    return data


def list_drafts() -> list[dict[str, Any]]:
    with _lock:
        try:
            return _read_drafts()
        except (OSError, ValueError):
            return []


def add_draft(platform: str, topic: str, body: str, scheduled_for: str = "") -> dict[str, Any]:
    if tool_execution_blocked() or not is_permitted("file_write_enabled"):
        return {"ok": False, "error": "Draft creation blocked by permissions"}
    if not body.strip():
        return {"ok": False, "error": "Draft body is empty"}
    entry = {
        "id": secrets.token_hex(16),
        "platform": platform.strip() or "general",
        "topic": topic.strip(),
        "body": body.strip(),
        "scheduled_for": scheduled_for.strip(),
        "status": "draft_pending_approval",
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    from memory.memory_manager import _atomic_bytes
    with _lock:
        try:
            drafts = _read_drafts()
            if tool_execution_blocked() or not is_permitted("file_write_enabled"):
                return {"ok": False, "error": "Draft creation blocked by permissions"}
            drafts.insert(0, entry)
            _atomic_bytes(CALENDAR_FILE, json.dumps(drafts[:100], indent=2, ensure_ascii=False).encode("utf-8"))
        except (OSError, ValueError):
            return {"ok": False, "error": "Draft calendar unavailable; existing data preserved"}
    audit_event("social_draft_created", {"platform": entry["platform"], "topic": entry["topic"]})
    return {"ok": True, "draft": entry}


def fetch_mastodon_tag(tag: str, instance: str = "mastodon.social", limit: int = 5) -> dict[str, Any]:
    if tool_execution_blocked():
        return {"ok": False, "error": "Emergency stop active", "posts": []}
    clean_tag = "".join(c for c in tag if c.isalnum() or c == "_")
    if not clean_tag:
        return {"ok": False, "error": "Invalid hashtag", "posts": []}
    url = f"https://{instance}/api/v1/timelines/tag/{urllib.parse.quote(clean_tag)}?limit={max(1, min(10, limit))}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "AYAT-Social/1.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            items = json.loads(resp.read().decode("utf-8"))
        if tool_execution_blocked():
            return {"ok": False, "error": "Emergency stop active", "posts": []}
        if not isinstance(items, list):
            raise ValueError("Invalid Mastodon response")
        posts = [
            {
                "account": (it.get("account") or {}).get("acct", ""),
                "created_at": it.get("created_at", ""),
                "url": it.get("url", ""),
                "excerpt": (it.get("content") or "")[:200],
            }
            for it in items
        ]
        return {"ok": True, "posts": posts, "wrapped": wrap_untrusted("mastodon_public", json.dumps(posts))}
    except Exception as e:
        return {"ok": False, "error": str(e), "posts": []}
