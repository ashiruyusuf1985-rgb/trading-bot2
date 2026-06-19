"""
Process-wide singleton describing the live connection/safety state of the
system. Every router and background loop consults this before doing
anything that requires broker data or that could place/manage an order.
"""
import threading
from datetime import datetime, timezone


class BrokerState:
    def __init__(self):
        self._lock = threading.Lock()
        self.connected: bool = False
        self.last_connected_at = None
        self.last_disconnected_at = None
        self.last_error: str | None = None

        self.news_ok: bool = False
        self.news_last_fetch = None
        self.news_state: str = "STALE"  # OK / LOCKED / STALE

        self.session_label: str = "OUTSIDE"
        self.rollover_blackout: bool = False

        self.account = {}
        self.positions = []

    def set_connected(self, value: bool, error: str | None = None):
        with self._lock:
            was = self.connected
            self.connected = value
            self.last_error = error
            now = datetime.now(timezone.utc)
            if value and not was:
                self.last_connected_at = now
            if not value and was:
                self.last_disconnected_at = now

    def trading_allowed(self) -> tuple[bool, str]:
        """Aggregate hard-safety gate used before ANY entry decision."""
        if not self.connected:
            return False, "Waiting for Broker Connection"
        if not self.news_ok:
            return False, f"News filter blocking entries ({self.news_state})"
        if self.rollover_blackout:
            return False, "Rollover blackout window"
        return True, "OK"


broker_state = BrokerState()
