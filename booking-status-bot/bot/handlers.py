"""Telegram conversation: /start, free-text understanding, booking cards, buttons and the global error handler."""
from __future__ import annotations

import asyncio
import logging
from contextlib import suppress
from dataclasses import dataclass
from html import escape

from aiogram import F, Router
from aiogram.enums import ChatAction
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.types import CallbackQuery, ErrorEvent, InlineKeyboardMarkup, Message

from . import keyboards
from .config import Settings
from .models import LookupResult, Outcome, mask
from .nlu import IntentEngine
from .service import BookingService, UserMemory
from .texts import Texts

log = logging.getLogger("bot.chat")
TYPING_AFTER = 0.4  # show "typing…" only when the booking API is slower than this


@dataclass(slots=True)
class Ctx:
    settings: Settings
    texts: Texts
    service: BookingService
    engine: IntentEngine
    memory: UserMemory


def _lang(ctx: Ctx, event: Message | CallbackQuery) -> str:
    return ctx.texts.language(event.from_user.language_code if event.from_user else None)


def present(ctx: Ctx, lang: str, result: LookupResult, *, repeat: bool = False,
            pick: int | None = None) -> tuple[str, InlineKeyboardMarkup]:
    t, url = ctx.texts, ctx.settings.support_url
    ref = escape(result.reference)
    if result.outcome is Outcome.FOUND or (result.outcome is Outcome.MULTIPLE and pick is not None):
        booking = result.bookings[pick or 0]
        stamp = t.time(result.fetched_at, lang)
        note = t.get(lang, "repeat_note", time=stamp) if repeat else t.get(lang, "updated_note", time=stamp)
        return t.booking_card(lang, booking, note), keyboards.card(t, lang, result.reference, url)
    if result.outcome is Outcome.MULTIPLE:
        text = t.get(lang, "multiple", count=len(result.bookings), reference=ref)
        return text, keyboards.choose(t, lang, result.reference, result.bookings, url)
    if result.outcome is Outcome.NOT_FOUND:
        return t.get(lang, "not_found", reference=ref), keyboards.retry(t, lang, None, url)
    if result.outcome is Outcome.UNAVAILABLE:
        return t.get(lang, "unavailable", reference=ref), keyboards.retry(t, lang, result.reference, url)
    return t.get(lang, "invalid", text=ref), keyboards.retry(t, lang, None, url)


async def _lookup_with_typing(ctx: Ctx, message: Message, reference: str, *, force: bool = False) -> LookupResult:
    task = asyncio.ensure_future(ctx.service.lookup(reference, force=force))
    done, _ = await asyncio.wait({task}, timeout=TYPING_AFTER)
    if not done and message.bot:
        with suppress(Exception):
            await message.bot.send_chat_action(message.chat.id, ChatAction.TYPING)
    return await task


async def answer_lookup(message: Message, ctx: Ctx, reference: str) -> None:
    lang = _lang(ctx, message)
    user_id = message.from_user.id if message.from_user else 0
    result = await _lookup_with_typing(ctx, message, reference)
    repeat = result.from_cache and ctx.memory.is_repeat(user_id, result.reference)
    text, markup = present(ctx, lang, result, repeat=repeat)
    await message.answer(text, reply_markup=markup)
    ctx.memory.remember(user_id, result.reference)
    log.info("lookup %s -> %s%s in %.0f ms", mask(result.reference), result.outcome.value,
             " (cached)" if result.from_cache else "", result.elapsed_ms)


async def on_start(message: Message, ctx: Ctx) -> None:
    name = escape(message.from_user.first_name) if message.from_user else ""
    await message.answer(ctx.texts.get(_lang(ctx, message), "start", first_name=name))


async def on_help(message: Message, ctx: Ctx) -> None:
    await message.answer(ctx.texts.get(_lang(ctx, message), "help"))


async def on_support(message: Message, ctx: Ctx) -> None:
    lang = _lang(ctx, message)
    await message.answer(ctx.texts.get(lang, "support"),
                         reply_markup=keyboards.support_only(ctx.texts, lang, ctx.settings.support_url))


