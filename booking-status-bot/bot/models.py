"""Domain objects shared by the provider, the service and the Telegram layer."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum


class Status(StrEnum):
    CONFIRMED = "confirmed"
    PENDING = "pending"
    CANCELLED = "cancelled"
    RESCHEDULED = "rescheduled"
    COMPLETED = "completed"
    UNKNOWN = "unknown"

    @classmethod
    def from_value(cls, value: str | None) -> Status:
        text = (value or "").strip().lower().replace(" ", "_")
        aliases = {"canceled": "cancelled", "booked": "confirmed", "approved": "confirmed", "awaiting": "pending",
                   "tentative": "pending", "requested": "pending", "moved": "rescheduled", "done": "completed"}
        try:
            return cls(aliases.get(text, text))
        except ValueError:
            return cls.UNKNOWN


@dataclass(frozen=True, slots=True)
class Change:
    at: datetime | None
    text: str


@dataclass(frozen=True, slots=True)
class Booking:
    reference: str
    status: Status
    raw_status: str = ""
    starts_at: datetime | None = None
    all_day: bool = False
    location: str | None = None
    title: str | None = None
    changes: tuple[Change, ...] = ()


class Outcome(StrEnum):
    FOUND = "found"
    MULTIPLE = "multiple"
    NOT_FOUND = "not_found"
    INVALID = "invalid"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True, slots=True)
class LookupResult:
    outcome: Outcome
    reference: str
    bookings: tuple[Booking, ...] = ()
    fetched_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    from_cache: bool = False
    elapsed_ms: float = 0.0


def mask(reference: str) -> str:
    """BK-48213 -> BK-48*** : references are never written to logs in full."""
    keep = max(2, len(reference) - 3)
    return reference[:keep] + "*" * (len(reference) - keep)
