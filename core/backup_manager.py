"""Versioned, manifest-checked backups of AYAT data. No executable restoration."""
from __future__ import annotations

import hashlib
import io
import json
import math
import os
import shutil
import sqlite3
import tempfile
import threading
import time
import uuid
import zipfile
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Any

from core.paths import data_dir
from core.archive_crypto import (MAGIC, PORTABLE_MAGIC, PORTABLE_SUFFIX, SUFFIX,
                                 decrypted_archive, encrypted_writer)
from core.security_hub import audit_event, safe_resolve_path

BASE_DIR = data_dir()
BACKUP_DIR = BASE_DIR / "backups"
_LOCK = threading.RLock()
_BACKUP_SOURCES = (
    "config/permissions.json", "config/ayat_personality.json",
    "config/model_upgrades.json", "config/upgrade_state.json",
    "config/mcp_registry.json", "config/nearby_alerts.json",
    "config/call_policy.json", "config/improvement_controller.json",
    "memory/long_term.json", "memory/memory.json", "memory/routines.json",
    "memory/life_context.db", "memory/knowledge_index.db", "memory/awareness.db",
    "memory/api_registry.db",
)
# Portable recovery intentionally excludes credentials, policy, registry and
# controller state. Data inside user notes can still be highly sensitive.
_PORTABLE_SOURCES = (
    "config/ayat_personality.json", "memory/long_term.json", "memory/memory.json",
    "memory/routines.json", "memory/life_context.db", "memory/knowledge_index.db",
    "memory/awareness.db",
)
# Historical archives included these, but they are not restorable user state.
_LEGACY_CODE = {"core/prompt.txt", "core/upgrader.py", "config/brain_hashes.json"}
_ALLOWED = set(_BACKUP_SOURCES) | _LEGACY_CODE | {"config/api_keys.json"}
_MAX_BYTES = 512 * 1024 * 1024
_MAX_ORDINARY_JSON = 8 * 1024 * 1024


def _recovery_path(rel: str):
    """An allowlisted data name must not resolve to a different file in BASE_DIR."""
    base = Path(BASE_DIR).resolve()
    expected = base / rel
    resolved = safe_resolve_path(base, rel)
    if resolved != expected:
        raise ValueError(f"Redirected recovery path refused: {rel}")
    return resolved


def _hash_stream(stream):
    h = hashlib.sha256()
    for chunk in iter(lambda: stream.read(65536), b""):
        h.update(chunk)
    return h.hexdigest()


def _snapshot(src: Path, dst: Path):
    with closing(sqlite3.connect(src.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)) as conn:
        with closing(sqlite3.connect(str(dst), timeout=2)) as target:
            conn.backup(target)


def _archive_stream(zf, rel, source, total):
    """Hash the bytes as they are written; no separate plaintext JSON staging."""
    digest = hashlib.sha256()
    with zf.open(rel, "w") as target:
        for chunk in iter(lambda: source.read(65536), b""):
            total += len(chunk)
            if total > _MAX_BYTES:
                raise ValueError("Backup exceeds 512 MiB safety limit")
            digest.update(chunk)
            target.write(chunk)
    return total, digest.hexdigest()


