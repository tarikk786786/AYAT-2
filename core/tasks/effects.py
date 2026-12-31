"""Durable replay guard for task-local writes, not a general exactly-once API.

A claim is committed before a potentially mutating call runs. Only the
persisted complete conversation round permits marking that claim checkpointed.
If startup finds an unresolved claim, stop the task for owner inspection,
even when the action might not have run. Store fingerprints, not arguments
or another copy of personal tool results.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path


class EffectReplayBlocked(RuntimeError):
    pass


def signature(name, args):
    return name + json.dumps(args or {}, sort_keys=True, ensure_ascii=False)


def guarded(name, args):
    # file_processor has a mixed read/write action surface; conservatively
    # guard all calls. Research findings are append-only local effects.
    return name in ("write_file", "file_processor", "record_finding") or (
        name == "notes" and str((args or {}).get("action") or "read").lower() == "add")


def checkpoint_cache(turns):
    """Use only paired, persisted model calls/results; never guess an outcome."""
    seen = {}
    for model, tool in zip(turns, turns[1:]):
        if model.get("role") != "model" or tool.get("role") != "tool":
            continue
        calls = model.get("calls") or []
        tool_results = tool.get("results") or []
        call_counts = Counter(c.get("id") for c in calls)
        result_counts = Counter(r.get("id") for r in tool_results)
        results = {r.get("id"): r for r in tool_results}
        for call in calls:
            ident = call.get("id")
            if not ident or call_counts[ident] != 1 or result_counts[ident] != 1:
                continue
            name, args = call.get("name"), call.get("args") or {}
            result = results[ident]
            if name and guarded(name, args) and result.get("name") == name and isinstance(result.get("result"), str):
                seen[signature(name, args)] = result["result"]
    return seen


class EffectLedger:
    def __init__(self, path: Path):
        self.path = Path(path)

    def _connect(self):
        con = sqlite3.connect(self.path, timeout=5)
        try:
            con.execute("PRAGMA synchronous=FULL")
            return con
        except BaseException:
            con.close()
            raise

    def assert_clean(self):
        if not self.path.exists():
            return
        with closing(self._connect()) as con:
            if con.execute("SELECT 1 FROM effects WHERE state='pending' LIMIT 1").fetchone():
                raise EffectReplayBlocked(
                    "Uncheckpointed task effect: inspect existing task files before starting a new task. "
                    "Automatic replay blocked.")

    def claim(self, scope, name, args):
        if not guarded(name, args):
            return None
        digest = hashlib.sha256(json.dumps([scope, name, args or {}], sort_keys=True,
                                          ensure_ascii=False).encode("utf-8")).hexdigest()
        with closing(self._connect()) as con, con:
            con.execute("CREATE TABLE IF NOT EXISTS effects ("
                        "fingerprint TEXT PRIMARY KEY, state TEXT NOT NULL "
                        "CHECK(state IN ('pending', 'checkpointed')))")
            cursor = con.execute("INSERT OR IGNORE INTO effects VALUES (?, 'pending')", (digest,))
            if cursor.rowcount != 1:
                raise EffectReplayBlocked(
                    "Previously claimed task effect has no trusted cached result; automatic replay blocked.")
        return digest

    def checkpoint(self, claims):
        if not claims:
            return
        with closing(self._connect()) as con, con:
            for digest in claims:
                cursor = con.execute("UPDATE effects SET state='checkpointed' "
                                     "WHERE fingerprint=? AND state='pending'", (digest,))
                if cursor.rowcount != 1:
                    raise EffectReplayBlocked("Task effect journal mismatch; automatic replay blocked.")
