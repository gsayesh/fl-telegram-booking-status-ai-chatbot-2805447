"""Booking-system access.

`BookingProvider` is the only thing the bot needs from your booking system. `RestBookingProvider` works with
any JSON REST API: the endpoint, auth header and field names are read from config/booking_api.yaml, so
connecting the real system is a config change, not a code change.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import date, datetime, time
from typing import Any, Protocol
from urllib.parse import quote

import httpx

from .models import Booking, Change, Status

log = logging.getLogger("bot.api")


class BookingAPIError(Exception):
    """The booking API could not answer (timeout, outage, rejected credentials, unreadable data)."""


class BookingProvider(Protocol):
    async def find(self, reference: str, *, timeout: float) -> list[Booking]:
        """Return every booking stored under `reference` ([] when there is none)."""

    async def aclose(self) -> None: ...


@dataclass(slots=True)
class ApiMapping:
    method: str = "GET"
    path: str = "/v1/bookings/{reference}"
    params: dict[str, str] = field(default_factory=dict)
    results: str = ""  # dotted path to the record (or list of records) inside the response
    fields: dict[str, str] = field(default_factory=dict)
    change_fields: dict[str, str] = field(default_factory=lambda: {"at": "at", "text": "text"})
    status_map: dict[str, str] = field(default_factory=dict)
    not_found_status: tuple[int, ...] = (404,)
    max_changes: int = 3

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ApiMapping:
        lookup = data.get("lookup", {})
        return cls(
            method=str(lookup.get("method", "GET")).upper(),
            path=str(lookup.get("path", cls.path)),
            params={str(k): str(v) for k, v in (lookup.get("params") or {}).items()},
            results=str(lookup.get("results", "") or ""),
            fields={str(k): str(v) for k, v in (data.get("fields") or {}).items() if v},
            change_fields={str(k): str(v) for k, v in (data.get("change_fields") or {"at": "at", "text": "text"}).items()},
            status_map={str(k).upper(): str(v) for k, v in (data.get("status_map") or {}).items()},
            not_found_status=tuple(int(c) for c in lookup.get("not_found_status", [404])),
            max_changes=int(data.get("max_changes", 3)),
        )


def dig(obj: Any, path: str) -> Any:
    """Read a dotted path such as 'location.name' or 'items.0.start'."""
    if not path:
        return obj
    current = obj
    for part in path.split("."):
        if isinstance(current, dict):
            current = current.get(part)
        elif isinstance(current, list) and part.isdigit() and int(part) < len(current):
            current = current[int(part)]
        else:
            return None
        if current is None:
            return None
    return current


def parse_when(value: Any = None, day: Any = None, clock: Any = None) -> tuple[datetime | None, bool]:
    """Accepts an ISO datetime / unix timestamp, or separate date + time fields. Returns (datetime, all_day)."""
    if value not in (None, ""):
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(value).astimezone(), False
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")), False
    if day not in (None, ""):
        d = date.fromisoformat(str(day)[:10])
        if clock not in (None, ""):
            return datetime.combine(d, time.fromisoformat(str(clock))), False
        return datetime.combine(d, time(0, 0)), True
    return None, False


class RestBookingProvider:
    def __init__(self, base_url: str, mapping: ApiMapping, *, api_key: str = "", auth_header: str = "Authorization",
                 auth_scheme: str = "Bearer", retries: int = 1, transport: httpx.AsyncBaseTransport | None = None):
        headers = {"Accept": "application/json", "User-Agent": "booking-status-bot/1.0"}
        if api_key:
            headers[auth_header] = f"{auth_scheme} {api_key}".strip()
        self.mapping = mapping
        self.retries = retries
        self._client = httpx.AsyncClient(base_url=base_url, headers=headers, transport=transport,
                                         limits=httpx.Limits(max_connections=50, max_keepalive_connections=20))

    async def aclose(self) -> None:
        await self._client.aclose()

    async def find(self, reference: str, *, timeout: float) -> list[Booking]:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        url = self.mapping.path.format(reference=quote(reference, safe=""))
        params = {k: v.format(reference=reference) for k, v in self.mapping.params.items()} or None
        problem = "no time left"
        for attempt in range(self.retries + 1):
            remaining = deadline - loop.time()
            if remaining < 0.05:
                break
            try:
                async with asyncio.timeout(remaining):  # hard deadline, whatever the transport does
                    response = await self._client.request(self.mapping.method, url, params=params, timeout=remaining)
            except (TimeoutError, httpx.TimeoutException):
                raise BookingAPIError(f"no answer within {timeout:g}s") from None
            except httpx.TransportError as exc:  # connection refused / reset: worth one quick retry
                problem = f"connection error ({exc.__class__.__name__})"
                await asyncio.sleep(min(0.2, max(0.0, deadline - loop.time() - 0.3)))
                continue
            status = response.status_code
            if status in self.mapping.not_found_status:
                return []
            if status in (401, 403):
                log.error("booking API rejected our credentials (HTTP %s) - check BOOKING_API_KEY", status)
                raise BookingAPIError(f"credentials rejected (HTTP {status})")
            if status == 429 or status >= 500:
                problem = f"HTTP {status}"
                continue
            if status >= 400:  # 400 / 422: the API considers the reference malformed
                return []
            try:
                payload = response.json()
            except ValueError:
                raise BookingAPIError("response is not JSON") from None
            return self._parse(payload)
        raise BookingAPIError(problem)

    # -- mapping -------------------------------------------------------------------------------------------
    def _parse(self, payload: Any) -> list[Booking]:
        data = dig(payload, self.mapping.results)
        records = data if isinstance(data, list) else [data] if isinstance(data, dict) else []
        bookings: list[Booking] = []
        for record in records:
            try:
                bookings.append(self._to_booking(record))
            except (TypeError, ValueError) as exc:
                log.warning("skipped a booking record that could not be read: %s", exc)
        return bookings

    def _get(self, record: dict[str, Any], key: str) -> Any:
        path = self.mapping.fields.get(key)
        return dig(record, path) if path else None

    def _to_booking(self, record: dict[str, Any]) -> Booking:
        raw_status = str(self._get(record, "status") or "").strip()
        starts_at, all_day = parse_when(self._get(record, "starts_at"), self._get(record, "date"), self._get(record, "time"))
        location = " · ".join(str(p) for p in (self._get(record, "location"), self._get(record, "location_detail")) if p)
        changes: list[Change] = []
        for item in self._get(record, "changes") or []:
            if isinstance(item, dict):
                at, _ = parse_when(dig(item, self.mapping.change_fields.get("at", "at")))
                text = dig(item, self.mapping.change_fields.get("text", "text"))
            else:
                at, text = None, item
            if text:
                changes.append(Change(at=at, text=str(text)))
        changes.sort(key=lambda c: c.at.timestamp() if c.at else 0, reverse=True)
        return Booking(
            reference=str(self._get(record, "reference") or ""),
            status=Status.from_value(self.mapping.status_map.get(raw_status.upper(), raw_status)),
            raw_status=raw_status,
            starts_at=starts_at,
            all_day=all_day,
            location=location or None,
            title=str(self._get(record, "title")) if self._get(record, "title") else None,
            changes=tuple(changes[: self.mapping.max_changes]),
        )
