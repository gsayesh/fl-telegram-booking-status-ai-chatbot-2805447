"""Wiring: settings -> provider -> service -> dispatcher, plus the `run` and `selftest` entry points."""
from __future__ import annotations

import asyncio
import logging
import time

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.enums import ParseMode
from aiogram.types import BotCommand

from .config import Settings, load_yaml
from .handlers import Ctx, build_router
from .middlewares import RateLimit
from .nlu import IntentEngine
from .provider import ApiMapping, BookingAPIError, RestBookingProvider
from .service import BookingService, ReferenceParser, UserMemory
from .texts import Texts

log = logging.getLogger("bot")


def build_context(settings: Settings, provider: RestBookingProvider | None = None) -> Ctx:
    cfg = settings.config_dir
    texts = Texts(load_yaml(cfg / "messages.yaml"), default_language=settings.default_language,
                  example=settings.reference_example, timezone=settings.timezone)
    parser = ReferenceParser(settings.reference_pattern)
    provider = provider or build_provider(settings)
    service = BookingService(provider, parser, timeout=settings.booking_api_timeout, cache_ttl=settings.cache_ttl_seconds)
    intents = load_yaml(cfg / "intents.yaml")
    classifier = None
    if settings.llm_fallback:
        from .llm import ClaudeIntentClassifier

        key = settings.anthropic_api_key.get_secret_value() if settings.anthropic_api_key else None
        classifier = ClaudeIntentClassifier(list((intents.get("intents") or {}).keys()), api_key=key,
                                            model=settings.llm_model, timeout=settings.llm_timeout)
    engine = IntentEngine.from_config(intents, parser, classifier=classifier)
    return Ctx(settings=settings, texts=texts, service=service, engine=engine,
               memory=UserMemory(ttl=max(settings.cache_ttl_seconds, 1)))


def build_provider(settings: Settings, transport=None) -> RestBookingProvider:
    return RestBookingProvider(
        settings.booking_api_base_url, ApiMapping.from_dict(load_yaml(settings.config_dir / "booking_api.yaml")),
        api_key=settings.booking_api_key.get_secret_value(), auth_header=settings.booking_api_auth_header,
        auth_scheme=settings.booking_api_auth_scheme, retries=settings.booking_api_retries, transport=transport)


def build_dispatcher(ctx: Ctx) -> Dispatcher:
    dp = Dispatcher(ctx=ctx)
    limiter = RateLimit(ctx.settings.rate_limit_per_minute,
                        lambda code: ctx.texts.get(ctx.texts.language(code), "rate_limited"))
    dp.message.outer_middleware(limiter)
    dp.callback_query.outer_middleware(limiter)
    dp.include_router(build_router())
    return dp


def build_bot(settings: Settings) -> Bot:
    session = None
    if settings.telegram_api_base_url:
        session = AiohttpSession(api=TelegramAPIServer.from_base(settings.telegram_api_base_url))
    return Bot(settings.bot_token.get_secret_value(), session=session,
               default=DefaultBotProperties(parse_mode=ParseMode.HTML, link_preview_is_disabled=True))


async def run(settings: Settings) -> None:
    ctx = build_context(settings)
    bot, dp = build_bot(settings), build_dispatcher(ctx)
    t = ctx.texts
    try:
        me = await bot.get_me()
        commands = [BotCommand(command=c, description=t.get(t.default, f"commands.{c}")) for c in ("start", "help", "support")]
        await bot.set_my_commands(commands)
        log.info("Booking Status Bot @%s ready · %s", me.username, settings.describe())
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types(), handle_signals=True)
    finally:
        await ctx.service.provider.aclose()
        await bot.session.close()


async def selftest(settings: Settings, reference: str) -> int:
    """Checks the booking-API connection and field mapping without Telegram: `python -m bot selftest BK-48213`."""
    ctx = build_context(settings)
    t, lang = ctx.texts, ctx.texts.default
    print("Booking Status Bot · self-test")
    print(f"  {settings.describe()}")
    started = time.perf_counter()
    try:
        bookings = await ctx.service.provider.find(reference, timeout=settings.booking_api_timeout)
    except BookingAPIError as exc:
        print(f"  ✗ booking API problem: {exc}")
        return 1
    finally:
        await ctx.service.provider.aclose()
    ms = (time.perf_counter() - started) * 1000
    print(f"  lookup {reference} -> {len(bookings)} booking(s) in {ms:.0f} ms")
    for b in bookings:
        when = f"{t.date(b.starts_at, lang)} · {t.time(b.starts_at, lang)}" if b.starts_at else "-"
        print(f"    status   {b.status.value} (API value {b.raw_status!r})")
        print(f"    when     {when}")
        print(f"    where    {b.location or '-'}")
        print(f"    changes  {len(b.changes)}")
    ok = bool(bookings) and ms < 3000
    print("  ✓ API connection and field mapping look good" if ok else "  ✗ no booking returned - check the reference and config/booking_api.yaml")
    return 0 if ok else 1


def configure_logging(level: str) -> None:
    logging.basicConfig(level=level.upper(), format="%(asctime)s %(levelname)-5s %(name)s · %(message)s",
                        datefmt="%Y-%m-%d %H:%M:%S")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("aiogram.event").setLevel(logging.WARNING)


def main(argv: list[str]) -> int:
    settings = Settings()  # type: ignore[call-arg]  # values come from the environment / .env
    configure_logging(settings.log_level)
    if argv[:1] == ["selftest"]:
        return asyncio.run(selftest(settings, argv[1] if len(argv) > 1 else "BK-48213"))
    asyncio.run(run(settings))
    return 0
