import json
import hashlib
import os
import tempfile
import time
from contextlib import contextmanager
from threading import local
import re
import unicodedata
from datetime import datetime
from threading import RLock
from pathlib import Path
import sys


def get_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


BASE_DIR         = get_base_dir()
MEMORY_PATH      = BASE_DIR / "memory" / "long_term.json"
_lock            = RLock()
MAX_VALUE_LENGTH = 380

# ── Why there are two very different numbers here ────────────────────────────
#
# There used to be one: MEMORY_MAX_CHARS = 2200, applied to the whole store. It
# was a *storage* limit, and it existed only because the entire memory was
# pasted into the system prompt on every connect — so growing the memory grew
# every single request. When it filled, _trim_to_limit() deleted the oldest
# entries and printed one line to a console nobody reads. A memory described as
# "deeply remembers projects, preferences and personal context" was in practice
# two pages long, and quietly forgot your sister's name after a few weeks.
#
# Storage and prompt budget are now separate concerns:
#
#   MEMORY_MAX_CHARS  — a runaway guard, not a feature limit. Nothing normal
#                       reaches it; a bug writing in a loop does.
#   PROMPT_CORE_CHARS — what actually rides in the system prompt every session.
#                       Smaller than the old whole-memory dump, so sessions
#                       start *faster* than before, not slower.
#
# Everything above the core stays on disk and is fetched on demand by the
# recall_memory tool — see search_memory() and format_memory_for_prompt().
MEMORY_MAX_CHARS  = 200_000
PROMPT_CORE_CHARS = 900
PROMPT_INDEX_CHARS = 420
# Most entries any one category may contribute to the core block, so a person
# with forty stored preferences still gets their sister into the prompt.
PROMPT_MAX_PER_CATEGORY = 6

def _empty_memory() -> dict:
    return {
        "identity":      {},
        "preferences":   {},
        "projects":      {},
        "relationships": {},
        "wishes":        {},
        "notes":         {},
    }

class MemoryStoreError(RuntimeError):
    """Memory cannot be read or the snapshot is no longer current."""


def _validate_memory(data):
    if not isinstance(data, dict):
        raise MemoryStoreError("Memory root is not an object; original preserved.")
    for key in _empty_memory():
        if key in data and not isinstance(data[key], dict):
            raise MemoryStoreError("Memory category is invalid; original preserved.")
    if "sessions" in data and not isinstance(data["sessions"], list):
        raise MemoryStoreError("Memory sessions are invalid; original preserved.")
    return data


_FORMAT = "AYAT_MEMORY_PROTECTED_1"
_PROTECTION_NAME = "personal_long_term_memory_v1"
_MAX_FILE_BYTES = 8 * 1024 * 1024
_LOCK_TIMEOUT_SECONDS = 5.0
_held_locks = local()


def _lock_path(path: Path) -> Path:
    return path.with_name(f".{path.name}.lock")


@contextmanager
def _transaction(path: Path | None = None):
    """Cooperative cross-process exclusion; the persistent lock is never deleted."""
    path = Path(path if path is not None else MEMORY_PATH)
    resolved = path.resolve()
    key = os.path.normcase(str(resolved))
    with _lock:
        held = getattr(_held_locks, "paths", None)
        if held is None:
            held = _held_locks.paths = set()
        if key in held:
            yield
            return
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            stream = _lock_path(resolved).open("a+b")
        except OSError as exc:
            raise MemoryStoreError("Memory transaction lock unavailable.") from exc
        with stream:
            if stream.seek(0, os.SEEK_END) == 0:
                stream.write(b"\0")
                stream.flush()
            deadline = time.monotonic() + _LOCK_TIMEOUT_SECONDS
            while True:
                try:
                    if os.name == "nt":
                        import msvcrt
                        stream.seek(0)
                        msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                    else:
                        import fcntl
                        fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError as exc:
                    if time.monotonic() >= deadline:
                        raise MemoryStoreError("Memory transaction busy; retry later.") from exc
                    time.sleep(0.025)
            held.add(key)
            try:
                yield
            finally:
                held.remove(key)
                if os.name == "nt":
                    stream.seek(0)
                    msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def _parse_json(raw):
    # Reject duplicate member names rather than silently losing a fact.
    def unique(pairs):
        data = {}
        for key, value in pairs:
            if key in data:
                raise ValueError("duplicate memory member")
            data[key] = value
        return data
    return json.loads(raw, object_pairs_hook=unique)


