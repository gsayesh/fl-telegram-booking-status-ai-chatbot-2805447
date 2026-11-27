"""End-to-end conversation tests: Telegram update in -> real handlers -> mock booking API -> reply out."""
from __future__ import annotations

import asyncio
import time

import pytest
from aiogram.methods import EditMessageText
from aiogram.types import Chat, Contact, Message

from .conftest import buttons, make_harness, make_settings


def flat(rows: list[list[str]]) -> list[str]:
    return [label for row in rows for label in row]


async def test_start_greets_customer_by_name_and_asks_for_reference(harness):
    [reply] = await harness.say("/start")
    assert "Hi Maya!" in reply.text
    assert "booking reference" in reply.text


async def test_valid_reference_returns_live_details_within_3_seconds(harness):
    started = time.perf_counter()
    [reply] = await harness.say("BK-48213")
    assert time.perf_counter() - started < 3.0
    for expected in ("Confirmed", "BK-48213", "Reservation for 4", "Fri, Dec 4, 2026", "7:00 PM",
                     "Harbourfront · Room 2, 2nd floor", "Recent changes", "Time changed from 6:30 PM to 7:00 PM"):
        assert expected in reply.text
    assert buttons(reply) == [["🔄 Refresh", "🔎 Check another"], ["💬 Contact support"]]


async def test_reference_inside_a_sentence_is_understood(harness):
    [reply] = await harness.say("Hi! Is my booking bk-48213 still on for Friday?")
    assert "Confirmed" in reply.text and "BK-48213" in reply.text


@pytest.mark.parametrize("text", ["12345", "BK-12", "#9981"])
async def test_invalid_reference_is_answered_gracefully_without_calling_the_api(harness, text):
    [reply] = await harness.say(text)
    assert "doesn't look like a booking reference" in reply.text
    assert buttons(reply) == [["↩️ Try again", "💬 Contact support"]]
    assert harness.api.state.calls.total() == 0


async def test_unknown_reference_invites_retry_or_support(harness):
    [reply] = await harness.say("BK-99999")
    assert "couldn't find a booking" in reply.text and "BK-99999" in reply.text
    assert buttons(reply) == [["↩️ Try again", "💬 Contact support"]]


async def test_duplicate_reference_is_answered_from_cache_with_no_changes_note(harness):
    await harness.say("BK-48213")
    [again] = await harness.say("BK-48213")
    assert "Same as your last check" in again.text and "Confirmed" in again.text
    assert harness.api.state.calls["BK-48213"] == 1


async def test_simultaneous_duplicates_share_one_api_call(harness):
    replies = await asyncio.gather(*(harness.say("BK-51870", uid=100 + i) for i in range(5)))
    assert all("Pending confirmation" in r[0].text for r in replies)
    assert harness.api.state.calls["BK-51870"] == 1


async def test_several_bookings_under_one_reference_offer_a_choice(harness):
    [reply] = await harness.say("BK-30177")
    assert "2 bookings" in reply.text
    assert flat(buttons(reply))[:2] == ["Sat, Dec 5 · 10:00 AM · Riverside", "Sat, Dec 12 · 10:00 AM · Riverside"]
    [card] = await harness.tap(harness.session.sent[-1], "Sat, Dec 12")
    assert isinstance(card, EditMessageText)
    assert "Group booking, day 2" in card.text and "Room changed from Studio B to Studio A" in card.text


async def test_api_timeout_gets_a_friendly_answer_within_3_seconds(harness):
    started = time.perf_counter()
    [reply] = await harness.say("BK-40800")
    elapsed = time.perf_counter() - started
    assert elapsed < 3.0, elapsed
    assert "isn't responding" in reply.text
    assert buttons(reply) == [["↩️ Try again", "💬 Contact support"]]


async def test_api_outage_is_retried_once_then_reported(harness):
    [reply] = await harness.say("BK-50300")
    assert "isn't responding" in reply.text
    assert harness.api.state.calls["BK-50300"] == 2


