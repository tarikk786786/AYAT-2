"""
tools/ayat_doctor.py — Unified Continuous Quality Gate for AYAT.

All modes are wired to real checks in the repository.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import json
import math
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import psutil

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))


def _run_cmd(args: list[str]) -> tuple[int, str]:
    proc = subprocess.run(args, cwd=str(BASE_DIR), capture_output=True, text=True, encoding="utf-8", errors="replace")
    return proc.returncode, (proc.stdout + "\n" + proc.stderr).strip()


def mode_quick() -> dict:
    t0 = time.perf_counter()
    from core.system_diagnostics import run_system_doctor

    doc = run_system_doctor()
    rc, ruff_out = _run_cmd([sys.executable, "-m", "ruff", "check", "core", "providers", "memory", "gui", "main.py", "--select", "F821,PLW0127"])
    return {
        "mode": "quick",
        "ok": doc.get("status") == "PASS" and rc == 0,
        "doctor_status": doc.get("status"),
        "ruff_ok": rc == 0,
        "ruff_output": ruff_out[:300],
        "duration_s": round(time.perf_counter() - t0, 2),
    }


def mode_full() -> dict:
    t0 = time.perf_counter()
    rc1, out1 = _run_cmd([sys.executable, "-m", "pytest", "tests", "-q"])
    rc2, out2 = _run_cmd([sys.executable, "tools/test_ayat_upgrade.py"])
    rc3, out3 = _run_cmd([sys.executable, "tools/test_priority_requirements.py"])
    rc4, out4 = _run_cmd([sys.executable, "-m", "ruff", "check", "core", "providers", "memory", "gui", "main.py", "--select", "F821,PLW0127,B006,E711,E712"])
    ok = (rc1 == 0 and rc2 == 0 and rc3 == 0 and rc4 == 0)
    return {
        "mode": "full",
        "ok": ok,
        "pytest_rc": rc1,
        "upgrade_rc": rc2,
        "priority_rc": rc3,
        "ruff_rc": rc4,
        "summary": {"pytest": out1.splitlines()[-1] if out1 else "", "ruff": out4},
        "duration_s": round(time.perf_counter() - t0, 2),
    }


def mode_security() -> dict:
    t0 = time.perf_counter()
    from core.security_hub import verify_brain_integrity

    bi = verify_brain_integrity()
    rc, out = _run_cmd([sys.executable, "-m", "ruff", "check", "core", "providers", "main.py", "--select", "S105,S106"])
    return {
        "mode": "security",
        "ok": bool(bi.get("ok")) and rc == 0,
        "brain_integrity": bi.get("ok"),
        "hardcoded_secrets_check": rc == 0,
        "duration_s": round(time.perf_counter() - t0, 2),
    }


def _db_integrity(path: Path) -> tuple[bool | None, str]:
    """Check actual persisted SQLite data read-only; an absent DB is not a pass."""
    if not path.is_file():
        return None, "NOT INITIALIZED"
    try:
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5.0)) as con:
            rows = con.execute("PRAGMA integrity_check").fetchall()
            # A healthy SQLite container without the expected application table
            # is not evidence of a working awareness database.
            schema = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='awareness_items'").fetchone()
        return (rows == [("ok",)] and bool(schema)), "CHECKED"
    except (OSError, sqlite3.Error):
        return False, "UNREADABLE"


def mode_integration() -> dict:
    """Offline diagnostic only: no auto-registration, approvals or network calls."""
    t0 = time.perf_counter()
    from core.mcp_registry import sdk_available
    from core.nearby_alerts import AWARENESS_DB
    from memory.config_manager import load_api_keys

    db_ok, db_status = _db_integrity(AWARENESS_DB)
    cfg = load_api_keys()
    configured = bool(str(cfg.get("activepieces_url") or "").strip()
                      or str(cfg.get("activepieces_mcp_url") or "").strip())
    sdk = sdk_available()
    return {
        "mode": "integration",
        "ok": False,  # No live handshake or actual tool round-trip in this diagnostic.
        "status": "FAIL" if db_ok is False or not sdk else "PARTIAL",
        "awareness_db_integrity": db_ok,
        "awareness_db_status": db_status,
        "mcp_sdk": sdk,
        "activepieces_state": "NOT TESTED (CONFIGURED)" if configured else "NOT CONFIGURED",
        "live_tool_execution_tested": False,
        "duration_s": round(time.perf_counter() - t0, 2),
    }


def mode_perf() -> dict:
    t0 = time.perf_counter()
    proc = psutil.Process(os.getpid())
    exe = BASE_DIR / "dist" / "AYAT" / "AYAT.exe"
    return {
        "mode": "perf",
        "ok": False,
        "status": "MEASURED_NOT_ACCEPTED",
        "scope": "doctor process only; not the AYAT runtime or installed Windows benchmark",
        "ram_mb": round(proc.memory_info().rss / (1024 * 1024), 2),
        "cpu_pct": proc.cpu_percent(interval=0.1),
        "exe_exists": exe.is_file(),
        "exe_mb": round(exe.stat().st_size / (1024 * 1024), 2) if exe.is_file() else 0.0,
        "duration_s": round(time.perf_counter() - t0, 2),
    }


def mode_voice() -> dict:
    t0 = time.perf_counter()
    from core import audio_devices
    from providers.tts_kokoro import KokoroAyatTTS

    ins = audio_devices.list_devices("input")
    outs = audio_devices.list_devices("output")
    k_ok, k_msg = KokoroAyatTTS({"voice": "hf_alpha"}).probe()
    return {
        "mode": "voice",
        "ok": False,
        "status": "PARTIAL" if ins and outs and k_ok else "BLOCKED",
        "input_devices": len(ins),
        "output_devices": len(outs),
        "tts_dependency_detected": k_ok,
        "tts_probe_detail": k_msg,
        "audio_flow_tested": False,
        "synthesis_tested": False,
        "duration_s": round(time.perf_counter() - t0, 2),
    }


def mode_windows() -> dict:
    t0 = time.perf_counter()
    exe = BASE_DIR / "dist" / "AYAT" / "AYAT.exe"
    lnk = Path(os.path.expanduser("~")) / "Desktop" / "AYAT.lnk"
    integrity = None
    error = None
    if exe.is_file():
        from tools.candidate_acceptance import inspect_candidate
        try:
            integrity = inspect_candidate(exe, BASE_DIR / "config/brain_hashes.json")["ok"]
        except (OSError, ValueError, KeyError, RuntimeError):
            integrity, error = False, "Candidate static verification failed"
    return {
        "mode": "windows",
        "ok": False,
        "status": "FAIL" if integrity is False else ("PARTIAL" if integrity else "BLOCKED"),
        "exe_path": str(exe),
        "exe_exists": exe.is_file(),
        "static_candidate_integrity": integrity,
        "desktop_shortcut_exists": lnk.is_file(),
        "launch_tested": False,
        "error": error,
        "duration_s": round(time.perf_counter() - t0, 2),
    }


def mode_stability(duration_s: int = 10) -> dict:
    from core.nearby_alerts import AWARENESS_DB
    if not math.isfinite(duration_s) or duration_s <= 0:
        return {"mode": "stability", "ok": False, "status": "FAIL",
                "error": "Duration must be positive", "iterations": 0}
    t0 = time.perf_counter()
    proc = psutil.Process(os.getpid())
    ram_start = proc.memory_info().rss / (1024 * 1024)
    iterations = 0
    db_ok, db_status = _db_integrity(AWARENESS_DB)
    # Use direct read-only SQL rather than the tolerant UI cache accessor,
    # which intentionally returns an empty list on a database error.
    if db_ok:
        try:
            with closing(sqlite3.connect(AWARENESS_DB.resolve().as_uri() + "?mode=ro", uri=True,
                                         timeout=5.0)) as con:
                while time.perf_counter() - t0 < duration_s:
                    con.execute("SELECT hash_id, region_key, published_at FROM awareness_items LIMIT 5").fetchall()
                    iterations += 1
                    time.sleep(0.25)
        except (OSError, sqlite3.Error):
            db_ok, db_status = False, "READ FAILED"
    ram_end = proc.memory_info().rss / (1024 * 1024)
    return {
        "mode": "stability",
        "ok": bool(db_ok and iterations),
        "status": "PASS" if db_ok and iterations else ("BLOCKED" if db_ok is None else "FAIL"),
        "scope": "read-only awareness SQLite soak, not full assistant endurance or leak certification",
        "awareness_db_status": db_status,
        "duration_s": round(time.perf_counter() - t0, 2),
        "iterations": iterations,
        "ram_start_mb": round(ram_start, 2),
        "ram_end_mb": round(ram_end, 2),
        "ram_delta_mb": round(ram_end - ram_start, 2),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="AYAT Unified Quality Gate")
    ap.add_argument("--mode", default="quick", choices=["quick", "full", "integration", "security", "perf", "voice", "windows", "stability"])
    ap.add_argument("--duration", type=int, default=10, help="Stability test duration in seconds")
    args = ap.parse_args()

    dispatch = {
        "quick": mode_quick,
        "full": mode_full,
        "integration": mode_integration,
        "security": mode_security,
        "perf": mode_perf,
        "voice": mode_voice,
        "windows": mode_windows,
        "stability": lambda: mode_stability(args.duration),
    }
    res = dispatch[args.mode]()
    print(json.dumps(res, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