def _decode_memory(raw: bytes) -> tuple[dict, bool]:
    from core import secretstore
    if len(raw) > _MAX_FILE_BYTES:
        raise MemoryStoreError("Memory exceeds bounded storage size; original preserved.")
    try:
        obj = _parse_json(raw.decode("utf-8"))
        protected = isinstance(obj, dict) and ("format" in obj or "payload" in obj)
        if protected:
            if set(obj) != {"format", "payload"} or obj["format"] != _FORMAT or not secretstore.is_protected(obj["payload"]):
                raise MemoryStoreError("Memory protection envelope invalid; original preserved.")
            payload = secretstore.reveal(obj["payload"], _PROTECTION_NAME, cache=False)
            if not payload:
                raise MemoryStoreError("Memory cannot be decrypted on this account; original preserved.")
            obj = _parse_json(payload)
        data = _validate_memory(obj)
    except MemoryStoreError:
        raise
    except Exception as exc:
        raise MemoryStoreError("Memory unreadable or protection unavailable; original preserved.") from exc
    for key in _empty_memory():
        data.setdefault(key, {})
    return data, protected


def _encode_memory(data: dict) -> bytes:
    from core import secretstore
    _validate_memory(data)
    try:
        plain = json.dumps(data, ensure_ascii=False, allow_nan=False)
        protected = secretstore.protect(plain, _PROTECTION_NAME)
        if not secretstore.is_protected(protected) or secretstore.reveal(protected, _PROTECTION_NAME, cache=False) != plain:
            raise MemoryStoreError("Memory encryption unavailable; original preserved.")
        raw = json.dumps({"format": _FORMAT, "payload": protected}, indent=2).encode("utf-8")
        if len(raw) > _MAX_FILE_BYTES:
            raise MemoryStoreError("Memory exceeds bounded storage size; original preserved.")
        return raw
    except MemoryStoreError:
        raise
    except Exception as exc:
        raise MemoryStoreError("Memory encryption failed; original preserved.") from exc


def _read_bytes(path: Path) -> bytes:
    with path.open("rb") as stream:
        raw = stream.read(_MAX_FILE_BYTES + 1)
    if len(raw) > _MAX_FILE_BYTES:
        raise MemoryStoreError("Memory exceeds bounded storage size; original preserved.")
    return raw


def _atomic_bytes(path: Path, raw: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=path.parent, prefix=f".{path.name}.", suffix=".tmp", delete=False,
        ) as stream:
            temporary = Path(stream.name)
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _read_file_locked(path: Path) -> dict:
    try:
        raw = _read_bytes(path)
    except FileNotFoundError:
        return _empty_memory()
    except OSError as exc:
        raise MemoryStoreError("Memory unreadable; original preserved.") from exc
    data, protected = _decode_memory(raw)
    if not protected:
        # No plaintext staging or extra plaintext migration copy. Original
        # remains intact until verified protection is atomically published.
        try:
            _atomic_bytes(path, _encode_memory(data))
        except OSError as exc:
            raise MemoryStoreError("Memory migration failed; original preserved.") from exc
    return data


def _read_locked() -> dict:
    return _read_file_locked(MEMORY_PATH)


def read_memory_file(path: Path) -> dict:
    """Strict read for approved consumers of this store format."""
    path = Path(path)
    with _transaction(path):
        return _read_file_locked(path)


def snapshot_memory_file(path: Path) -> bytes:
    """A verified, protected archive snapshot under the same writer lock."""
    path = Path(path)
    with _transaction(path):
        _read_file_locked(path)
        return _read_bytes(path)


