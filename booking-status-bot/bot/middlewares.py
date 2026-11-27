"""Per-user rate limit: protects the booking API from floods and reference guessing."""
from __future__ import annotations

import time
from collections import deque
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject


class RateLimit(BaseMiddleware):
    def __init__(self, per_minute: int, notice: Callable[[str | None], str]):
        self.per_minute = per_minute
        self.notice = notice
        self._hits: dict[int, deque[float]] = {}
        self._warned: dict[int, float] = {}

    async def __call__(self, handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
                       event: TelegramObject, data: dict[str, Any]) -> Any:
        user = data.get("event_from_user")
        if user is None:
            return await handler(event, data)
        now = time.monotonic()
        hits = self._hits.setdefault(user.id, deque())
        while hits and now - hits[0] > 60:
            hits.popleft()
        if len(hits) >= self.per_minute:
            if isinstance(event, CallbackQuery):
                await event.answer(self.notice(user.language_code))
            elif isinstance(event, Message) and now - self._warned.get(user.id, 0) > 10:
                self._warned[user.id] = now
                await event.answer(self.notice(user.language_code))
            return None
        hits.append(now)
        if len(self._hits) > 50_000:  # forget idle users
            for uid in [u for u, q in self._hits.items() if not q or now - q[-1] > 60]:
                self._hits.pop(uid, None)
        return await handler(event, data)
