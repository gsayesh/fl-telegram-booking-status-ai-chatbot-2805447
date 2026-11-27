"""Test harness: the real dispatcher and handlers, a recording stand-in for Telegram, and the mock booking API."""
from __future__ import annotations

import itertools
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.base import BaseSession
from aiogram.methods import EditMessageText, GetMe, SendMessage
from aiogram.types import CallbackQuery, Chat, Message, Update, User

from bot.app import build_context, build_dispatcher, build_provider
from bot.config import Settings
from mock_api.main import create_app

ROOT = Path(__file__).resolve().parents[1]
TOKEN = "123456:TEST-TOKEN"


class RecordingSession(BaseSession):
    """Stands in for the Telegram servers: records every Bot API call and answers like Telegram would."""

    def __init__(self) -> None:
        super().__init__()
        self.calls: list = []
        self.sent: list[Message] = []
        self._ids = itertools.count(1000)

    async def make_request(self, bot, method, timeout=None):
        self.calls.append(method)
        if isinstance(method, (SendMessage, EditMessageText)):
            payload = {"message_id": next(self._ids) if isinstance(method, SendMessage) else method.message_id,
                       "date": int(time.time()), "chat": {"id": method.chat_id, "type": "private"}, "text": method.text}
            if method.reply_markup is not None:
                payload["reply_markup"] = method.reply_markup.model_dump(exclude_none=True)
            message = Message.model_validate(payload, context={"bot": bot})
            self.sent.append(message)
            return message
        if isinstance(method, GetMe):
            return User(id=1, is_bot=True, first_name="Booking Status", username="booking_status_bot")
        return True

    async def close(self) -> None:
        pass

    async def stream_content(self, url, headers=None, timeout=30, chunk_size=65536, raise_for_status=True):
        yield b""


class Harness:
    def __init__(self, dp, bot, session: RecordingSession, api, ctx):
        self.dp, self.bot, self.session, self.api, self.ctx = dp, bot, session, api, ctx
        self._updates = itertools.count(1)
        self._messages = itertools.count(1)

    @staticmethod
    def user(uid: int = 42, name: str = "Maya", lang: str = "en") -> User:
        return User(id=uid, is_bot=False, first_name=name, language_code=lang)

    def _replies(self, start: int) -> list:
        return [c for c in self.session.calls[start:] if isinstance(c, (SendMessage, EditMessageText))]

    async def send(self, message: Message) -> list:
        start = len(self.session.calls)
        await self.dp.feed_update(self.bot, Update(update_id=next(self._updates), message=message))
        return self._replies(start)

    async def say(self, text: str, uid: int = 42, name: str = "Maya", lang: str = "en") -> list:
        return await self.send(Message(message_id=next(self._messages), date=datetime.now(UTC),
                                       chat=Chat(id=uid, type="private"), from_user=self.user(uid, name, lang), text=text))

    async def tap(self, message: Message, label_prefix: str, uid: int = 42, lang: str = "en") -> list:
        button = next(b for row in message.reply_markup.inline_keyboard for b in row if b.text.startswith(label_prefix))
        start = len(self.session.calls)
        query = CallbackQuery(id=str(next(self._updates)), from_user=self.user(uid, lang=lang), chat_instance="test",
                              message=message, data=button.callback_data)
        await self.dp.feed_update(self.bot, Update(update_id=next(self._updates), callback_query=query))
        return self._replies(start)


def buttons(reply) -> list[list[str]]:
    return [[b.text for b in row] for row in reply.reply_markup.inline_keyboard] if reply.reply_markup else []


def make_settings(**overrides) -> Settings:
    values = dict(bot_token=TOKEN, booking_api_base_url="http://mock-api", booking_api_key="test-key",
                  config_dir=ROOT / "config", cache_ttl_seconds=30, rate_limit_per_minute=100,
                  support_url="https://example.com/help", timezone="America/Toronto")
    values.update(overrides)
    return Settings(_env_file=None, **values)


async def make_harness(settings: Settings, api) -> Harness:
    provider = build_provider(settings, transport=httpx.ASGITransport(app=api))
    ctx = build_context(settings, provider=provider)
    session = RecordingSession()
    bot = Bot(TOKEN, session=session, default=DefaultBotProperties(parse_mode="HTML"))
    return Harness(build_dispatcher(ctx), bot, session, api, ctx)


@pytest.fixture
def api():
    return create_app(api_key="test-key", latency_ms=0, slow_seconds=10)


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture
async def harness(settings, api):
    h = await make_harness(settings, api)
    yield h
    await h.ctx.service.provider.aclose()