def portable_memory_snapshot(path: Path) -> bytes:
    """Strict snapshot for immediate encryption inside a portable archive.

    Never write the returned plaintext to a separate file or a legacy ZIP.
    """
    path = Path(path)
    with _transaction(path):
        data = _read_file_locked(path)
        raw = json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")
        if len(raw) > _MAX_FILE_BYTES:
            raise MemoryStoreError("Portable memory exceeds bounded storage size.")
        return raw


def prepare_memory_restore(raw: bytes) -> bytes:
    """Authenticate a backup before touching any destination; migrate legacy in RAM."""
    data, protected = _decode_memory(raw)
    return raw if protected else _encode_memory(data)


def restore_memory_file(path: Path, protected: bytes, *, expected_sha: str | None) -> None:
    """Replace only if memory has not changed since the pre-restore snapshot."""
    path = Path(path)
    _, encrypted = _decode_memory(protected)
    if not encrypted:
        raise MemoryStoreError("Restore requires a protected memory envelope.")
    with _transaction(path):
        try:
            current = hashlib.sha256(_read_bytes(path)).hexdigest()
        except FileNotFoundError:
            current = None
        if current != expected_sha:
            raise MemoryStoreError("Memory changed since recovery snapshot; restore cancelled.")
        _atomic_bytes(path, protected)


def _fingerprint(data: dict) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=True).encode("utf-8")).hexdigest()


class _MemorySnapshot(dict):
    """Preserve legacy dict API while detecting stale full-store saves."""
    def __init__(self, data, fingerprint):
        super().__init__(data)
        self.fingerprint = fingerprint


def load_memory() -> dict:
    try:
        with _transaction():
            data = _read_locked()
            return _MemorySnapshot(data, _fingerprint(data))
    except (MemoryStoreError, OSError):
        _memory_log("[Memory] Store unreadable; memory unavailable. Original preserved.")
        return _MemorySnapshot(_empty_memory(), None)


def _write_locked(data: dict) -> None:
    """Commit authenticated protection or preserve original bytes."""
    _atomic_bytes(MEMORY_PATH, _encode_memory(data))


def mutate_memory(mutator):
    """Run a short local mutation against the latest store; no external work under the lock."""
    with _transaction():
        data = _read_locked()
        before = _fingerprint(data)
        result = mutator(data)
        if _fingerprint(data) != before:
            _write_locked(data)
        return result


def _all_entries(memory: dict) -> list[tuple]:
    entries = []
    for cat, items in memory.items():
        if not isinstance(items, dict):
            continue
        for key, entry in items.items():
            if isinstance(entry, dict) and "value" in entry:
                entries.append((cat, key, entry))
    return entries


# Set by main.py so a trim can reach the activity log. Deleting something a
# person told you and mentioning it only on stdout is how a memory loses trust.
_trim_notifier = None


def set_trim_notifier(fn) -> None:
    """Register a callable(str) that surfaces trims to the user."""
    global _trim_notifier
    _trim_notifier = fn


def _trim_to_limit(memory: dict, *, deferred: list | None = None) -> dict:
    if len(json.dumps(memory, ensure_ascii=False)) <= MEMORY_MAX_CHARS:
        return memory
    entries = _all_entries(memory)
    entries.sort(key=lambda t: t[2].get("updated", "0000-00-00"))
    dropped = []
    for cat, key, _ in entries:
        if len(json.dumps(memory, ensure_ascii=False)) <= MEMORY_MAX_CHARS:
            break
        del memory[cat][key]
        dropped.append(f"{cat}/{key}")
    if deferred is not None:
        deferred.extend(dropped)
    else:
        _notify_trim(dropped)
    return memory


def _memory_log(message: str) -> None:
    # A closed console or Windows legacy codepage must not turn a completed
    # encrypted write into an apparent failure and trigger duplicate retries.
    try:
        print(message)
    except (OSError, UnicodeError):
        pass


