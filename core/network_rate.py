"""Small, independent monotonic sampler for system network telemetry."""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass
class NetworkRate:
    """Report measured MiB/s or None until two valid samples are available.

    Missing/reset counters invalidate the previous interval, not the rest of
    the system snapshot. This measures aggregate traffic, not connectivity.
    """
    previous: tuple[float, int, int] | None = None

    def update(self, counters, now: float) -> float | None:
        try:
            sent, recv = counters.bytes_sent, counters.bytes_recv
            if (type(sent) is not int or type(recv) is not int
                    or sent < 0 or recv < 0 or not math.isfinite(now)):
                raise ValueError("invalid network counters")
        except (AttributeError, TypeError, ValueError, OverflowError):
            self.previous = None
            return None
        previous = self.previous
        self.previous = (now, sent, recv)
        if previous is None:
            return None
        then, old_sent, old_recv = previous
        if now <= then or sent < old_sent or recv < old_recv:
            return None
        return ((sent - old_sent) + (recv - old_recv)) / (now - then) / (1024 ** 2)