def create_backup(label: str = "manual", include_api_keys: bool = False, *, passphrase: str | None = None) -> dict[str, Any]:
    """Snapshot SQLite and publish only complete authenticated encrypted archives."""
    with _LOCK:
        ts = time.strftime("%Y%m%d-%H%M%S")
        safe_label = "".join(c for c in label if c.isalnum() or c in "-_")[:24] or "manual"
        portable = passphrase is not None
        if portable and include_api_keys:
            return {"ok": False, "error": "Portable recovery cannot export credentials"}
        prefix, suffix = ("ayat-portable", PORTABLE_SUFFIX) if portable else ("ayat-backup", SUFFIX)
        zip_path = BACKUP_DIR / f"{prefix}-{ts}-{safe_label}-{uuid.uuid4().hex[:8]}{suffix}"
        manifest = {}
        total = 0
        try:
            BACKUP_DIR.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix=".snapshot-", dir=BACKUP_DIR) as folder:
                stage = Path(folder)
                building = stage / "backup.ayatbak"
                with encrypted_writer(building, passphrase=passphrase) as sink, zipfile.ZipFile(sink, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                    for index, rel in enumerate(_PORTABLE_SOURCES if portable else (*_BACKUP_SOURCES, *(("config/api_keys.json",) if include_api_keys else ()))):
                        src = _recovery_path(rel)
                        if not src.is_file():
                            continue
                        if rel == "config/api_keys.json":
                            from memory.config_manager import protected_config_snapshot
                            with io.BytesIO(protected_config_snapshot(src)) as source:
                                total, manifest[rel] = _archive_stream(zf, rel, source, total)
                        elif rel == "config/ayat_personality.json":
                            from core.protected_profile import snapshot
                            with io.BytesIO(snapshot(src, portable=portable)) as source:
                                total, manifest[rel] = _archive_stream(zf, rel, source, total)
                        elif rel == "memory/long_term.json":
                            from memory.memory_manager import snapshot_memory_file, portable_memory_snapshot
                            payload = portable_memory_snapshot(src) if portable else snapshot_memory_file(src)
                            with io.BytesIO(payload) as source:
                                total, manifest[rel] = _archive_stream(zf, rel, source, total)
                        elif Path(rel).suffix == ".db":
                            frozen = stage / f"data-{index}"
                            _snapshot(src, frozen)
                            with frozen.open("rb") as source:
                                total, manifest[rel] = _archive_stream(zf, rel, source, total)
                            frozen.unlink()
                        else:
                            with src.open("rb") as source:
                                total, manifest[rel] = _archive_stream(zf, rel, source, total)
                    zf.writestr("manifest.json", json.dumps({"created_at": ts, "label": safe_label, "files": manifest}, indent=2))
                os.replace(building, zip_path)
            with zip_path.open("rb") as f:
                sha = _hash_stream(f)
        except Exception as exc:
            return {"ok": False, "error": f"Backup failed: {type(exc).__name__}: {exc}"}
        audit_event("backup_create", {"file": zip_path.name, "count": len(manifest)})
        return {"ok": True, "path": str(zip_path), "name": zip_path.name,
                "size_kb": round(zip_path.stat().st_size / 1024, 2), "files": list(manifest), "sha256": sha[:16], "authenticated": True, "portable": portable}


def list_backups() -> list[dict[str, Any]]:
    if not BACKUP_DIR.exists():
        return []
    return [{"name": p.name, "path": str(p), "size_kb": round(p.stat().st_size / 1024, 2),
             "modified": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(p.stat().st_mtime)),
             "protected": p.suffix == SUFFIX}
            for p in managed_backup_paths(BACKUP_DIR)]


def managed_backup_paths(folder: Path) -> list[Path]:
    return sorted((p for p in folder.glob("ayat-backup-*")
                   if p.suffix in {".zip", SUFFIX} and p.is_file()),
                  key=lambda p: p.name, reverse=True)


@contextmanager
def open_backup(path: str | Path, *, passphrase: str | None = None):
    """Internal archive reader: full authentication before exposing the ZIP."""
    path = Path(path)
    with path.open("rb") as f:
        magic = f.read(len(MAGIC))
    if magic == PORTABLE_MAGIC or (magic == MAGIC and passphrase is None):
        with decrypted_archive(path, passphrase=passphrase) as stream, zipfile.ZipFile(stream) as zf:
            yield zf, True
    elif path.suffix.lower() == ".zip" and passphrase is None:
        with zipfile.ZipFile(path) as zf:
            yield zf, False
    else:
        raise ValueError("Unknown or damaged protected backup")


def _strict_json(raw: bytes):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate JSON member")
            result[key] = value
        return result

    def reject_constant(_):
        raise ValueError("Non-finite JSON number")

    def finite_float(value):
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("Non-finite JSON number")
        return number

    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique,
                      parse_constant=reject_constant, parse_float=finite_float)


def _bounded_ordinary_read(path: Path):
    with path.open("rb") as source:
        raw = source.read(_MAX_ORDINARY_JSON + 1)
    if len(raw) > _MAX_ORDINARY_JSON:
        raise ValueError("Ordinary recovery JSON exceeds storage limit")
    return raw


def _check_ordinary_json(path: Path):
    raw = _bounded_ordinary_read(path)
    value = _strict_json(raw)
    if not isinstance(value, (dict, list)):
        raise ValueError("Ordinary recovery JSON must contain an object or array")


