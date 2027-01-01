"""One short-lived status-only ticket. Never accepts control or sensor payloads."""
import secrets
import threading
import time
from core import security_hub as policy

_lock = threading.Lock()
_ticket = ""
_expiry = 0.0


def revoke():
    global _ticket
    with _lock:
        _ticket = ""


def issue():
    global _ticket, _expiry
    if not policy.is_permitted("external_comms_enabled"):
        raise PermissionError
    with _lock:
        _ticket = secrets.token_urlsafe(24)
        _expiry = time.monotonic() + 1800
        return _ticket


def status(header):
    with _lock:
        if not _ticket or time.monotonic() >= _expiry or not header.isascii():
            return None
        if not secrets.compare_digest(header, "Bearer " + _ticket):
            return None
        if not policy.is_permitted("external_comms_enabled"):
            return None
        return {"service": "AYAT", "scope": "status", "online": True,
                "expires_in": max(0, int(_expiry - time.monotonic()))}
