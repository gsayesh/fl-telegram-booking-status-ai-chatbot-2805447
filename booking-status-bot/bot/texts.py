"""All customer-facing wording comes from config/messages.yaml (English + French included)."""
from __future__ import annotations

from datetime import datetime
from html import escape
from typing import Any
from zoneinfo import ZoneInfo

from .models import Booking, Status

DAYS = {"en": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
        "fr": ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."]}
MONTHS = {"en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
          "fr": ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]}


class _Keep(dict):
    def __missing__(self, key: str) -> str:  # unknown {placeholders} stay visible instead of crashing
        return "{" + key + "}"


class Texts:
    def __init__(self, data: dict[str, Any], *, default_language: str = "en", example: str = "BK-12345",
                 timezone: str = "America/Toronto"):
        if default_language not in data:
            raise ValueError(f"messages.yaml has no '{default_language}' section")
        self.data = data
        self.default = default_language
        self.example = example
        self.tz = ZoneInfo(timezone)

    # -- lookup ------------------------------------------------------------------------------------------
    def language(self, code: str | None) -> str:
        short = (code or "").split("-")[0].lower()
        return short if short in self.data else self.default

    def raw(self, lang: str, key: str) -> Any:
        for source in (self.data.get(lang, {}), self.data[self.default]):
            node: Any = source
            for part in key.split("."):
                node = node.get(part) if isinstance(node, dict) else None
            if node is not None:
                return node
        return key

    def get(self, lang: str, key: str, **values: Any) -> str:
        return str(self.raw(lang, key)).format_map(_Keep(example=self.example, **values))

    def button(self, lang: str, name: str) -> str:
        return self.get(lang, f"buttons.{name}")

    # -- formatting ----------------------------------------------------------------------------------------
    def local(self, moment: datetime) -> datetime:
        return moment.astimezone(self.tz) if moment.tzinfo else moment.replace(tzinfo=self.tz)

    def date(self, moment: datetime, lang: str) -> str:
        d = self.local(moment)
        day, month = DAYS.get(lang, DAYS["en"])[d.weekday()], MONTHS.get(lang, MONTHS["en"])[d.month - 1]
        return f"{day} {d.day} {month} {d.year}" if lang == "fr" else f"{day}, {month} {d.day}, {d.year}"

    def short_date(self, moment: datetime, lang: str) -> str:
        d = self.local(moment)
        month = MONTHS.get(lang, MONTHS["en"])[d.month - 1]
        return f"{d.day} {month}" if lang == "fr" else f"{month} {d.day}"

    def time(self, moment: datetime, lang: str) -> str:
        d = self.local(moment)
        if lang == "fr":
            return f"{d.hour} h {d.minute:02d}"
        return f"{d.hour % 12 or 12}:{d.minute:02d} {'AM' if d.hour < 12 else 'PM'}"

    def now(self, lang: str) -> str:
        return self.time(datetime.now(self.tz), lang)

    @staticmethod
    def clock(moment: datetime) -> str:
        hour = moment.hour % 12 or 12
        return chr((0x1F55C if moment.minute >= 30 else 0x1F550) + hour - 1)  # 🕐 … 🕛 / 🕜 … 🕧

    # -- the status card -------------------------------------------------------------------------------------
    def booking_card(self, lang: str, booking: Booking, note: str) -> str:
        status = self.raw(lang, f"status.{booking.status.value}")
        if booking.status is Status.UNKNOWN:
            status = str(status).format_map(_Keep(raw=escape(booking.raw_status or "?")))
        head = f"<code>{escape(booking.reference)}</code>"
        if booking.title:
            head += f" · {escape(booking.title)}"
        lines = [str(status), head, ""]
        if booking.starts_at:
            local = self.local(booking.starts_at)
            lines.append(f"📅 {self.date(local, lang)}")
            if not booking.all_day:
                lines.append(f"{self.clock(local)} {self.time(local, lang)}")
        if booking.location:
            lines.append(f"📍 {escape(booking.location)}")
        lines.append("")
        if booking.changes:
            lines.append(f"🔔 <b>{self.get(lang, 'labels.changes')}</b>")
            for change in booking.changes:
                when = f"{self.short_date(change.at, lang)} — " if change.at else ""
                lines.append(f"• {when}{escape(change.text)}")
        else:
            lines.append(f"🔔 {self.get(lang, 'labels.no_changes')}")
        lines += ["", f"<i>{note}</i>"]
        return "\n".join(lines)

    def choice_label(self, lang: str, booking: Booking) -> str:
        parts = []
        if booking.starts_at:
            local = self.local(booking.starts_at)
            parts.append(self.date(local, lang).rsplit(",", 1)[0] if lang != "fr" else self.date(local, lang)[:-5])
            if not booking.all_day:
                parts.append(self.time(local, lang))
        if booking.location:
            parts.append(booking.location.split(" · ")[0])
        return " · ".join(parts) or booking.reference
