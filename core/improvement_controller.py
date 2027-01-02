"""
core/improvement_controller.py — Lightweight Always-On Improvement Controller
and Evidence-Based Quality Scorecard for AYAT.

Coordinates scheduled health checks, diagnostics, security audits, and
open-source discovery using existing AYAT modules without spawning duplicate
heavy processes. Enforces single-instance locking, CPU/RAM resource guards,
retry backoff, and emergency stop permissions.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

import psutil

from core.security_hub import audit_event, is_emergency_stopped

from core.paths import data_dir

BASE_DIR = data_dir()
IMP_DIR = BASE_DIR / ".improvement"
STATE_FILE = IMP_DIR / "STATE.json"
REQ_FILE = IMP_DIR / "REQUIREMENTS.json"
CONFIG_FILE = BASE_DIR / "config" / "improvement_controller.json"

DEFAULT_SCHEDULE: dict[str, Any] = {
    "enabled": True,
    "health_check_min": 15,
    "diagnostics_hours": 6,
    "security_audit_hours": 24,
    "oss_research_days": 7,
    "architecture_audit_days": 30,
    "max_cpu_pct": 80.0,
    "max_ram_pct": 90.0,
}


def get_controller_config() -> dict[str, Any]:
    if CONFIG_FILE.exists():
        try:
            data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                cfg = dict(DEFAULT_SCHEDULE)
                for key, default in DEFAULT_SCHEDULE.items():
                    value = data.get(key)
                    if type(default) is bool:
                        if type(value) is bool:
                            cfg[key] = value
                    elif isinstance(value, (int, float)) and not isinstance(value, bool) and 0 < value <= (100 if key.endswith("_pct") else 10000):
                        cfg[key] = value
                return cfg
        except Exception:
            pass
    return dict(DEFAULT_SCHEDULE)


def save_controller_config(updates: dict[str, Any]) -> dict[str, Any]:
    cfg = {**get_controller_config(), **updates}
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    from core.settings_service import _atomic_write_json
    _atomic_write_json(CONFIG_FILE, cfg)
    return cfg


def compute_scorecard() -> dict[str, Any]:
    """Compute an honest, evidence-based 0-100 Quality Scorecard from real state."""
    from core.security_hub import verify_brain_integrity
    from core.system_diagnostics import _check_ports, _check_sqlite_dbs

    brain_ok = bool(verify_brain_integrity().get("ok", False))
    exe_exists = (BASE_DIR / "dist" / "AYAT" / "AYAT.exe").exists()
    aster_cfg = (BASE_DIR / "config" / "asterisk" / "pjsip.conf").exists()
    dbs = _check_sqlite_dbs()
    db_ok = bool(dbs) and all(v.lower() == "ok" for v in dbs.values())
    ports = _check_ports()
    ports_up = sum(1 for v in ports.values() if v)
    ram_pct = psutil.virtual_memory().percent

    reqs = []
    if REQ_FILE.exists():
        try:
            reqs = json.loads(REQ_FILE.read_text(encoding="utf-8")).get("requirements", [])
        except Exception:
            reqs = []
    passed_reqs = sum(1 for r in reqs if r.get("status") == "PASS")
    blocked_reqs = [r["id"] for r in reqs if r.get("status") == "BLOCKED"]
    total_reqs = max(1, len(reqs))

    # Only directly measured observations are scores. Port reachability does
    # not establish UX quality, voice latency, AI capability or production readiness.
    scores = {key: None for key in (
        "functional_completeness", "architecture_quality", "backend_reliability",
        "frontend_quality", "voice_responsiveness", "ai_capabilities", "tool_and_mcp",
        "security_and_privacy", "resource_efficiency", "startup_performance", "stability",
        "error_recovery", "maintainability", "production_readiness")}
    scores["functional_completeness"] = round(100 * passed_reqs / total_reqs) if reqs else None
    return {
        "overall_score": scores["functional_completeness"],
        "score_basis": "Recorded requirement coverage only; not a live quality score",
        "categories": scores,
        "passed_requirements": passed_reqs,
        "total_requirements": len(reqs),
        "blocked_requirements": blocked_reqs,
        "exe_ready": exe_exists,
        "brain_integrity_ok": brain_ok,
        "observations": {"sqlite_integrity": dbs, "sqlite_ok": db_ok,
                         "ports": ports, "ports_reachable": ports_up,
                         "system_ram_pct": ram_pct, "asterisk_config_exists": aster_cfg},
    }



class ImprovementController:
    """Single-instance, resource-guarded background improvement loop controller."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._running = False
        self._paused = False
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._last_runs: dict[str, float] = {}
        self._retry_failures = 0
        self._job_lock = threading.Lock()
        self._job_results: dict[str, dict[str, Any]] = {
            "oss_research": {"status": "BLOCKED", "reason": "No verified research job registered"},
            "architecture_audit": {"status": "BLOCKED", "reason": "No verified architecture audit job registered"},
        }
        self._last_attempts: dict[str, float] = {}
        self._scorecard_cache: dict[str, Any] = {}

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "running": self._running,
                "paused": self._paused,
                "retry_failures": self._retry_failures,
                "last_runs": dict(self._last_runs),
                "jobs": {name: dict(value) for name, value in self._job_results.items()},
                "schedule": get_controller_config(),
                "scorecard": dict(self._scorecard_cache) if self._scorecard_cache else {
                    "overall_score": None, "score_basis": "Scheduled diagnostics not yet run",
                    "categories": {}, "passed_requirements": 0, "total_requirements": 0,
                    "blocked_requirements": [], "exe_ready": None, "brain_integrity_ok": None,
                    "observations": {},
                },
            }

    def start(self) -> dict[str, Any]:
        with self._lock:
            if is_emergency_stopped():
                return {"ok": False, "error": "Emergency stop active"}
            if self._thread is not None and self._thread.is_alive():
                if self._stop_event.is_set():
                    return {"ok": False, "error": "Previous worker is still stopping"}
                return {"ok": True, "already_running": True, "paused": self._paused}
            self._stop_event.clear()
            self._paused = False
            self._running = True
            self._thread = threading.Thread(
                target=self._loop, name="ayat-improvement-ctrl", daemon=True
            )
            self._thread.start()
            audit_event("improvement_controller_started", {})
            return {"ok": True, "running": True}

    def pause(self) -> dict[str, Any]:
        with self._lock:
            self._paused = True
            audit_event("improvement_controller_paused", {})
            return {"ok": True, "paused": True}

    def resume(self) -> dict[str, Any]:
        with self._lock:
            if is_emergency_stopped():
                return {"ok": False, "error": "Emergency stop active"}
            if not self._running or self._stop_event.is_set():
                return {"ok": False, "error": "Monitor is stopped; start it first"}
            self._paused = False
            audit_event("improvement_controller_resumed", {})
            return {"ok": True, "paused": False}

    def stop(self) -> dict[str, Any]:
        with self._lock:
            self._running = False
            self._stop_event.set()
            audit_event("improvement_controller_stopped", {})
            return {"ok": True, "running": False}

    def emergency_stop(self) -> dict[str, Any]:
        res = self.stop()
        res["emergency"] = True
        audit_event("improvement_controller_emergency_stop", {})
        return res

    def _under_high_load(self, cfg: dict[str, Any]) -> bool:
        try:
            cpu = psutil.cpu_percent(interval=0.05)
            ram = psutil.virtual_memory().percent
            return cpu > float(cfg.get("max_cpu_pct", 80.0)) or ram > float(cfg.get("max_ram_pct", 90.0))
        except Exception:
            return True

    def run_health_check_now(self) -> dict[str, Any]:
        """Run a manual check without overlapping a scheduled job."""
        if not self._job_lock.acquire(blocking=False):
            return {"ok": False, "skipped": True, "reason": "Improvement job already running"}
        try:
            result = self._check_health()
            if not result.get("skipped"):
                self._last_attempts["health_check"] = time.monotonic()
                self._record_job("health_check", result)
            return result
        finally:
            self._job_lock.release()

    def _check_health(self) -> dict[str, Any]:
        """Run a lightweight non-destructive health & integrity check."""
        cfg = get_controller_config()
        if is_emergency_stopped():
            return {"ok": False, "skipped": True, "reason": "Emergency stop active"}
        if self._under_high_load(cfg):
            return {"ok": False, "skipped": True, "reason": "High system CPU/RAM load"}
        try:
            from core.security_hub import verify_brain_integrity
            from core.system_diagnostics import measure_process_tree, audio_devices_summary
            resources = measure_process_tree()
            brain = verify_brain_integrity()
            audio = audio_devices_summary()
            return {"ok": bool(brain.get("ok")) and bool(audio.get("ok")),
                    "brain_ok": brain.get("ok"), "audio": audio, "resources": resources}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def _run_diagnostics(self) -> dict[str, Any]:
        from core.system_diagnostics import run_system_doctor
        result = run_system_doctor()
        scorecard = compute_scorecard()
        with self._lock:
            self._scorecard_cache = scorecard
        return {"ok": result.get("status") == "PASS", "diagnostics": result}

    def _run_security_audit(self) -> dict[str, Any]:
        from core.security_hub import verify_brain_integrity
        integrity = verify_brain_integrity()
        return {"ok": bool(integrity.get("ok")), "partial": True,
                "scope": "brain integrity only; no dependency or penetration audit",
                "integrity": integrity}

    def _record_job(self, name: str, result: dict[str, Any]) -> None:
        status = "PARTIAL" if result.get("partial") and result.get("ok") else (
            "PASS" if result.get("ok") else "WARNING" if not result.get("error") else "FAIL")
        with self._lock:
            self._job_results[name] = {"status": status, "result": result}
            self._last_runs[name] = time.time()
            self._retry_failures = 0 if result.get("ok") else self._retry_failures + 1
        audit_event("improvement_job_finished", {"job": name, "result": status})

    def _dispatch_due(self, cfg: dict[str, Any]) -> None:
        """Run at most one job per tick; unavailable jobs remain visibly blocked."""
        if self._stop_event.is_set() or self._paused or is_emergency_stopped():
            return
        if not cfg.get("enabled", True) or self._under_high_load(cfg):
            return
        jobs = (
            ("health_check", "health_check_min", 60, self._check_health),
            ("diagnostics", "diagnostics_hours", 3600, self._run_diagnostics),
            ("security_audit", "security_audit_hours", 3600, self._run_security_audit),
        )
        if not self._job_lock.acquire(blocking=False):
            return
        try:
            for name, key, unit, callback in jobs:
                if self._stop_event.is_set() or self._paused or is_emergency_stopped():
                    return
                now = time.monotonic()
                previous = self._last_attempts.get(name)
                if previous is not None and now - previous < max(60, float(cfg[key]) * unit):
                    continue
                self._last_attempts[name] = now
                try:
                    result = callback()
                except Exception as exc:
                    result = {"ok": False, "error": str(exc)}
                if result.get("skipped"):
                    self._last_attempts.pop(name, None)
                    return
                self._record_job(name, result)
                break
        finally:
            self._job_lock.release()

    def _loop(self) -> None:
        try:
            while not self._stop_event.is_set():
                self._dispatch_due(get_controller_config())
                backoff = min(300, 30 * (2 ** min(self._retry_failures, 3))) if self._retry_failures else 30
                self._stop_event.wait(timeout=backoff)
        finally:
            with self._lock:
                self._running = False


IMPROVEMENT_CONTROLLER = ImprovementController()
