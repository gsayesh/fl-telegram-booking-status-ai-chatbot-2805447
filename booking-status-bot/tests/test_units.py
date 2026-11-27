"""Unit tests: reference parsing, API field mapping, timeouts, intents, AI fallback and hand-off hygiene."""
from __future__ import annotations

import asyncio
import re
import time

import httpx
import pytest

from bot.config import Settings
from bot.models import Status
from bot.nlu import IntentEngine
from bot.provider import ApiMapping, BookingAPIError, RestBookingProvider
from bot.service import ReferenceParser

from .conftest import ROOT

PARSER = ReferenceParser(r"[A-Z]{2,4}-?\d{4,8}")


def test_reference_parser_normalizes_and_extracts():
    assert PARSER.normalize("  bk-48213 ") == "BK-48213"
    assert PARSER.normalize("#BK-48213") == "BK-48213"
    assert PARSER.normalize("12345") is None
    assert PARSER.extract("is bk-48213 still on? and BK-51870?") == ["BK-48213", "BK-51870"]
    assert PARSER.extract("order XBK-4821399999999") == []


async def test_field_mapping_reads_nested_fields_date_time_and_status_map():
    mapping = ApiMapping.from_dict({
        "lookup": {"path": "/reservations", "params": {"ref": "{reference}"}, "results": "reservation"},
        "fields": {"reference": "ref", "status": "state", "date": "day", "time": "at", "location": "venue.name",
                   "changes": "log"},
        "status_map": {"BOOKED": "confirmed"},
    })

    def api(request: httpx.Request) -> httpx.Response:
        assert request.url.params["ref"] == "X-1001"
        return httpx.Response(200, json={"reservation": {"ref": "X-1001", "state": "booked", "day": "2026-12-04",
                                                         "at": "19:00", "venue": {"name": "Hall"}, "log": ["Created"]}})

    provider = RestBookingProvider("http://api", mapping, transport=httpx.MockTransport(api))
    [booking] = await provider.find("X-1001", timeout=1)
    assert booking.status is Status.CONFIRMED and booking.raw_status == "booked"
    assert (booking.starts_at.day, booking.starts_at.hour) == (4, 19)
    assert booking.location == "Hall" and booking.changes[0].text == "Created"
    await provider.aclose()


async def test_api_key_is_sent_in_the_configured_header():
    seen = {}

    def api(request: httpx.Request) -> httpx.Response:
        seen.update(request.headers)
        return httpx.Response(404)

    provider = RestBookingProvider("http://api", ApiMapping(), api_key="s3cret", auth_header="X-Api-Key",
                                   auth_scheme="", transport=httpx.MockTransport(api))
    assert await provider.find("BK-1", timeout=1) == []
    assert seen["x-api-key"] == "s3cret"
    await provider.aclose()


async def test_a_hanging_api_never_blocks_longer_than_the_budget():
    async def api(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(5)
        return httpx.Response(200, json={})

    provider = RestBookingProvider("http://api", ApiMapping(), transport=httpx.MockTransport(api))
    started = time.perf_counter()
    with pytest.raises(BookingAPIError):
        await provider.find("BK-48213", timeout=0.5)
    assert time.perf_counter() - started < 0.7
    await provider.aclose()


async def test_connection_errors_are_retried_once():
    attempts = []

    def api(request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        if len(attempts) == 1:
            raise httpx.ConnectError("refused")
        return httpx.Response(200, json={"reference": "BK-1", "status": "PENDING"})

    provider = RestBookingProvider("http://api", ApiMapping(fields={"reference": "reference", "status": "status"}),
                                   retries=1, transport=httpx.MockTransport(api))
    [booking] = await provider.find("BK-1", timeout=2)
    assert booking.status is Status.PENDING and len(attempts) == 2
    await provider.aclose()


def test_keyword_intents_tolerate_typos_case_and_accents():
    from bot.config import load_yaml

    engine = IntentEngine.from_config(load_yaml(ROOT / "config" / "intents.yaml"), PARSER)
    assert engine.match("BONJOUR !")[0].name == "greeting"
    assert engine.match("comment ça marche ?")[0].name == "help"
    intent, via = engine.match("i need suport")
    assert intent.name == "support" and via == "fuzzy"


class FakeClassifier:
    def __init__(self, verdict):
        self.verdict, self.calls = verdict, 0

    async def classify(self, text):
        self.calls += 1
        return self.verdict


async def test_ai_fallback_only_runs_when_rules_do_not_understand():
    from bot.config import load_yaml

    data = load_yaml(ROOT / "config" / "intents.yaml")
    ai = FakeClassifier(("support", None))
    engine = IntentEngine.from_config(data, PARSER, classifier=ai)
    assert (await engine.understand("BK-48213")).kind == "lookup" and ai.calls == 0
    understood = await engine.understand("my table situation is a mess")
    assert understood.kind == "intent" and understood.intent.name == "support" and understood.via == "ai"
    ai_ref = IntentEngine.from_config(data, PARSER, classifier=FakeClassifier((None, "bk 48213")))
    found = await ai_ref.understand("the code from my email is bee kay four eight two one three")
    assert found.kind == "lookup" and found.reference == "BK-48213"


def test_ai_fallback_is_off_by_default():
    settings = Settings(_env_file=None, bot_token="123456:TEST-TOKEN")
    assert settings.llm_fallback is False


def test_no_secrets_are_committed():
    patterns = [re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b"),  # Telegram bot token
                re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}"),       # Anthropic key
                re.compile(r"(?i)(api[_-]?key|secret|password)\s*[:=]\s*['\"][A-Za-z0-9/+_-]{20,}['\"]")]
    skip = {".venv", "__pycache__", ".pytest_cache", "out"}
    for path in ROOT.rglob("*"):
        if path.is_file() and not skip & set(path.parts) and path.name != ".env" and path.suffix not in {".png", ".zip"}:
            text = path.read_text(encoding="utf-8", errors="ignore")
            for pattern in patterns:
                assert not pattern.search(text), f"possible secret in {path.relative_to(ROOT)}"
    assert ".env" in (ROOT / ".gitignore").read_text().split()
    assert ".env" in (ROOT / ".dockerignore").read_text().split()


def test_env_example_documents_every_setting():
    documented = (ROOT / ".env.example").read_text()
    missing = [name.upper() for name in Settings.model_fields if name.upper() not in documented]
    assert not missing, f"undocumented settings: {missing}"