def _ordinary_digest(path: Path):
    try:
        return hashlib.sha256(_bounded_ordinary_read(path)).hexdigest()
    except FileNotFoundError:
        return None


def _install_ordinary(rel, temp, dst, previous_sha, installed_sha, changes):
    from memory.memory_manager import _transaction
    with _transaction(dst):
        if _recovery_path(rel) != dst:
            raise ValueError(f"Recovery destination changed: {rel}")
        if _ordinary_digest(dst) != previous_sha:
            raise ValueError(f"Ordinary file changed since snapshot: {rel}")
        if _ordinary_digest(temp) != installed_sha:
            raise ValueError(f"Staged ordinary file changed: {rel}")
        if previous_sha == installed_sha:
            return  # no destination mutation needed
        # Record intent before replace, so even an exception after a successful
        # replacement can be compensated if the observed digest still matches.
        changes.append((rel, dst, previous_sha, installed_sha))
        os.replace(temp, dst)


def _rollback_ordinary(change, previous, previous_files):
    from memory.memory_manager import _atomic_bytes, _transaction
    rel, dst, previous_sha, installed_sha = change
    with _transaction(dst):
        if _recovery_path(rel) != dst:
            raise ValueError("Recovery destination changed; rollback refused")
        current = _ordinary_digest(dst)
        if current == previous_sha:
            return False  # untouched / already at the previous snapshot
        if current != installed_sha:
            raise ValueError("Ordinary file changed after restore; rollback refused")
        if previous_sha is None:
            if rel in previous_files:
                raise ValueError("Unexpected previous recovery member")
            dst.unlink()
        else:
            if previous_files.get(rel) != previous_sha:
                raise ValueError("Previous recovery member mismatch")
            with previous.open(rel) as stream:
                raw = stream.read(_MAX_ORDINARY_JSON + 1)
            if len(raw) > _MAX_ORDINARY_JSON or hashlib.sha256(raw).hexdigest() != previous_sha:
                raise ValueError("Previous ordinary file failed verification")
            _atomic_bytes(dst, raw)
        return True


def _validate(zf: zipfile.ZipFile, *, portable: bool = False) -> dict:
    members = zf.infolist()
    names = [m.filename for m in members]
    if len(names) != len(set(n.casefold() for n in names)):
        raise ValueError("Duplicate archive entries")
    if sum(m.file_size for m in members) > _MAX_BYTES:
        raise ValueError("Backup exceeds safety limit")
    if "manifest.json" not in names or zf.getinfo("manifest.json").file_size > 65536:
        raise ValueError("Missing or oversized manifest")
    manifest = _strict_json(zf.read("manifest.json"))
    if not isinstance(manifest, dict):
        raise ValueError("Invalid backup manifest")
    files = manifest.get("files")
    if not isinstance(files, dict) or set(names) != set(files) | {"manifest.json"}:
        raise ValueError("Archive entries do not match manifest")
    if not set(files).issubset(set(_PORTABLE_SOURCES) if portable else _ALLOWED):
        raise ValueError("Unexpected backup path")
    for rel, expected in files.items():
        with zf.open(rel) as f:
            if _hash_stream(f) != expected:
                raise ValueError(f"Checksum mismatch for {rel}")
    return files


def validate_backup(zip_path: str | Path, *, passphrase: str | None = None) -> dict[str, Any]:
    try:
        with open_backup(zip_path, passphrase=passphrase) as (zf, authenticated):
            files = _validate(zf, portable=passphrase is not None)
        return {"ok": True, "files": list(files), "authenticated": authenticated, "portable": passphrase is not None}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


_PROTECTED_RECOVERY_FILES = {"memory/long_term.json", "config/ayat_personality.json"}


def _install_protected(rel, dst, data, expected_sha):
    if rel == "memory/long_term.json":
        from memory.memory_manager import restore_memory_file
        restore_memory_file(dst, data, expected_sha=expected_sha)
    else:
        from core.protected_profile import install
        install(dst, data, expected_sha=expected_sha)


