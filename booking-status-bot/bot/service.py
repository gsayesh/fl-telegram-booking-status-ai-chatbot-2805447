"""Booking lookups: reference validation, a short cache, in-flight de-duplication and a hard time budget."""
from __future__ import annotations

import asyncio
import logging
import re
import time
from collections import OrderedDict
from dataclasses import replace

from .models import LookupResult, Outcome, mask
from .provider import BookingAPIError, BookingProvider

log = logging.getLogger("bot.lookup")


class ReferenceParser:
    """Validates references and finds them inside free text ("is bk-48213 still on friday?")."""

    def __init__(self, pattern: str):
        self._full = re.compile(rf"#?\s*({pattern})", re.IGNORECASE)
        self._find = re.compile(rf"(?<![A-Za-z0-9])({pattern})(?![A-Za-z0-9])", re.IGNORECASE)

    @staticmethod
    def canonical(reference: str) -> str:
        return re.sub(r"\s+", "-", reference.strip()).upper()

    def normalize(self, text: str) -> str | None:
        """The whole message is a reference -> canonical form, otherwise None."""
        match = self._full.fullmatch(text.strip())
        return self.canonical(match.group(1)) if match else None

    def extract(self, text: str) -> list[str]:
        seen: list[str] = []
        for match in self._find.finditer(text):
            ref = self.canonical(match.group(1))
            if ref not in seen:
                seen.append(ref)
        return seen


class BookingService:
    def __init__(self, provider: BookingProvider, parser: ReferenceParser, *, timeout: float = 2.5,
                 cache_ttl: float = 30, min_refresh_interval: float = 3.0, max_cached: int = 2048):
        self.provider = provider
        self.parser = parser
        self.timeout = timeout
        self.cache_ttl = cache_ttl
        self.min_refresh_interval = min_refresh_interval
        self.max_cached = max_cached
        self._cache: OrderedDict[str, tuple[float, LookupResult]] = OrderedDict()
        self._inflight: dict[str, asyncio.Task[LookupResult]] = {}

    async def lookup(self, text: str, *, force: bool = False, timeout: float | None = None) -> LookupResult:
        started = time.perf_counter()
        reference = self.parser.normalize(text)
        if reference is None:
            return LookupResult(Outcome.INVALID, text.strip()[:40])

        cached = self._cache.get(reference)
        if cached:
            age = time.monotonic() - cached[0]
            if age < self.cache_ttl and (not force or age < self.min_refresh_interval):
                return replace(cached[1], from_cache=True, elapsed_ms=(time.perf_counter() - started) * 1000)

        task = self._inflight.get(reference)
        if task is None:  # identical lookups running at the same time share one API call
            task = asyncio.create_task(self._fetch(reference, timeout or self.timeout))
            self._inflight[reference] = task
            task.add_done_callback(lambda _t, ref=reference: self._inflight.pop(ref, None))
        result = await asyncio.shield(task)
        return replace(result, elapsed_ms=(time.perf_counter() - started) * 1000)

    async def _fetch(self, reference: str, timeout: float) -> LookupResult:
        try:
            bookings = await self.provider.find(reference, timeout=timeout)
        except BookingAPIError as exc:
            log.warning("lookup %s - booking API unavailable: %s", mask(reference), exc)
            return LookupResult(Outcome.UNAVAILABLE, reference)
        if not bookings:
            return LookupResult(Outcome.NOT_FOUND, reference)
        outcome = Outcome.FOUND if len(bookings) == 1 else Outcome.MULTIPLE
        result = LookupResult(outcome, reference, tuple(bookings))
        if self.cache_ttl > 0:
            self._cache[reference] = (time.monotonic(), result)
            self._cache.move_to_end(reference)
            while len(self._cache) > self.max_cached:
                self._cache.popitem(last=False)
        return result


class UserMemory:
    """Remembers each user's last reference for a short time, so a repeated request can say 'no changes since'."""

    def __init__(self, ttl: float = 30, max_users: int = 10_000):
        self.ttl = ttl
        self.max_users = max_users
        self._last: OrderedDict[int, tuple[str, float]] = OrderedDict()

    def is_repeat(self, user_id: int, reference: str) -> bool:
        last = self._last.get(user_id)
        return bool(last and last[0] == reference and time.monotonic() - last[1] < self.ttl)

    def remember(self, user_id: int, reference: str) -> None:
        self._last[user_id] = (reference, time.monotonic())
        self._last.move_to_end(user_id)
        while len(self._last) > self.max_users:
            self._last.popitem(last=False)
