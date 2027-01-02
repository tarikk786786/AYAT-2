"""Offline, bounded orthographic projection of the packaged Earth mosaic.

The projection never uses device location, a network request, or live weather.
The mosaic is a static historical image; rotation is display-only.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import math

import numpy as np

SIZES = (128, 192, 256)
TEXTURE_PATH = Path(__file__).resolve().parent.parent / "gui" / "assets" / "earth-blue-marble.jpg"


@lru_cache(maxsize=1)
def texture():
    from PIL import Image
    try:
        with Image.open(TEXTURE_PATH) as image:
            if image.size != (1024, 512):
                return None
            pixels = np.array(image.convert("RGB"), dtype=np.uint8)
    except (OSError, ValueError):
        return None
    pixels.setflags(write=False)
    return pixels


def view_angles(phase, drag_lon=None, drag_lat=18.0):
    """Start over South Asia; quantize rotation to bound rendering work."""
    longitude = 82.0 + phase * 4.0 if drag_lon is None else drag_lon
    latitude = drag_lat
    if not math.isfinite(longitude) or not math.isfinite(latitude):
        longitude, latitude = 82.0, 18.0
    return (int(round(longitude / 3.0) * 3) % 360,
            int(round(max(-78.0, min(78.0, latitude)) / 3.0) * 3))


@lru_cache(maxsize=3)
def _geometry(size):
    if size not in SIZES:
        raise ValueError("Unsupported native globe resolution")
    scale = (np.arange(size, dtype=np.float32) + .5 - size / 2) / (size / 2)
    x, y = np.meshgrid(scale, -scale)
    radius_sq = x*x + y*y
    z = np.sqrt(np.maximum(0, 1 - radius_sq))
    alpha = np.clip((1 - np.sqrt(radius_sq)) * size / 2, 0, 1)
    light = .48 + .52 * np.clip(.92*z + .26*y - .22*x, 0, 1)
    for array in (x, y, z, alpha, light):
        array.setflags(write=False)
    return x, y, z, alpha, light


def render_globe(pixels, size, lon, lat, style="natural"):
    """Inverse-map each visible pixel onto equirectangular RGB source."""
    if pixels.shape != (512, 1024, 3):
        raise ValueError("Unexpected Earth texture shape")
    x, y, z, alpha, light = _geometry(size)
    tilt = math.radians(lat)
    sin_t, cos_t = math.sin(tilt), math.cos(tilt)
    theta = np.arctan2(x, z*cos_t - y*sin_t)
    phi = np.arcsin(np.clip(y*cos_t + z*sin_t, -1, 1))
    u = (np.floor((.5 + lon/360 + theta/(2*math.pi))*1024).astype(np.int32) % 1024)
    v = np.clip(np.floor((.5 - phi/math.pi)*512).astype(np.int32), 0, 511)
    out = np.zeros((size, size, 4), dtype=np.uint8)
    rgb = pixels[v, u].astype(np.float32) * light[:, :, None]
    if style in ("silver", "cyan"):
        # True image luminance + visible image edges; the graticule is derived
        # from the projected geographic coordinates, not invented telemetry.
        lum = rgb @ np.array([.2126, .7152, .0722], dtype=np.float32)
        edge = np.zeros_like(lum)
        edge[:, 1:] += np.abs(np.diff(lum, axis=1))
        edge[1:, :] += np.abs(np.diff(lum, axis=0))
        lon_deg = np.rad2deg(theta) + lon
        lat_deg = np.rad2deg(phi)
        grid_lon = np.abs((lon_deg + 15) % 30 - 15)
        grid_lat = np.abs((lat_deg + 7.5) % 15 - 7.5)
        grid = np.maximum(np.clip(1 - grid_lon / 1.4, 0, 1),
                          np.clip(1 - grid_lat / 1.1, 0, 1))
        detail = np.clip(lum * .46 + edge * .85 + grid * 44, 0, 255)
        tint = np.array([.90, .94, 1.] if style == "silver" else [.14, .88, 1.],
                        dtype=np.float32)
        rgb = detail[:, :, None] * tint
        rgb += np.array([3, 4, 6] if style == "silver" else [1, 8, 14])
    elif style != "natural":
        raise ValueError("Unsupported globe rendering style")
    out[:, :, :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    out[:, :, 3] = np.rint(alpha * 255).astype(np.uint8)
    out[alpha == 0, :3] = 0
    return out.tobytes()


@lru_cache(maxsize=6)
def globe_frame(size, longitude, latitude, style="natural"):
    pixels = texture()
    return None if pixels is None else render_globe(pixels, size, longitude, latitude, style)