def _rollback_protected(rel, dst, old_bytes, installed_sha):
    """Undo only our own unchanged install, never a newer concurrent update."""
    if _recovery_path(rel) != dst:
        raise ValueError("Protected recovery destination changed; rollback refused")
    if old_bytes is not None:
        _install_protected(rel, dst, old_bytes, installed_sha)
        return
    from memory.memory_manager import _transaction, _read_bytes
    if rel == "config/ayat_personality.json":
        from core.protected_profile import _read_bytes
    with _transaction(dst):
        if hashlib.sha256(_read_bytes(dst)).hexdigest() != installed_sha:
            raise ValueError("Protected file changed after restore; rollback refused")
        dst.unlink()


_CREDENTIAL_REL = "config/api_keys.json"


def _credential_plain(raw):
    from memory import config_manager as config
    try:
        data = _strict_json(raw)
        if not isinstance(data, dict):
            raise ValueError("Settings must be an object")
        return config._decode_credentials(data)
    except Exception:
        raise ValueError("Invalid or inaccessible credential settings") from None


def _credential_canonical(raw):
    # Encryption is randomized; only compare decoded canonical JSON in memory.
    return json.dumps(_credential_plain(raw), sort_keys=True,
                      ensure_ascii=True, allow_nan=False, separators=(",", ":"))


def _credential_read(dst):
    try:
        return _bounded_ordinary_read(dst)
    except FileNotFoundError:
        return None


def _credential_digest(raw):
    return None if raw is None else hashlib.sha256(raw).hexdigest()


def _install_credentials(dst, encoded, previous, changes):
    from memory import config_manager as config
    with config._lock:  # same lock as all in-process settings setters
        if _recovery_path(_CREDENTIAL_REL) != dst:
            raise ValueError("Credential recovery destination changed")
        current = _credential_read(dst)
        if (current is None) != (previous is None) or (
            current is not None and _credential_canonical(current) != _credential_canonical(previous)
        ):
            raise ValueError("Credential settings changed since snapshot")
        # Record before replace; a fault after replacement must be compensable.
        changes.append((dst, _credential_digest(current), _credential_digest(encoded), previous))
        config._write_protected_config_bytes(dst, encoded)


def _rollback_credentials(change):
    from memory import config_manager as config
    dst, before_sha, installed_sha, previous = change
    with config._lock:
        if _recovery_path(_CREDENTIAL_REL) != dst:
            raise ValueError("Credential recovery destination changed; rollback refused")
        raw = _credential_read(dst)
        current = _credential_digest(raw)
        if current == before_sha:
            return False
        if current != installed_sha:
            raise ValueError("Credential settings changed after restore; rollback refused")
        if previous is None:
            dst.unlink()
        else:
            # Previous bytes came exclusively from the authenticated local
            # pre-restore snapshot, with legacy credentials already protected.
            config._write_protected_config_bytes(dst, previous)
        return True


