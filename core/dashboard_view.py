"""Presentation-only helpers for the native dashboard.

Pure functions: no Qt, API calls, permission mutations or background work.
"""
from __future__ import annotations

import math
from functools import lru_cache


def finite_number(value):
    """Reject booleans, infinities, and oversized persisted integers."""
    try:
        return float(value) if type(value) in (int, float) and math.isfinite(value) else None
    except OverflowError:
        return None


def system_summary(snapshot, now):
    """Use one coherent sampled snapshot; zero is a valid measured value."""
    stamp = finite_number(snapshot.get("sample_at"))
    now = finite_number(now)
    if stamp is None or now is None or stamp > now:
        return "System telemetry awaiting sample"
    if now - stamp > 8:
        return "System telemetry stale · open diagnostics"

    def pct(key):
        v = finite_number(snapshot.get(key))
        return f"{v:.0f}%" if v is not None and 0 <= v <= 100 else "N/A"

    rss = finite_number(snapshot.get("ayat_rss_mib"))
    return (f"CPU {pct('cpu')}  ·  RAM {pct('mem')}  ·  GPU {pct('gpu')}  ·  "
            f"Disk {pct('disk')}" + (f"  ·  AYAT {rss:.0f} MiB" if rss is not None and rss >= 0 else ""))


def permission_summary(permissions):
    """A grant is permission only, never evidence of a running device."""
    if permissions.get("emergency_stop_active") is True:
        return "Emergency stop active · review Security"
    if permissions.get("emergency_stop_active") is not False:
        return "Permission state unavailable"

    def label(key, name):
        value = permissions.get(key)
        return f"{name} {'allowed' if value is True else 'blocked' if value is False else 'unknown'}"

    return "  ·  ".join(label(key, name) for key, name in (
        ("camera_enabled", "Camera"), ("screen_capture_enabled", "Screen"),
        ("location_monitoring_enabled", "Location"), ("external_comms_enabled", "Messages")))


@lru_cache(maxsize=16)
def _sphere_base(count):
    points = []
    for i in range(count):
        y = 1 - 2 * (i + .5) / count
        radius = math.sqrt(max(0., 1 - y*y))
        angle = i * 2.399963229728653
        points.append((radius * math.cos(angle), y, radius * math.sin(angle)))
    return tuple(points)


def sphere_points(count, phase, amplitude):
    """Bounded 3D projection using cached immutable Fibonacci geometry."""
    count = max(12, min(320, int(count)))
    amp = max(0., min(1., float(amplitude)))
    c, s = math.cos(phase), math.sin(phase)
    points = []
    for i, (x, y, z) in enumerate(_sphere_base(count)):
        x, z = c*x + s*z, -s*x + c*z
        pulse = 1 + .12 * amp * math.sin(i * .31 + phase * 3)
        points.append((x*pulse, y*pulse, z))
    return sorted(points, key=lambda point: point[2])


def overview_columns(width: int) -> int:
    """Two compact cards only when both can have usable space."""
    return 4 if width >= 1080 else 2 if width >= 450 else 1


def companion_strip_height(height: int) -> int:
    """Scale the core on typical desktops without starving the working area."""
    return max(116, min(280, round(height * (.25 if height >= 700 else .21))))


def companion_strip_limits(width: int, height: int) -> tuple[int, int]:
    """Default and owner-resizable maximum; preserve compact workbench space."""
    minimum = companion_strip_height(height)
    # Keep useful Home cards visible without preventing owner resizing.
    if height >= 850 and width >= 1200:
        minimum = min(310, round(height * .27))
    maximum = max(minimum, min(620, round(height * .47))) if width >= 980 and height >= 700 else minimum
    return minimum, maximum