async def on_text(message: Message, ctx: Ctx) -> None:
    lang = _lang(ctx, message)
    u = await ctx.engine.understand(message.text or "")
    if u.kind == "lookup" and u.reference:
        await answer_lookup(message, ctx, u.reference)
    elif u.kind == "intent" and u.intent:
        name = escape(message.from_user.first_name) if message.from_user else ""
        markup = keyboards.support_only(ctx.texts, lang, ctx.settings.support_url) if "support" in u.intent.buttons else None
        await message.answer(ctx.texts.get(lang, u.intent.reply, first_name=name), reply_markup=markup)
        log.info("intent %s (%s)", u.intent.name, u.via)
    elif u.kind == "invalid":
        await message.answer(ctx.texts.get(lang, "invalid", text=escape(u.text)),
                             reply_markup=keyboards.retry(ctx.texts, lang, None, ctx.settings.support_url))
    else:
        await message.answer(ctx.texts.get(lang, "fallback"))


async def on_other_content(message: Message, ctx: Ctx) -> None:
    await message.answer(ctx.texts.get(_lang(ctx, message), "not_text"))


async def _show(query: CallbackQuery, text: str, markup: InlineKeyboardMarkup) -> None:
    if isinstance(query.message, Message):
        try:
            await query.message.edit_text(text, reply_markup=markup)
            return
        except TelegramBadRequest as exc:
            if "not modified" in str(exc).lower():
                return
            raise
    if query.message is not None and query.bot:
        await query.bot.send_message(query.message.chat.id, text, reply_markup=markup)


async def on_refresh(query: CallbackQuery, callback_data: keyboards.BookingCb, ctx: Ctx) -> None:
    lang = _lang(ctx, query)
    result = await ctx.service.lookup(callback_data.ref, force=True)
    key = "toast_cached" if result.from_cache else "toast_updated"
    await query.answer(ctx.texts.get(lang, key, time=ctx.texts.time(result.fetched_at, lang)))  # stop the spinner first
    text, markup = present(ctx, lang, result)
    await _show(query, text, markup)
    log.info("refresh %s -> %s%s", mask(result.reference), result.outcome.value, " (cached)" if result.from_cache else "")


async def on_pick(query: CallbackQuery, callback_data: keyboards.BookingCb, ctx: Ctx) -> None:
    lang = _lang(ctx, query)
    result = await ctx.service.lookup(callback_data.ref)
    idx = callback_data.idx if result.outcome is Outcome.MULTIPLE and callback_data.idx < len(result.bookings) else None
    text, markup = present(ctx, lang, result, pick=idx)
    await _show(query, text, markup)
    await query.answer()


async def on_another(query: CallbackQuery, ctx: Ctx) -> None:
    if query.message is not None and query.bot:
        await query.bot.send_message(query.message.chat.id, ctx.texts.get(_lang(ctx, query), "ask_reference"))
    await query.answer()


async def on_support_button(query: CallbackQuery, ctx: Ctx) -> None:
    if query.message is not None and query.bot:
        await query.bot.send_message(query.message.chat.id, ctx.texts.get(_lang(ctx, query), "support"))
    await query.answer()


async def on_error(event: ErrorEvent, ctx: Ctx) -> bool:
    """Last line of defence: log the problem, apologise to the user, keep the bot running."""
    log.error("unhandled error in update %s: %r", event.update.update_id, event.exception, exc_info=event.exception)
    update = event.update
    target = update.message or (update.callback_query.message if update.callback_query else None)
    with suppress(Exception):
        if update.callback_query:
            await update.callback_query.answer()
        if target is not None and target.bot:
            await target.bot.send_message(target.chat.id, ctx.texts.get(ctx.texts.default, "error"))
    return True


def build_router() -> Router:
    router = Router(name="booking-status")
    router.message.register(on_start, CommandStart())
    router.message.register(on_help, Command("help"))
    router.message.register(on_support, Command("support"))
    router.message.register(on_text, F.text)
    router.message.register(on_other_content)
    router.callback_query.register(on_refresh, keyboards.BookingCb.filter(F.action == "refresh"))
    router.callback_query.register(on_pick, keyboards.BookingCb.filter(F.action == "pick"))
    router.callback_query.register(on_another, keyboards.BookingCb.filter(F.action == "another"))
    router.callback_query.register(on_support_button, keyboards.BookingCb.filter(F.action == "support"))
    router.errors.register(on_error)
    return router
