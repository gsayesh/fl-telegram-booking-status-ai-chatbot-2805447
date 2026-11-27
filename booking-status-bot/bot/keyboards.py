"""Inline keyboards shown under the bot's replies."""
from __future__ import annotations

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from .models import Booking
from .texts import Texts


class BookingCb(CallbackData, prefix="bk"):
    action: str  # refresh | pick | another | support
    ref: str = ""
    idx: int = 0


def _support(builder: InlineKeyboardBuilder, texts: Texts, lang: str, support_url: str | None) -> None:
    label = texts.button(lang, "support")
    if support_url:
        builder.button(text=label, url=support_url)
    else:
        builder.button(text=label, callback_data=BookingCb(action="support"))


def card(texts: Texts, lang: str, reference: str, support_url: str | None) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text=texts.button(lang, "refresh"), callback_data=BookingCb(action="refresh", ref=reference))
    b.button(text=texts.button(lang, "another"), callback_data=BookingCb(action="another"))
    _support(b, texts, lang, support_url)
    b.adjust(2, 1)
    return b.as_markup()


def retry(texts: Texts, lang: str, reference: str | None, support_url: str | None) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    if reference:  # the API was unavailable: retry the same reference
        b.button(text=texts.button(lang, "try_again"), callback_data=BookingCb(action="refresh", ref=reference))
    else:  # the reference was wrong: ask for a new one
        b.button(text=texts.button(lang, "try_again"), callback_data=BookingCb(action="another"))
    _support(b, texts, lang, support_url)
    b.adjust(2)
    return b.as_markup()


def support_only(texts: Texts, lang: str, support_url: str | None) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    _support(b, texts, lang, support_url)
    return b.as_markup()


def choose(texts: Texts, lang: str, reference: str, bookings: tuple[Booking, ...], support_url: str | None) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for idx, booking in enumerate(bookings[:8]):
        b.button(text=texts.choice_label(lang, booking), callback_data=BookingCb(action="pick", ref=reference, idx=idx))
    _support(b, texts, lang, support_url)
    b.adjust(1)
    return b.as_markup()