def _notify_trim(dropped: list) -> None:
    if dropped:
        _memory_log(f"[Memory] Trimmed {len(dropped)} entries")
    if dropped and _trim_notifier:
        try:
            _trim_notifier(
                f"SYS: Memory full — forgot {len(dropped)} oldest entries "
                f"({', '.join(dropped[:3])}{'…' if len(dropped) > 3 else ''})"
            )
        except Exception:
            pass
    

def _commit_trimmed_locked(memory: dict) -> None:
    dropped = []
    _write_locked(_trim_to_limit(memory, deferred=dropped))
    _notify_trim(dropped)


def save_memory(memory: dict) -> None:
    if not isinstance(memory, dict):
        return
    with _transaction():
        current = _read_locked()
        if isinstance(memory, _MemorySnapshot) and memory.fingerprint != _fingerprint(current):
            raise MemoryStoreError("Memory changed or was unreadable; refresh and retry.")
        _commit_trimmed_locked(memory)
        if isinstance(memory, _MemorySnapshot):
            memory.fingerprint = _fingerprint(_read_locked())


def _truncate_value(val: str) -> str:
    if isinstance(val, str) and len(val) > MAX_VALUE_LENGTH:
        return val[:MAX_VALUE_LENGTH].rstrip() + "…"
    return val


def _recursive_update(target: dict, updates: dict) -> bool:
    changed = False
    for key, value in updates.items():
        if value is None:
            continue
        if isinstance(value, str) and not value.strip():
            continue
        if isinstance(value, dict) and "value" not in value:
            if key not in target or not isinstance(target[key], dict):
                target[key] = {}
                changed = True
            if _recursive_update(target[key], value):
                changed = True
        else:
            new_val  = _truncate_value(str(value["value"] if isinstance(value, dict) else value))
            entry    = {"value": new_val, "updated": datetime.now().strftime("%Y-%m-%d")}
            existing = target.get(key, {})
            if not isinstance(existing, dict) or existing.get("value") != new_val:
                target[key] = entry
                changed = True
    return changed


def update_memory(memory_update: dict) -> dict:
    if not isinstance(memory_update, dict) or not memory_update:
        return load_memory()
    with _transaction():
        memory = _read_locked()
        if _recursive_update(memory, memory_update):
            _commit_trimmed_locked(memory)
            _memory_log(f"[Memory] Saved {len(memory_update)} categories")
        return _MemorySnapshot(memory, _fingerprint(memory))

def _entry_value(entry) -> str:
    """Accept both the {'value': ..., 'updated': ...} shape and a bare string,
    because early versions of the store wrote plain strings."""
    if isinstance(entry, dict):
        return str(entry.get("value", "") or "").strip()
    return str(entry or "").strip()


def _pretty(key: str) -> str:
    return key.replace("_", " ").strip()


# Identity is always in the prompt; these categories compete for the remaining
# budget by recency.
_CATEGORY_LABELS = {
    "preferences":   "Preferences",
    "projects":      "Active projects / goals",
    "relationships": "People in their life",
    "wishes":        "Wishes / plans",
    "notes":         "Notes",
}

_IDENTITY_FIELDS = ["name", "age", "birthday", "city", "job",
                    "language", "school", "nationality"]