def restore_backup(zip_path: str | Path, *, include_api_keys: bool = False, allow_legacy: bool = False, passphrase: str | None = None) -> dict[str, Any]:
    """Authenticate, preflight and restore declared data; never restore code.

    SQLite files are restored via its backup API instead of replacing a live DB.
    Security permissions and credentials require explicit local reconfiguration.
    Legacy ZIPs require a separate trusted-source opt-in. Ordinary JSON, credential and
    protected-store writes are compensated on observed failure if unchanged;
    use a quiescent runtime, since not all writers share the recovery locks.
    """
    with _LOCK:
        prior_path = None
        restored = []
        writing = False
        protected_changes = []
        ordinary_changes = []
        credential_changes = []
        try:
            with open_backup(zip_path, passphrase=passphrase) as (zf, authenticated):
                files = _validate(zf, portable=passphrase is not None)
                if passphrase is not None and include_api_keys:
                    raise ValueError("Portable recovery cannot restore credentials")
                if not authenticated and not allow_legacy:
                    raise ValueError("Legacy ZIP is unauthenticated; explicit trusted-source restore required")
                skipped = sorted(set(files) & (_LEGACY_CODE | {"config/permissions.json"} |
                                               (set() if include_api_keys else {"config/api_keys.json"})))
                config_data = None
                if include_api_keys and "config/api_keys.json" in files:
                    from memory.config_manager import _encoded_config_bytes
                    if zf.getinfo(_CREDENTIAL_REL).file_size > _MAX_ORDINARY_JSON:
                        raise ValueError("Settings archive entry is too large")
                    config_data = _encoded_config_bytes(_credential_plain(zf.read(_CREDENTIAL_REL)))
                    if len(config_data) > _MAX_ORDINARY_JSON:
                        raise ValueError("Protected settings exceed storage limit")
                protected_data = {}
                if "memory/long_term.json" in files:
                    from memory.memory_manager import prepare_memory_restore, _MAX_FILE_BYTES
                    if zf.getinfo("memory/long_term.json").file_size > _MAX_FILE_BYTES:
                        raise ValueError("Memory archive entry is too large")
                    protected_data["memory/long_term.json"] = prepare_memory_restore(zf.read("memory/long_term.json"))
                if "config/ayat_personality.json" in files:
                    from core.protected_profile import prepare_restore, MAX_FILE
                    if zf.getinfo("config/ayat_personality.json").file_size > MAX_FILE:
                        raise ValueError("Personal profile archive entry is too large")
                    protected_data["config/ayat_personality.json"] = prepare_restore(zf.read("config/ayat_personality.json"))
                BACKUP_DIR.mkdir(parents=True, exist_ok=True)
                with tempfile.TemporaryDirectory(prefix=".restore-", dir=BACKUP_DIR) as folder:
                    staged = {}
                    for i, rel in enumerate(files):
                        if rel in skipped or rel in _PROTECTED_RECOVERY_FILES or rel == "config/api_keys.json":
                            continue
                        dst = _recovery_path(rel)
                        if Path(rel).suffix == ".json" and zf.getinfo(rel).file_size > _MAX_ORDINARY_JSON:
                            raise ValueError(f"Ordinary recovery JSON exceeds storage limit: {rel}")
                        temp = Path(folder) / f"item-{i}"
                        with zf.open(rel) as src, temp.open("wb") as out:
                            shutil.copyfileobj(src, out)
                        with temp.open("rb") as stream:
                            if _hash_stream(stream) != files[rel]:
                                raise ValueError(f"Staged checksum mismatch for {rel}")
                        if Path(rel).suffix == ".db":
                            with closing(sqlite3.connect(temp.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)) as source:
                                check = source.execute("PRAGMA quick_check(1)").fetchone()
                                if not check or check[0] != "ok":
                                    raise ValueError(f"SQLite preflight failed for {rel}")
                        else:
                            _check_ordinary_json(temp)
                        staged[rel] = (temp, dst)
                    # All ordinary files and SQLite databases are staged and
                    # checked before any destination is changed.
                    prior = create_backup("pre-restore", include_api_keys=include_api_keys)
                    if not prior.get("ok"):
                        return {"ok": False, "error": "Pre-restore snapshot failed"}
                    prior_path = prior["path"]
                    with open_backup(prior_path) as (previous, protected):
                        if not protected:
                            raise ValueError("Pre-restore snapshot must be authenticated")
                        previous_files = _validate(previous)
                        old_data = {rel: previous.read(rel) if rel in previous_files else None
                                    for rel in protected_data}
                        previous_credentials = None
                        if config_data is not None and _CREDENTIAL_REL in previous_files:
                            if previous.getinfo(_CREDENTIAL_REL).file_size > _MAX_ORDINARY_JSON:
                                raise ValueError("Previous protected settings exceed storage limit")
                            previous_credentials = previous.read(_CREDENTIAL_REL)
                            _credential_plain(previous_credentials)
                    if protected_data:
                        for rel, data in protected_data.items():
                            dst = _recovery_path(rel)
                            _install_protected(rel, dst, data, previous_files.get(rel))
                            protected_changes.append((rel, dst, old_data[rel], hashlib.sha256(data).hexdigest()))
                            restored.append(rel)
                    for rel in files:
                        if rel in skipped or rel in _PROTECTED_RECOVERY_FILES:
                            continue
                        if rel == "config/api_keys.json" and config_data is not None:
                            _install_credentials(_recovery_path(rel), config_data,
                                                 previous_credentials, credential_changes)
                            restored.append(rel)
                            continue
                        temp, dst = staged[rel]
                        if _recovery_path(rel) != dst:
                            raise ValueError(f"Recovery destination changed: {rel}")
                        dst.parent.mkdir(parents=True, exist_ok=True)
                        if Path(rel).suffix == ".db":
                            writing = True  # live SQLite changes are not compensated here
                            with closing(sqlite3.connect(temp.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)) as source:
                                with closing(sqlite3.connect(str(dst), timeout=2)) as target:
                                    source.backup(target)
                        else:
                            _install_ordinary(rel, temp, dst, previous_files.get(rel), files[rel], ordinary_changes)
                        restored.append(rel)
                audit_event("backup_restore", {"file": Path(zip_path).name, "restored": len(restored)})
                return {"ok": True, "verified": True, "authenticated": authenticated, "restored": restored, "skipped": skipped,
                        "pre_restore_backup": prior_path}
        except Exception as exc:
            rolled_back, rollback_conflicts = [], []
            if ordinary_changes:
                try:
                    with open_backup(prior_path) as (previous, authenticated):
                        if not authenticated:
                            raise ValueError("Pre-restore snapshot must be authenticated")
                        previous_files = _validate(previous)
                        for change in reversed(ordinary_changes):
                            rel = change[0]
                            try:
                                if _rollback_ordinary(change, previous, previous_files):
                                    rolled_back.append(rel)
                                if rel in restored:
                                    restored.remove(rel)
                            except Exception:
                                rollback_conflicts.append(rel)
                except Exception:
                    rollback_conflicts.extend(change[0] for change in ordinary_changes
                                              if change[0] not in rolled_back and change[0] not in rollback_conflicts)
            for change in reversed(credential_changes):
                try:
                    if _rollback_credentials(change):
                        rolled_back.append(_CREDENTIAL_REL)
                    if _CREDENTIAL_REL in restored:
                        restored.remove(_CREDENTIAL_REL)
                except Exception:
                    rollback_conflicts.append(_CREDENTIAL_REL)
            for rel, dst, old, installed_sha in reversed(protected_changes):
                try:
                    _rollback_protected(rel, dst, old, installed_sha)
                    rolled_back.append(rel)
                    restored.remove(rel)
                except Exception:
                    rollback_conflicts.append(rel)
            partial = writing or bool(rollback_conflicts)
            return {"ok": False, "verified": False, "error": str(exc), "restored": restored,
                    "pre_restore_backup": prior_path, "may_be_partial": partial,
                    "rolled_back": rolled_back, "rollback_conflicts": rollback_conflicts,
                    "note": ("Restore may be partial; use the pre-restore snapshot to recover."
                             if partial else "No destination writes remain from this restore.")}