async def test_rejected_api_key_is_reported_not_crashed(api):
    h = await make_harness(make_settings(booking_api_key="wrong-key"), api)
    [reply] = await h.say("BK-48213")
    assert "isn't responding" in reply.text
    await h.ctx.service.provider.aclose()


async def test_unexpected_error_is_caught_and_bot_keeps_working(harness, monkeypatch):
    async def explode(*args, **kwargs):
        raise RuntimeError("database exploded")

    monkeypatch.setattr(harness.ctx.service, "lookup", explode)
    [apology] = await harness.say("BK-48213")
    assert "Sorry, something went wrong" in apology.text
    monkeypatch.undo()
    [card] = await harness.say("BK-48213")
    assert "Confirmed" in card.text


async def test_refresh_button_fetches_fresh_data(harness):
    await harness.say("BK-67402")
    harness.ctx.service.min_refresh_interval = 0
    [edited] = await harness.tap(harness.session.sent[-1], "🔄 Refresh")
    assert isinstance(edited, EditMessageText) and "Rescheduled" in edited.text
    assert harness.api.state.calls["BK-67402"] == 2


@pytest.mark.parametrize(("reference", "badge", "detail"), [
    ("BK-51870", "Pending confirmation", "Request received, awaiting confirmation"),
    ("BK-23094", "Cancelled", "Cancelled at your request, refund issued"),
    ("BK-67402", "Rescheduled", "Moved from Sat, Dec 5 to Sun, Dec 6"),
    ("BK-11802", "Completed", "No changes since it was booked"),
])
async def test_every_status_has_a_clear_badge(harness, reference, badge, detail):
    [reply] = await harness.say(reference)
    assert badge in reply.text and detail in reply.text


@pytest.mark.parametrize(("text", "expected"), [
    ("hello", "Hi Maya!"),
    ("how does this work?", "How it works"),
    ("can I talk to a real person?", "support team"),
    ("suport please", "support team"),
    ("thanks!", "You're welcome"),
    ("can you recommend a new booking?", "only check the status"),
    ("asdf qwerty", "I'm here to check booking status"),
])
async def test_intents_from_yaml(harness, text, expected):
    [reply] = await harness.say(text)
    assert expected in reply.text


async def test_french_speaking_customer_gets_french_replies(harness):
    [hello] = await harness.say("/start", lang="fr-CA")
    assert "Bonjour Maya" in hello.text
    [card] = await harness.say("BK-48213", lang="fr")
    assert "Confirmée" in card.text and "ven. 4 déc. 2026" in card.text and "19 h 00" in card.text


async def test_non_text_message_gets_guidance(harness):
    message = Message(message_id=1, date=0, chat=Chat(id=42, type="private"), from_user=harness.user(),
                      contact=Contact(phone_number="+10000000000", first_name="Maya"))
    [reply] = await harness.send(message)
    assert "as a text message" in reply.text


async def test_html_in_customer_name_is_escaped(harness):
    [reply] = await harness.say("/start", name="<b>Eve</b>")
    assert "&lt;b&gt;Eve&lt;/b&gt;" in reply.text


async def test_flooding_user_is_rate_limited(api):
    h = await make_harness(make_settings(rate_limit_per_minute=3), api)
    for _ in range(3):
        await h.say("BK-48213")
    [notice] = await h.say("BK-48213")
    assert "very quickly" in notice.text
    assert await h.say("BK-48213") == []  # dropped silently after one notice
    await h.ctx.service.provider.aclose()


async def test_p95_latency_with_realistic_api_delay_is_under_3_seconds():
    from mock_api.main import create_app

    api = create_app(api_key="test-key", latency_ms=150)
    h = await make_harness(make_settings(cache_ttl_seconds=0), api)
    timings = []
    for i in range(20):
        started = time.perf_counter()
        [reply] = await h.say("BK-48213", uid=500 + i)
        timings.append(time.perf_counter() - started)
        assert "Confirmed" in reply.text
    timings.sort()
    assert timings[int(len(timings) * 0.95) - 1] < 3.0
    await h.ctx.service.provider.aclose()