def format_memory_for_prompt(memory: dict | None) -> str:
    """Build the memory block that goes into the system prompt.

    This used to dump everything. It now sends three things:

      1. IDENTITY  - always, in full. It is small, and it is wrong for the
         assistant to have to look up your name.
      2. RECENT    - the most recently updated entries from every other
         category, up to PROMPT_CORE_CHARS. Recency is the cheapest useful
         relevance signal available without embeddings.
      3. AN INDEX  - the *keys* of everything else, values omitted.

    Point 3 is what makes recall work at all. A model cannot decide to look
    something up if it does not know the thing exists: with only points 1 and 2,
    "who is Ayse?" would get "I don't know" while ayse_sister sat on disk
    unread. The index costs a few hundred characters and turns recall from a
    gamble into a lookup.

    Net effect on latency: this block is SMALLER than the old full dump, so
    every session connects with fewer tokens. Occasionally the model spends one
    extra round trip on recall_memory - covered by the acknowledgment it
    already speaks before any slow step."""
    if not memory:
        return ""

    core_lines: list[str] = []

    # 1. Identity - always, in full
    identity = memory.get("identity", {}) or {}
    for field in _IDENTITY_FIELDS:
        val = _entry_value(identity.get(field))
        if not val:
            continue
        if field == "language":
            # Labelled as an observation, not a setting. A bare "Language:
            # English" line written months ago reads like a standing order and
            # was one of the reasons a Turkish question came back in English.
            core_lines.append(
                f"Has spoken to you in: {val} (an observation about the past — "
                f"always answer in the language of their CURRENT message)")
        else:
            core_lines.append(f"{field.title()}: {val}")
    for key, entry in identity.items():
        if key in _IDENTITY_FIELDS:
            continue
        val = _entry_value(entry)
        if val:
            core_lines.append(f"{_pretty(key).title()}: {val}")

    # 2. Everything else, most recently updated first
    rest: list[tuple[str, str, str, str]] = []   # (updated, cat, key, value)
    for cat in _CATEGORY_LABELS:
        for key, entry in (memory.get(cat, {}) or {}).items():
            val = _entry_value(entry)
            if not val:
                continue
            updated = (entry.get("updated", "") if isinstance(entry, dict) else "") or "0000-00-00"
            rest.append((updated, cat, key, val))
    rest.sort(key=lambda t: t[0], reverse=True)

    used    = sum(len(l) + 1 for l in core_lines)
    shown: dict[str, list[str]] = {}
    overflow: dict[str, list[str]] = {}

    # Recency decides order, but no single category may take the whole budget.
    # Without the cap, someone with forty stored preferences gets a prompt that
    # is forty preferences and not one person's name — the categories that
    # matter most in conversation are also the ones that change least often, so
    # pure recency systematically buries them.
    per_cat_used: dict[str, int] = {}
    for _updated, cat, key, val in rest:
        line = f"  - {_pretty(key).title()}: {val}"
        if (per_cat_used.get(cat, 0) < PROMPT_MAX_PER_CATEGORY
                and used + len(line) + 1 <= PROMPT_CORE_CHARS):
            shown.setdefault(cat, []).append(line)
            per_cat_used[cat] = per_cat_used.get(cat, 0) + 1
            used += len(line) + 1
        else:
            overflow.setdefault(cat, []).append(_pretty(key))

    # The index is a table of contents, so it is interleaved across categories
    # rather than continuing in recency order. Sorted by recency it would list
    # twenty-four preferences before the first relationship, and the one entry
    # the index exists for — the old fact the model has no other way to know
    # about — would fall off the end.
    indexed: list[str] = []
    if overflow:
        cats  = [c for c in _CATEGORY_LABELS if overflow.get(c)]
        cursor = {c: 0 for c in cats}
        while cats:
            for cat in list(cats):
                i = cursor[cat]
                if i >= len(overflow[cat]):
                    cats.remove(cat)
                    continue
                indexed.append(overflow[cat][i])
                cursor[cat] = i + 1

    for cat, label in _CATEGORY_LABELS.items():
        if shown.get(cat):
            core_lines.append("")
            core_lines.append(f"{label}:")
            core_lines.extend(shown[cat])

    if not core_lines and not indexed:
        return ""

    out = [
        "[WHAT YOU KNOW ABOUT THIS PERSON — use naturally, never recite like a list]",
        *core_lines,
    ]

    # 3. The index of what is on disk but not in this prompt
    if indexed:
        budget, names = PROMPT_INDEX_CHARS, []
        for n in indexed:
            if budget - len(n) - 2 < 0:
                break
            names.append(n)
            budget -= len(n) + 2
        if names:
            out.append("")
            out.append(
                "[ALSO REMEMBERED — values not shown here. Call recall_memory "
                "with a keyword to read any of these before saying you do not know]"
            )
            out.append(", ".join(names)
                       + (f" (+{len(indexed) - len(names)} more)"
                          if len(indexed) > len(names) else ""))

    return "\n".join(out) + "\n"


