"""Bounded, owner-requested weather observations for the native radar view."""
from __future__ import annotations

from dataclasses import dataclass
import json
import math
import re
import threading
import time
from urllib.parse import urlencode

import httpx

METADATA = "https://api.rainviewer.com/public/weather-maps.json"
TILES = "https://tilecache.rainviewer.com"
NASA = "https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/BlueMarble_ShadedRelief/default/GoogleMapsCompatible_Level8"
WEATHER = "https://api.open-meteo.com/v1/forecast"
_PATH = re.compile(r"/v2/radar/[A-Za-z0-9_-]{1,64}\Z")
_limit = threading.BoundedSemaphore(1)


@dataclass(frozen=True)
class Area:
    lat: float
    lon: float
    zoom: int
    x: int
    y: int
    marker_x: float
    marker_y: float


@dataclass(frozen=True)
class Frame:
    time: int
    path: str


@dataclass(frozen=True)
class RadarSnapshot:
    area: Area
    frames: tuple[Frame, ...]
    selected: Frame | None
    base: bytes
    radar: bytes
    coverage: bytes
    weather: dict
    failures: tuple[str, ...]
    retrieved_at: int


def permitted() -> bool:
    from core.security_hub import is_permitted, tool_execution_blocked
    try:
        return not tool_execution_blocked() and is_permitted("location_monitoring_enabled")
    except Exception:
        return False


def area_for(lat: float, lon: float, zoom: int) -> Area:
    lat, lon = float(lat), float(lon)
    if not (math.isfinite(lat) and math.isfinite(lon) and -85 <= lat <= 85 and -180 <= lon <= 180):
        raise ValueError("Latitude must be ±85 and longitude ±180")
    if type(zoom) is not int or not 3 <= zoom <= 7:
        raise ValueError("Zoom must be 3–7")
    n = 2 ** zoom
    x = ((lon + 180) / 360 * n) % n
    y = min(n - 1e-9, max(0., (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n))
    return Area(lat, lon, zoom, int(x), int(y), x % 1, y % 1)


def observations(data: dict, now: int) -> tuple[Frame, ...]:
    if not isinstance(data, dict) or data.get("host") != TILES:
        return ()
    radar = data.get("radar")
    past = radar.get("past") if isinstance(radar, dict) else None
    if not isinstance(past, list):
        return ()
    found = {}
    for item in past[:500]:
        if not isinstance(item, dict):
            continue
        stamp, path = item.get("time"), item.get("path")
        if (type(stamp) is int and now - 10800 <= stamp <= now + 60
                and isinstance(path, str) and _PATH.fullmatch(path)):
            found[stamp] = Frame(stamp, path)
    return tuple(found[key] for key in sorted(found)[-13:])


def _weather_values(payload: dict) -> dict:
    if not isinstance(payload, dict):
        return {}
    current = payload.get("current")
    daily = payload.get("daily")
    current = current if isinstance(current, dict) else {}
    daily = daily if isinstance(daily, dict) else {}
    values = {}
    for name in ("temperature_2m", "relative_humidity_2m", "apparent_temperature",
                 "wind_speed_10m", "weather_code", "precipitation", "wind_direction_10m",
                 "wind_gusts_10m", "surface_pressure", "cloud_cover"):
        value = current.get(name)
        if type(value) in (int, float) and math.isfinite(value):
            values[name] = value
    for name in ("temperature_2m_max", "temperature_2m_min", "precipitation_probability_max"):
        series = daily.get(name)
        value = series[0] if isinstance(series, list) and series else None
        if type(value) in (int, float) and math.isfinite(value):
            values[name] = value
    stamp = current.get("time")
    if isinstance(stamp, str) and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d", stamp):
        values["time_utc"] = stamp
    return values


def fetch_snapshot(area: Area, cancelled: threading.Event, selected_time: int | None = None,
                   *, clock=time.time, client_factory=httpx.Client) -> RadarSnapshot:
    """One transaction, fixed HTTPS providers, no redirects, no background polling."""
    if not _limit.acquire(blocking=False):
        raise RuntimeError("Radar request already running")
    try:
        deadline = time.monotonic() + 30
        def check():
            if cancelled.is_set() or not permitted():
                raise PermissionError("Radar permission revoked")
            if time.monotonic() >= deadline:
                raise TimeoutError("Radar request expired")
        check()
        now = int(clock())
        failures = []
        with client_factory(timeout=httpx.Timeout(5.0), follow_redirects=False) as client:
            def body(url, limit):
                check()
                with client.stream("GET", url, headers={"User-Agent": "AYAT-NativeRadar/1.0"}) as response:
                    response.raise_for_status()
                    parts = bytearray()
                    for chunk in response.iter_bytes():
                        check()
                        if len(parts) + len(chunk) > limit:
                            raise ValueError("Response exceeds limit")
                        parts.extend(chunk)
                check()
                return bytes(parts)
            def get(label, url, limit, decode=None, fallback=b""):
                try:
                    value = body(url, limit)
                    return decode(value) if decode else value
                except PermissionError:
                    raise
                except Exception:
                    failures.append(label)
                    return fallback
            frames = get("Radar metadata", METADATA, 128*1024,
                         lambda b: observations(json.loads(b), now), ())
            chosen = (next((f for f in frames if f.time == selected_time), None)
                      if selected_time is not None else (frames[-1] if frames else None))
            if not chosen and "Radar metadata" not in failures:
                failures.append("Selected observation unavailable")
            z, x, y = area.zoom, area.x, area.y
            base = get("Satellite", f"{NASA}/{z}/{y}/{x}.jpg", 512*1024)
            radar = get("Radar tile", f"{TILES}{chosen.path}/256/{z}/{x}/{y}/2/1_1.png", 512*1024) if chosen else b""
            coverage = get("Coverage mask", f"{TILES}/v2/coverage/0/256/{z}/{x}/{y}/0/0_0.png", 512*1024) if chosen else b""
            query = urlencode({
                "latitude": f"{area.lat:.5f}", "longitude": f"{area.lon:.5f}", "timezone": "UTC",
                "current": "temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m,precipitation,wind_direction_10m,wind_gusts_10m,surface_pressure,cloud_cover",
                "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                "forecast_days": 1,
            })
            weather = get("Weather", WEATHER+"?"+query, 128*1024,
                          lambda b: _weather_values(json.loads(b)), {})
            check()
        return RadarSnapshot(area, frames, chosen, base, radar, coverage, weather,
                             tuple(failures), int(clock()))
    finally:
        _limit.release()
