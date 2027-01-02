"""Bounded, gap-aware local hardware history from the existing sampler."""
from __future__ import annotations

from collections import deque
from core.dashboard_view import finite_number

METRICS = ("cpu", "mem", "gpu", "disk")
STALE_SECONDS = 8
RANGES = (60, 300)
MAX_POINTS = 160  # existing sampler is 2 s; five minutes plus margin


class TelemetryHistory:
    def __init__(self):
        self._rows = deque(maxlen=MAX_POINTS)
        self.now = None

    def ingest(self, snapshot, now):
        now = finite_number(now)
        if now is None:
            return False
        if self.now is not None and now < self.now:
            # Monotonic clock must not regress. Do not connect unrelated sessions.
            return False
        self.now = now
        while self._rows and now - self._rows[0][0] > RANGES[-1]:
            self._rows.popleft()
        stamp = finite_number(snapshot.get("sample_at"))
        if stamp is None or not 0 <= now - stamp <= STALE_SECONDS:
            return False
        if self._rows and stamp <= self._rows[-1][0]:
            return False
        vals = tuple(finite_number(snapshot.get(k)) for k in METRICS)
        self._rows.append((stamp, tuple(v if v is not None and 0 <= v <= 100 else None for v in vals)))
        return True

    def latest(self, metric):
        i = METRICS.index(metric)
        if not self._rows or self.now is None or self.now - self._rows[-1][0] > STALE_SECONDS:
            return None
        return self._rows[-1][1][i]

    def series(self, metric, seconds=60):
        """Segments in normalized chart coordinates; never bridge missing/stale values."""
        i = METRICS.index(metric)
        if seconds not in RANGES:
            raise ValueError("Unsupported history range")
        if self.now is None:
            return ()
        start = self.now - seconds
        out, segment = [], []
        prev = None
        for stamp, vals in self._rows:
            if stamp < start:
                continue
            value = vals[i]
            if (value is None or prev is not None and stamp - prev > STALE_SECONDS) and segment:
                out.append(tuple(segment))
                segment = []
            if value is not None:
                segment.append(((stamp - start) / seconds, value / 100))
            prev = stamp
        if segment:
            out.append(tuple(segment))
        return tuple(out)