# ── Recall ────────────────────────────────────────────────────────────────────

_RECALL_STOP_WORDS = frozenset(
    "the a an is are was what who when where how do does did you your my me "
    "about tell remember know please ki ka ke hai hain mera meri mere mujhe "
    "kya batao mein ko क्या कौन मेरा मेरी मेरे मुझे है हैं का की के में "
    "بتاؤ کیا کون میرا میری میرے مجھے ہے ہیں کا کی کے میں".split()
)


def _recall_words(text: str) -> list[str]:
    # Keep combining marks (essential for Devanagari and Urdu) attached.
    cleaned = "".join(c if c.isalnum() or unicodedata.category(c).startswith("M")
                      else " " for c in unicodedata.normalize("NFKC", text).casefold())
    return cleaned.split()


def _score(query_words: list[str], cat: str, key: str, value: str) -> int:
    """Exact words outrank weak substrings; a shared category alone is weak."""
    keys = set(_recall_words(key))
    vals = set(_recall_words(value))
    cats = set(_recall_words(cat))
    score = 0
    for word in set(query_words):
        if word in keys:
            score += 10
        elif len(word) >= 3 and any(k.startswith(word) for k in keys):
            score += 4
        if word in vals:
            score += 5
        if word in cats:
            score += 1
    return score


def search_memory(query: str, limit: int = 8) -> str:
    """Find stored facts matching `query`. Backs the recall_memory tool.

    An empty query is treated as "show me everything you know", capped - the
    model asks that when the user says "what do you remember about me?"."""
    memory = load_memory()
    words = [w for w in _recall_words(query or "") if w not in _RECALL_STOP_WORDS]
    if query and query.strip() and not words:
        return "Please name the person, preference or topic you want me to recall."

    rows: list[tuple[int, str, str, str]] = []
    for cat, items in memory.items():
        if not isinstance(items, dict):
            continue                     # skip 'sessions', which is a list
        for key, entry in items.items():
            val = _entry_value(entry)
            if not val:
                continue
            s = _score(words, cat, key, val) if words else 1
            if s > 0:
                rows.append((s, cat, key, val))

    if not rows:
        return (f"Nothing stored about '{query}'." if query
                else "I have not stored anything about this person yet.")

    rows.sort(key=lambda r: (-r[0], r[2]))
    lines = [f"{cat}/{_pretty(key)}: {val}" for _s, cat, key, val in rows[:max(1, limit)]]
    head  = (f"Stored facts matching '{query}':" if query
             else "Everything currently stored:")
    more  = (f"\n(+{len(rows) - len(lines)} more — search with a narrower keyword)"
             if len(rows) > len(lines) else "")
    return head + "\n" + "\n".join(lines) + more


def all_entries_for_ui() -> list[dict]:
    """Flat list for the memory panel: what JARVIS knows, and when it learned it.
    Sorted newest first so the panel opens on what changed most recently."""
    memory = load_memory()
    rows = []
    for cat, items in memory.items():
        if not isinstance(items, dict):
            continue
        for key, entry in items.items():
            val = _entry_value(entry)
            if not val:
                continue
            rows.append({
                "category": cat,
                "key":      key,
                "value":    val,
                "updated":  (entry.get("updated", "") if isinstance(entry, dict) else ""),
            })
    rows.sort(key=lambda r: (r["updated"] or "0000-00-00"), reverse=True)
    return rows

_SECRET_MEM_RE = re.compile(r"(AQ\.[0-9A-Za-z._-]{20,}|sk-[A-Za-z0-9_-]{16,}|AIza[0-9A-Za-z_-]{20,}|github_pat_[A-Za-z0-9_]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|nvapi-[A-Za-z0-9_-]{16,}|hf_[A-Za-z0-9]{16,}|vcp_[A-Za-z0-9]{16,}|gsk_[A-Za-z0-9]{16,})")


