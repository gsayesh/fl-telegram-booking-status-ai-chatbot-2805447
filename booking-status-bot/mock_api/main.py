"""Mock booking API for demos and tests - stands in for your real system until BOOKING_API_BASE_URL points to it.

GET /v1/bookings/{reference}   -> {"data": [...], "count": n}  | 404 when unknown | 401 without the right key
Demo references: BK-48213 confirmed · BK-51870 pending · BK-23094 cancelled · BK-67402 rescheduled
                 BK-30177 two bookings under one reference · BK-11802 completed
                 BK-40800 never answers in time (timeout demo) · BK-50300 returns 503 (outage demo)
"""
from __future__ import annotations

import asyncio
import json
import os
import random
from collections import Counter
from pathlib import Path

from fastapi import FastAPI, Header
from fastapi.responses import JSONResponse

SEED = json.loads(Path(__file__).with_name("bookings.json").read_text(encoding="utf-8"))


def _key(ref: str) -> str:
    return ref.upper().replace("-", "").replace(" ", "")


def create_app(api_key: str | None = None, latency_ms: float | None = None, slow_seconds: float = 10.0) -> FastAPI:
    key = api_key if api_key is not None else os.getenv("MOCK_API_KEY", os.getenv("BOOKING_API_KEY", ""))
    latency = latency_ms if latency_ms is not None else float(os.getenv("MOCK_LATENCY_MS", "120"))
    app = FastAPI(title="Mock booking API", version="1.0.0")
    app.state.calls = Counter()

    @app.get("/health")
    async def health() -> dict:
        return {"ok": True, "bookings": len(SEED["bookings"])}

    @app.get("/_stats")
    async def stats() -> dict:
        return {"calls": dict(app.state.calls), "total": sum(app.state.calls.values())}

    @app.get("/v1/bookings/{reference}")
    async def get_booking(reference: str, authorization: str | None = Header(default=None)):
        app.state.calls[reference.upper()] += 1
        if key and authorization != f"Bearer {key}":
            return JSONResponse({"error": "unauthorized"}, status_code=401)
        if latency:  # realistic network + database time
            await asyncio.sleep(random.uniform(0.6, 1.4) * latency / 1000)
        behaviour = SEED["behaviours"].get(reference.upper())
        if behaviour == "slow":
            await asyncio.sleep(slow_seconds)
        if behaviour == "error":
            return JSONResponse({"error": "maintenance"}, status_code=503)
        matches = [b for b in SEED["bookings"] if _key(b["reference"]) == _key(reference)]
        if not matches:
            return JSONResponse({"error": "not_found", "reference": reference}, status_code=404)
        return {"data": matches, "count": len(matches)}

    return app


app = create_app()
