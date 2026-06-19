"""
Rolling 15-minute average spread tracker, sampled once per second from the
live tick stream. Hard rule: no entry if current_spread > 1.5 * avg_spread_15m,
and no entries at all until the minimum sample count (300, i.e. first 5 min)
has been reached.
"""
from __future__ import annotations
from collections import deque
from dataclasses import dataclass, field

from app.config import settings


@dataclass
class SpreadTracker:
    window_seconds: int = settings.SPREAD_WINDOW_SECONDS
    min_samples: int = settings.SPREAD_MIN_SAMPLES
    samples: deque = field(default_factory=deque)  # (timestamp, spread)

    def add_sample(self, timestamp: float, spread: float):
        self.samples.append((timestamp, spread))
        cutoff = timestamp - self.window_seconds
        while self.samples and self.samples[0][0] < cutoff:
            self.samples.popleft()

    def has_min_samples(self) -> bool:
        return len(self.samples) >= self.min_samples

    def average(self) -> float | None:
        if not self.samples:
            return None
        return sum(s for _, s in self.samples) / len(self.samples)

    def ratio(self, current_spread: float) -> float | None:
        avg = self.average()
        if avg is None or avg == 0:
            return None
        return current_spread / avg

    def sample_count(self) -> int:
        return len(self.samples)

    def stats(self, current_spread: float | None = None) -> dict:
        avg = self.average()
        ratio = self.ratio(current_spread) if (current_spread is not None and avg) else None
        return {
            "avg_15m": avg,
            "ratio": ratio,
            "sample_count": self.sample_count(),
            "ready": self.has_min_samples(),
        }


class SpreadFilterManager:
    """Holds one SpreadTracker per logical symbol."""

    def __init__(self):
        self.trackers: dict[str, SpreadTracker] = {
            sym: SpreadTracker() for sym in settings.LOGICAL_SYMBOLS
        }

    def tracker(self, symbol: str) -> SpreadTracker:
        return self.trackers[symbol]

    def passes_filter(self, symbol: str, current_spread: float) -> tuple[bool, str]:
        tracker = self.trackers[symbol]
        if not tracker.has_min_samples():
            return False, "Spread filter warming up (insufficient samples)"
        ratio = tracker.ratio(current_spread)
        if ratio is None:
            return False, "No spread average available"
        if ratio > settings.SPREAD_HARD_RATIO:
            return False, f"Spread ratio {ratio:.2f} exceeds hard limit {settings.SPREAD_HARD_RATIO}"
        return True, "OK"


spread_filter_manager = SpreadFilterManager()
