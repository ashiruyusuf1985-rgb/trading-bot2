"""
WebSocket connection manager. A single /ws endpoint multiplexes all channels
(broker_status, tick, spread_stats, account, positions, trade_opened,
trade_update, trade_closed) via a {"channel": ..., "data": ...} envelope.
"""
from __future__ import annotations
import json
import logging
from fastapi import WebSocket

logger = logging.getLogger("ws_manager")


class ConnectionManager:
    def __init__(self):
        self.active: list[WebSocket] = []

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.active.append(ws)

    def disconnect(self, ws: WebSocket):
        if ws in self.active:
            self.active.remove(ws)

    async def broadcast(self, channel: str, data: dict):
        if not self.active:
            return
        payload = json.dumps({"channel": channel, "data": data}, default=str)
        stale = []
        for ws in self.active:
            try:
                await ws.send_text(payload)
            except Exception:  # noqa: BLE001
                stale.append(ws)
        for ws in stale:
            self.disconnect(ws)


manager = ConnectionManager()
