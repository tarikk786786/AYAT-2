"""Shared, fail-closed integrity inventory for runtime and Windows candidate checks.

This is a local consistency check against reviewed source hashes, not a signed
release or protection from an attacker who can replace both code and manifest.
"""
from __future__ import annotations

import hashlib
import json
import re
import stat
from pathlib import Path

EXPECTED_BRAIN_FILES = frozenset({
    "main.py", "core/gemini.py", "core/llm_client.py", "core/tasks/brain.py",
    "core/tasks/engine.py", "providers/engine_pipeline.py",
    "core/tasks/effects.py", "core/tasks/store.py", "core/tasks/research.py",
    "core/tasks/tools.py", "core/brain_manifest.py", "core/security_hub.py",
})
_SHA256 = re.compile(r"[0-9a-f]{64}")
_MAX_MANIFEST = 128 * 1024
_MAX_SOURCE = 8 * 1024 * 1024


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate integrity manifest key")
        result[key] = value
    return result


def _redirected(st):
    return stat.S_ISLNK(st.st_mode) or bool(
        getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _plain_file(base: Path, path: Path):
    base = base.absolute()
    path = path.absolute()
    parts = path.relative_to(base).parts
    if not parts or ".." in parts:
        raise ValueError("Invalid integrity file path")
    current = base
    base_stat = current.lstat()
    if _redirected(base_stat) or not stat.S_ISDIR(base_stat.st_mode):
        raise ValueError("Unsafe integrity base directory")
    for i, part in enumerate(parts):
        current = current / part
        st = current.lstat()
        if _redirected(st):
            raise ValueError("Integrity path uses a link or reparse point")
        if i < len(parts) - 1 and not stat.S_ISDIR(st.st_mode):
            raise ValueError("Invalid integrity directory")
    if not stat.S_ISREG(st.st_mode):
        raise ValueError("Integrity target is not a regular file")
    return current, st


def _bounded_read(base: Path, path: Path, limit: int):
    p, st = _plain_file(base, path)
    if st.st_size > limit:
        raise ValueError("Integrity file exceeds size limit")
    with p.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("Integrity file exceeds size limit")
    return raw


def load_manifest(base: Path, path: Path):
    data = json.loads(_bounded_read(Path(base), Path(path), _MAX_MANIFEST).decode("utf-8"),
                      object_pairs_hook=_unique_object)
    if not isinstance(data, dict):
        raise ValueError("Integrity manifest is not an object")
    hashes = data.get("hashes")
    if not isinstance(hashes, dict) or set(hashes) != EXPECTED_BRAIN_FILES:
        raise ValueError("Protected source manifest does not cover the exact expected files")
    if any(not isinstance(value, str) or not _SHA256.fullmatch(value) for value in hashes.values()):
        raise ValueError("Invalid protected source SHA-256")
    return data


def source_digest(base: Path, rel: str):
    if rel not in EXPECTED_BRAIN_FILES:
        raise ValueError("Unexpected protected source path")
    raw = _bounded_read(Path(base), Path(base) / rel, _MAX_SOURCE)
    return hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()


def verify_sources(base: Path, hashes: dict):
    results = {}
    for rel, expected in hashes.items():
        try:
            actual = source_digest(base, rel)
            ok = actual == expected
            results[rel] = {"ok":ok, "status":"intact" if ok else "modified", "sha256":actual[:16]}
        except FileNotFoundError:
            results[rel] = {"ok":False, "status":"missing"}
        except (OSError, ValueError):
            results[rel] = {"ok":False, "status":"unreadable_or_unsafe"}
    return results
