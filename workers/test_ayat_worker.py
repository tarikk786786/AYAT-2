"""Isolated Python 3.12 unit tests for AYAT Unified Rev31 worker (ayat.worker.v1)."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

WORKER = Path(__file__).resolve().parent / "ayat_worker.py"
sys.path.insert(0, str(WORKER.parent))
import ayat_worker  # noqa: E402


def _sign(key: bytes, payload: dict) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hmac.new(key, raw, hashlib.sha256).hexdigest()


class TestAyatWorkerV1(unittest.TestCase):
    def test_resource_governor_modes(self):
        self.assertEqual(ayat_worker._resource_evaluate({"freeRamMiB": 500, "totalRamMiB": 8192})["mode"], "CRITICAL_MEMORY")
        self.assertEqual(ayat_worker._resource_evaluate({"freeRamMiB": 2000, "totalRamMiB": 16384})["mode"], "LOW_POWER")
        self.assertEqual(ayat_worker._resource_evaluate({"freeRamMiB": 3200, "totalRamMiB": 16384})["mode"], "BALANCED")
        self.assertEqual(ayat_worker._resource_evaluate({"freeRamMiB": 6000, "totalRamMiB": 16384})["mode"], "NORMAL")

    def test_live_tv_url_guard(self):
        self.assertTrue(ayat_worker._validate_live_tv_url({"url": "https://iptv.example.org/stream.m3u8"})["valid"])
        for bad in ("http://example.org/a.m3u8", "https://127.0.0.1/a.m3u8", "https://10.0.0.1/a.m3u8", "https://user:pass@example.org/a.m3u8"):
            self.assertFalse(ayat_worker._validate_live_tv_url({"url": bad})["valid"], bad)

    def test_life_ranker_guards(self):
        self.assertFalse(ayat_worker._life_rank({"busy": True, "candidates": [{"kind": "meal", "priority": 90}]})["shouldSuggest"])
        self.assertFalse(ayat_worker._life_rank({"emergencyStopped": True, "candidates": [{"kind": "meal", "priority": 90}]})["shouldSuggest"])
        r = ayat_worker._life_rank({"candidates": [{"kind": "weather", "priority": 20}, {"kind": "meal", "priority": 75}]})
        self.assertTrue(r["shouldSuggest"])
        self.assertEqual(r["suggestion"]["kind"], "meal")

    def test_stdio_hmac_and_replay_rejection(self):
        key = os.urandom(32)
        env = {"AYAT_WORKER_KEY": key.hex(), "PATH": os.environ.get("PATH", ""), "SYSTEMROOT": os.environ.get("SYSTEMROOT", "")}
        p1 = {"protocol": "ayat.worker.v1", "id": "r1", "nonce": "nonce_unique_01", "op": "health", "args": {}}
        p2 = {"protocol": "ayat.worker.v1", "id": "r2", "nonce": "nonce_unique_01", "op": "health", "args": {}}  # replay
        p3 = {"protocol": "ayat.worker.v1", "id": "r3", "nonce": "nonce_unique_02", "op": "health", "args": {}}
        frames = [
            json.dumps({"payload": p1, "hmac": _sign(key, p1)}),
            json.dumps({"payload": p2, "hmac": _sign(key, p2)}),
            json.dumps({"payload": p3, "hmac": "0" * 64}),
        ]
        proc = subprocess.run(
            [sys.executable, "-B", str(WORKER)],
            input="\n".join(frames) + "\n",
            capture_output=True,
            text=True,
            env=env,
            timeout=10,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = [json.loads(x) for x in proc.stdout.strip().splitlines()]
        self.assertEqual(len(lines), 3)
        self.assertTrue(lines[0]["payload"]["ok"])
        self.assertFalse(lines[1]["payload"]["ok"])
        self.assertIn("Replay", lines[1]["payload"]["error"])
        self.assertFalse(lines[2]["payload"]["ok"])
        self.assertIn("HMAC", lines[2]["payload"]["error"])


if __name__ == "__main__":
    unittest.main()
