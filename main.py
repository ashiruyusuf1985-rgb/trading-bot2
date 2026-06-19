import asyncio
import logging

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import init_db
from app.websocket_manager import manager
from app.scheduler import run_all_background_tasks
from app.routers import status, broker, trading, analytics, reports

logging.basicConfig(level=getattr(logging, settings.LOG_LEVEL, logging.INFO))
logger = logging.getLogger("main")

app = FastAPI(title="Institutional MT5 Trading System", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(status.router)
app.include_router(broker.router)
app.include_router(trading.router)
app.include_router(analytics.router)
app.include_router(reports.router)

_background_task: asyncio.Task | None = None


@app.on_event("startup")
async def on_startup():
    init_db()
    global _background_task
    _background_task = asyncio.create_task(run_all_background_tasks())
    logger.info("Background trading engine started")


@app.on_event("shutdown")
async def on_shutdown():
    if _background_task:
        _background_task.cancel()
    from app.oanda_client import oanda_client as mt5_client
    mt5_client.disconnect()


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await manager.connect(ws)
    try:
        while True:
            # Clients are not required to send anything; this keeps the
            # connection alive and detects disconnects promptly.
            await ws.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(ws)
    except Exception:  # noqa: BLE001
        manager.disconnect(ws)


@app.get("/")
def root():
    return {"name": "Institutional MT5 Trading System", "status": "running"}