def create_encrypted_recovery(
    records: list[dict[str, Any]],
    passphrase: str,
    *,
    label: str = "recovery",
) -> dict[str, Any]:
    """Export up to 100 bounded workspace records using AYAT_ENCRYPTED_RECOVERY_1."""
    from core.recovery_crypto import SNAPSHOT_SCHEMA, encrypt_recovery

    snapshot = {
        "schema": SNAPSHOT_SCHEMA,
        "label": str(label or "recovery")[:48],
        "records": list(records),
    }
    try:
        envelope = encrypt_recovery(snapshot, passphrase)
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        ts = time.strftime("%Y%m%d-%H%M%S")
        safe_label = "".join(c for c in label if c.isalnum() or c in "-_")[:24] or "recovery"
        out_path = BACKUP_DIR / f"ayat-recovery-{ts}-{safe_label}-{uuid.uuid4().hex[:8]}.ayatenc.json"
        tmp_path = out_path.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(envelope, indent=2), encoding="utf-8")
        os.replace(tmp_path, out_path)
        audit_event("encrypted_recovery_export", {"file": out_path.name, "records": len(snapshot["records"])})
        return {"ok": True, "path": str(out_path), "name": out_path.name, "format": envelope["format"], "records": len(snapshot["records"])}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def open_encrypted_recovery(path_or_envelope: str | Path | dict[str, Any], passphrase: str) -> dict[str, Any]:
    """Authenticate and decrypt an AYAT_ENCRYPTED_RECOVERY_1 file or envelope object."""
    from core.recovery_crypto import decrypt_recovery

    try:
        if isinstance(path_or_envelope, dict):
            envelope = path_or_envelope
        else:
            p = Path(path_or_envelope)
            envelope = json.loads(p.read_text(encoding="utf-8"))
        snapshot = decrypt_recovery(envelope, passphrase)
        audit_event("encrypted_recovery_open", {"records": len(snapshot.get("records", []))})
        return {"ok": True, "snapshot": snapshot}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}

