"""Offline stand-in for the Telegram Bot API - used only by the end-to-end run, never in production.

The real bot process connects to it exactly as it would to api.telegram.org (TELEGRAM_API_BASE_URL), so the run
exercises long polling, sending, editing and button presses over real HTTP without a token or internet access.
Endpoints under /_e2e let the runner play the customer and read the bot's replies.
"""
from __future__ import annotations

import asyncio
import itertools
import json
import time
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

BOT = {"id": 7000000001, "is_bot": True, "first_name": "Booking Status", "username": "booking_status_demo_bot"}
BOT_INFO = {**BOT, **{flag: False for flag in (  # getMe also reports the bot's capabilities
    "can_join_groups", "can_read_all_group_messages", "supports_guest_queries", "supports_inline_queries",
    "needs_inline_query_location", "can_connect_to_business", "has_main_web_app", "has_topics_enabled",
    "allows_users_to_create_topics", "has_topic_sidebar", "can_manage_bots", "supports_join_request_queries")}}
REPLIES = {"sendmessage", "editmessagetext"}


class Hub:
    def __init__(self) -> None:
        self.updates: list[dict[str, Any]] = []
        self.update_ids = itertools.count(1)
        self.message_ids = itertools.count(100)
        self.messages: dict[int, dict[str, Any]] = {}
        self.outbox: list[dict[str, Any]] = []
        self.new_update = asyncio.Event()
        self.new_output = asyncio.Event()

    def record(self, method: str, data: dict[str, Any], message: dict[str, Any] | None = None) -> None:
        self.outbox.append({"seq": len(self.outbox) + 1, "method": method, "at": time.perf_counter(),
                            "data": data, "message": message})
        self.new_output.set()

    def push(self, payload: dict[str, Any]) -> dict[str, Any]:
        update = {"update_id": next(self.update_ids), **payload}
        position = len(self.outbox)
        self.updates.append(update)
        self.new_update.set()
        return {"update_id": update["update_id"], "after": position, "at": time.perf_counter()}


hub = Hub()
app = FastAPI(title="Telegram Bot API emulator (E2E only)")


def ok(result: Any) -> JSONResponse:
    return JSONResponse({"ok": True, "result": result})


async def _params(request: Request) -> dict[str, Any]:
    if request.headers.get("content-type", "").startswith("application/json"):
        raw = await request.json()
    else:
        raw = dict((await request.form()).items())
    out: dict[str, Any] = {}
    for key, value in raw.items():
        if isinstance(value, str) and value[:1] in "{[":
            try:
                value = json.loads(value)
            except ValueError:
                pass
        out[key] = value
    return out


@app.get("/health")
async def health() -> dict:
    return {"ok": True}


@app.post("/bot{token}/{method}")
async def bot_api(token: str, method: str, request: Request) -> JSONResponse:
    data = await _params(request)
    name = method.lower()
    if name == "getme":
        return ok(BOT_INFO)
    if name == "getupdates":
        offset = int(data.get("offset") or 0)
        hub.updates = [u for u in hub.updates if u["update_id"] >= offset]  # older updates are confirmed
        deadline = time.monotonic() + float(data.get("timeout") or 0)
        while not hub.updates and time.monotonic() < deadline:
            hub.new_update.clear()
            try:
                await asyncio.wait_for(hub.new_update.wait(), deadline - time.monotonic())
            except TimeoutError:
                break
        return ok(hub.updates[:100])
    if name == "sendmessage":
        message = {"message_id": next(hub.message_ids), "date": int(time.time()), "from": BOT,
                   "chat": {"id": int(data["chat_id"]), "type": "private"}, "text": data.get("text", "")}
        if data.get("reply_markup"):
            message["reply_markup"] = data["reply_markup"]
        hub.messages[message["message_id"]] = message
        hub.record(method, data, message)
        return ok(message)
    if name == "editmessagetext":
        message = dict(hub.messages[int(data["message_id"])], text=data.get("text", ""), edit_date=int(time.time()))
        message.pop("reply_markup", None)
        if data.get("reply_markup"):
            message["reply_markup"] = data["reply_markup"]
        hub.messages[message["message_id"]] = message
        hub.record(method, data, message)
        return ok(message)
    if name in {"sendchataction", "answercallbackquery", "setmycommands", "deletewebhook", "close"}:
        hub.record(method, data)
        return ok(True)
    return JSONResponse({"ok": False, "error_code": 400, "description": f"Bad Request: {method} is not emulated"},
                        status_code=400)


def _customer(body: dict[str, Any]) -> dict[str, Any]:
    return {"id": int(body.get("user_id", 42)), "is_bot": False, "first_name": body.get("first_name", "Maya"),
            "language_code": body.get("language_code", "en")}


@app.post("/_e2e/say")
async def customer_says(body: dict) -> dict:
    user, text = _customer(body), str(body["text"])
    message = {"message_id": next(hub.message_ids), "date": int(time.time()), "from": user, "text": text,
               "chat": {"id": user["id"], "type": "private", "first_name": user["first_name"]}}
    if text.startswith("/"):
        message["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
    return hub.push({"message": message})


@app.post("/_e2e/tap")
async def customer_taps(body: dict) -> dict:
    user = _customer(body)
    query = {"id": f"cb{time.perf_counter_ns()}", "from": user, "chat_instance": "e2e", "data": body["data"],
             "message": hub.messages[int(body["message_id"])]}
    return hub.push({"callback_query": query})


@app.get("/_e2e/replies")
async def replies(after: int, chat_id: int, count: int = 1, timeout: float = 8.0) -> JSONResponse:
    """Wait for `count` bot replies (sendMessage / editMessageText) to `chat_id` after outbox position `after`."""
    deadline = time.monotonic() + timeout
    while True:
        found = [o for o in hub.outbox[after:] if o["method"].lower() in REPLIES
                 and int(o["data"].get("chat_id", 0)) == chat_id]
        toasts = [o["data"].get("text") for o in hub.outbox[after:]
                  if o["method"].lower() == "answercallbackquery" and o["data"].get("text")]
        if len(found) >= count:
            return JSONResponse({"replies": found[:count], "toasts": toasts,
                                 "typing": any(o["method"].lower() == "sendchataction" for o in hub.outbox[after:])})
        if time.monotonic() >= deadline:
            return JSONResponse({"replies": found, "toasts": toasts, "error": "timed out"}, status_code=504)
        hub.new_output.clear()
        try:
            await asyncio.wait_for(hub.new_output.wait(), deadline - time.monotonic())
        except TimeoutError:
            pass
