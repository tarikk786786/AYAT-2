"""
core/resource_governor.py — Lightweight resource governor for AYAT.

Separates total/available SYSTEM RAM & CPU from AYAT process-tree RAM & CPU.
Scales from low-end Windows PCs to higher-end PCs under measured pressure.
Never terminates unrelated user applications.
"""
from __future__ import annotations

import os
import math
import threading
import time
from typing import Any

import psutil

MODES = ("ultra_low_power", "lightweight", "balanced", "performance", "auto", "normal", "low_power", "critical_memory")


_sample_lock = threading.Lock()
_previous_cpu: dict[tuple[int, float], tuple[float, float]] = {}


def _ayat_process_tree_usage() -> tuple[float, float, int]:
    """Return (ram_mb, cpu_pct, process_count) for AYAT and its child processes."""
    try:
        with _sample_lock:
            root = psutil.Process(os.getpid())
            procs = [root] + root.children(recursive=True)
            ram_bytes, cpu_sum = 0, 0.0
            now = time.monotonic()
            current = {}
            for p in procs:
                try:
                    ram_bytes += p.memory_info().rss
                    key = (p.pid, p.create_time())
                    times = p.cpu_times()
                    total = times.user + times.system
                    prior = _previous_cpu.get(key)
                    if prior and now - prior[0] >= 0.01:
                        cpu_sum += max(0.0, (total - prior[1]) / (now - prior[0]) * 100)
                    current[key] = (now, total)
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
            _previous_cpu.clear()
            _previous_cpu.update(current)
            return round(ram_bytes / (1024 * 1024), 2), round(cpu_sum, 1), len(current)
    except Exception:
        return 0.0, 0.0, 0


def get_resource_snapshot() -> dict[str, Any]:
    vm = psutil.virtual_memory()
    cpu = psutil.cpu_percent(interval=0.05)
    app_ram_mb, app_cpu_pct, proc_cnt = _ayat_process_tree_usage()
    return {
        "system_ram_total_gb": round(float(vm.total) / (1024 ** 3), 2),
        "system_ram_avail_gb": round(float(vm.available) / (1024 ** 3), 2),
        "system_ram_used_pct": round(float(vm.percent), 1),
        "system_cpu_pct": round(float(cpu), 1),
        "system_cpu_logical": psutil.cpu_count() or 0,
        "ayat_ram_mb": app_ram_mb,
        "ayat_cpu_pct": app_cpu_pct,
        "ayat_process_count": proc_cnt,
        "background_threads": threading.active_count(),
        # Backward-compatible keys
        "ram_used_pct": round(float(vm.percent), 1),
        "ram_avail_gb": round(float(vm.available) / (1024 ** 3), 2),
        "cpu_pct": round(float(cpu), 1),
    }


def _metric(snapshot: dict[str, Any], *keys: str, default: float = 0.0) -> float:
    for key in keys:
        if key in snapshot:
            try:
                if isinstance(snapshot[key], bool):
                    return default
                value = float(snapshot[key])
                if math.isfinite(value) and value >= 0:
                    return value
            except (TypeError, ValueError):
                pass
            return default
    return default


def determine_resource_mode(snapshot: dict[str, Any] | None = None) -> str:
    snap = snapshot if snapshot is not None else get_resource_snapshot()
    ram = _metric(snap, "system_ram_used_pct", "ram_used_pct", default=85.0)
    cpu = _metric(snap, "system_cpu_pct", "cpu_pct", default=60.0)
    available_keys = ("system_ram_avail_gb", "ram_avail_gb")
    # Preserve legacy snapshots without this field; explicitly invalid telemetry
    # is not evidence of spare RAM and must trigger the safest mode.
    available = _metric(snap, *available_keys, default=0.0 if any(k in snap for k in available_keys) else 100.0)
    total = _metric(snap, "system_ram_total_gb")
    if ram >= 92.0 or available < 0.5:
        return "ultra_low_power"
    if ram >= 85.0 or cpu >= 80.0 or available < 1.0 or (0 < total <= 8.5):
        return "lightweight"
    if ram >= 75.0 or cpu >= 60.0 or available < 2.0:
        return "balanced"
    return "performance"


def get_resource_policy(mode: str | None = None, *, snapshot: dict[str, Any] | None = None) -> dict[str, Any]:
    snap = snapshot if snapshot is not None else get_resource_snapshot()
    raw_mode = (mode or "auto").strip().lower()
    aliases = {"normal": "performance", "low_power": "lightweight", "critical_memory": "ultra_low_power"}
    requested = aliases.get(raw_mode, raw_mode)
    measured = determine_resource_mode(snap)
    levels = ("ultra_low_power", "lightweight", "balanced", "performance")
    # A user's preference is a ceiling, not permission to exhaust the host.
    m = measured if requested not in levels else levels[min(levels.index(requested), levels.index(measured))]
    policies = {
        "performance": {"animation_fps": 30, "awareness_interval_sec": 900, "camera_enabled": True, "max_workers": 6},
        "balanced": {"animation_fps": 20, "awareness_interval_sec": 1200, "camera_enabled": True, "max_workers": 4},
        "lightweight": {"animation_fps": 12, "awareness_interval_sec": 1800, "camera_enabled": False, "max_workers": 2},
        "ultra_low_power": {"animation_fps": 8, "awareness_interval_sec": 3600, "camera_enabled": False, "max_workers": 1},
    }
    policy = policies[m]
    if (m == "performance" and _metric(snap, "system_ram_total_gb") >= 24
            and _metric(snap, "system_cpu_logical") >= 8
            and _metric(snap, "system_cpu_pct", "cpu_pct", default=100) < 35
            and _metric(snap, "system_ram_used_pct", "ram_used_pct", default=100) < 60):
        policy["animation_fps"] = 45  # optional visual headroom, not an FPS benchmark
    return {"mode": m, "requested_mode": requested, "measured_mode": measured,
            "pressure_limited": requested in levels and m != requested, "snapshot": snap, "policy": policy}