def remember(key: str, value: str, category: str = "notes") -> str:
    if _SECRET_MEM_RE.search(str(value or "")):
        return "Refused: secrets and API keys are never stored in AI memory."
    valid = {"identity", "preferences", "projects", "relationships", "wishes", "notes"}
    if category not in valid:
        category = "notes"
    update_memory({category: {key: {"value": value}}})
    return f"Remembered: {category}/{key} = {value}"


def deduplicate_memory() -> dict[str, int]:
    """Remove duplicate normalized keys/values inside each memory category, keeping newest."""
    with _transaction():
        memory = _read_locked()
        removed = 0
        for cat in ("identity", "preferences", "projects", "relationships", "wishes", "notes"):
            items = memory.get(cat)
            if not isinstance(items, dict):
                continue
            seen_vals: dict[str, tuple[str, str]] = {}
            to_delete: list[str] = []
            for key, entry in list(items.items()):
                value = _entry_value(entry)
                if not value.strip():
                    to_delete.append(key)
                    continue
                norm_val = re.sub(r"\s+", " ", value.strip().lower())
                upd = str((entry.get("updated") if isinstance(entry, dict) else None) or "0000-00-00")
                if norm_val in seen_vals:
                    prev_key, prev_upd = seen_vals[norm_val]
                    if upd > prev_upd:
                        to_delete.append(prev_key)
                        seen_vals[norm_val] = (key, upd)
                    else:
                        to_delete.append(key)
                else:
                    seen_vals[norm_val] = (key, upd)
            for k in to_delete:
                if k in items:
                    del items[k]
                    removed += 1
        if removed:
            _commit_trimmed_locked(memory)
        return {"removed_duplicates": removed}


def export_memory(dest_path: str | Path | None = None, *, plaintext: bool = False) -> str:
    """Protected export by default; explicitly requested plaintext is not encrypted."""
    with _transaction():
        memory = _read_locked()
        out = Path(dest_path) if dest_path else (BASE_DIR / "exports" / f"ayat_memory_{datetime.now().strftime('%Y%m%d_%H%M%S')}.ayatmem.json")
        for reserved in (MEMORY_PATH, _lock_path(MEMORY_PATH)):
            if out.resolve() == reserved.resolve() or (out.exists() and reserved.exists() and os.path.samefile(out, reserved)):
                raise ValueError("Export destination must not be the live store or transaction lock.")
        raw = json.dumps(memory, indent=2, ensure_ascii=False).encode("utf-8") if plaintext else _encode_memory(memory)
        _atomic_bytes(out, raw)
        return str(out)


def forget(key: str, category: str = "notes") -> str:
    with _transaction():
        memory = _read_locked()
        cat    = memory.get(category, {})
        if isinstance(cat, dict) and key in cat:
            del cat[key]
            memory[category] = cat
            _commit_trimmed_locked(memory)
            return f"Forgotten: {category}/{key}"
        return f"Not found: {category}/{key}"


forget_memory = forget


# ── Session memory ─────────────────────────────────────────────────────────────

_SESSION_MAX = 3   # safety cap — in practice 0-1 entries after pop


def save_session_summary(summary: str, language: str = "") -> None:
    """Append a 1-2 sentence session summary to long_term.json['sessions']."""
    summary = (summary or "").strip()
    if not summary:
        return
    with _transaction():
        memory = _read_locked()
        sessions = memory.get("sessions", [])
        entry: dict = {
            "date": datetime.now().strftime("%Y-%m-%d"),
            "summary": summary[:280],
        }
        if language:
            entry["language"] = language
        sessions.append(entry)
        memory["sessions"] = sessions[-_SESSION_MAX:]
        _write_locked(memory)
    _memory_log(f"[Memory] Session saved ({entry['date']}).")


def pop_last_session() -> dict | None:
    """
    Return AND remove the most recent session entry.
    Calling this consumes the entry so it is never repeated in future briefings.
    """
    with _transaction():
        memory = _read_locked()
        sessions = memory.get("sessions", [])
        if not sessions:
            return None
        entry = sessions.pop()
        memory["sessions"] = sessions
        _write_locked(memory)
        return entry
