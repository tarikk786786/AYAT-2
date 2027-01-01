"""Protected personal settings storage, sharing the memory transaction primitive.

Raw profile snapshots preserve unknown fields for future versions. Runtime
schema filtering belongs to settings_service. Never write plaintext staging.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from core import secretstore
from memory.memory_manager import _atomic_bytes, _parse_json, _transaction

FORMAT = "AYAT_PERSONAL_PROFILE_PROTECTED_1"
KEY_NAME = "personal_profile_v1"
MAX_FILE = 1024 * 1024


class ProfileStoreError(RuntimeError):
    """The profile is unreadable, cannot be encrypted or changed concurrently."""


def _json(data):
    if not isinstance(data, dict):
        raise ProfileStoreError("Personal profile must be a JSON object")
    try:
        raw = json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, RecursionError) as exc:
        raise ProfileStoreError("Personal profile is invalid") from exc
    if len(raw) > MAX_FILE:
        raise ProfileStoreError("Personal profile exceeds storage limit")
    return raw


def encode(data):
    raw = _json(data).decode("utf-8")
    payload = secretstore.protect(raw, KEY_NAME)
    if not secretstore.is_protected(payload) or secretstore.reveal(payload, KEY_NAME, cache=False) != raw:
        raise ProfileStoreError("Personal profile protection unavailable")
    result = _json({"format": FORMAT, "payload": payload})
    return result


def decode(raw):
    if len(raw) > MAX_FILE:
        raise ProfileStoreError("Personal profile exceeds storage limit")
    try:
        value = _parse_json(raw.decode("utf-8"))
        protected = isinstance(value, dict) and ("format" in value or "payload" in value)
        if protected:
            if set(value) != {"format", "payload"} or value["format"] != FORMAT or not secretstore.is_protected(value["payload"]):
                raise ProfileStoreError("Personal profile envelope is invalid")
            value = _parse_json(secretstore.reveal(value["payload"], KEY_NAME, cache=False))
        _json(value)
        return value, protected
    except ProfileStoreError:
        raise
    except Exception as exc:
        raise ProfileStoreError("Personal profile unreadable; original preserved") from exc


def _read_bytes(path):
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_FILE + 1)
    if len(raw) > MAX_FILE:
        raise ProfileStoreError("Personal profile exceeds storage limit")
    return raw


def read_locked(path):
    """Caller holds shared file transaction; migrate only after validation."""
    try:
        raw = _read_bytes(path)
    except FileNotFoundError:
        return {}
    data, protected = decode(raw)
    if not protected:
        _atomic_bytes(Path(path), encode(data))
    return data


def read(path):
    with _transaction(Path(path)):
        return read_locked(Path(path))


def snapshot(path, *, portable=False):
    path = Path(path)
    with _transaction(path):
        data = read_locked(path)
        # If the source disappeared, abort instead of archiving an empty profile.
        if not path.is_file():
            raise ProfileStoreError("Personal profile disappeared during snapshot")
        return _json(data) if portable else _read_bytes(path)


def prepare_restore(raw):
    data, protected = decode(raw)
    return raw if protected else encode(data)


def install(path, protected, *, expected_sha):
    if not decode(protected)[1]:
        raise ProfileStoreError("Restore requires a protected personal profile")
    path = Path(path)
    with _transaction(path):
        try:
            current = hashlib.sha256(_read_bytes(path)).hexdigest()
        except FileNotFoundError:
            current = None
        if current != expected_sha:
            raise ProfileStoreError("Personal profile changed since snapshot; restore cancelled")
        _atomic_bytes(path, protected)
