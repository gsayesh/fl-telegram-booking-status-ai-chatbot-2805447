"""Plays real customer conversations against the running bot and records exactly what it answers.

    python -m e2e.run_e2e --emulator http://localhost:8081 --mock-api http://localhost:8080 --out e2e/out

Writes transcript.json (every reply as sent, buttons, timings) and prints a pass/fail summary with response times.
Exit code 0 only when every scenario passed and every reply arrived within 3 seconds.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx

SLA_MS = 3000
SCENARIOS = [
    {"id": "valid", "title": "Greeting + reference in a sentence",
     "steps": [("say", "/start", "Hi Maya!"), ("say", "Hi! Is my booking bk-48213 still on for Friday?", "Confirmed")]},
    {"id": "plain", "title": "Plain reference (pending)", "steps": [("say", "BK-51870", "Pending confirmation")]},
    {"id": "invalid", "title": "Invalid, retry, unknown reference",
     "steps": [("say", "12345", "doesn't look like a booking reference"), ("tap", "↩️ Try again", "send me the booking reference"),
               ("say", "BK-99999", "couldn't find a booking")]},
    {"id": "duplicate", "title": "Same reference twice",
     "steps": [("say", "BK-23094", "Cancelled"), ("say", "BK-23094", "Same as your last check")]},
    {"id": "multiple", "title": "Two bookings, customer picks one",
     "steps": [("say", "BK-30177", "2 bookings"), ("tap", "Sat, Dec 12", "Group booking, day 2")]},
    {"id": "pick_then_slow_api", "title": "Two bookings, then API hangs",
     "steps": [("say", "BK-30177", "2 bookings"), ("say", "BK-40800", "isn't responding")]},
    {"id": "refresh", "title": "Rescheduled + Refresh button",
     "steps": [("say", "BK-67402", "Rescheduled"), ("tap", "🔄 Refresh", "Rescheduled")]},
    {"id": "outage", "title": "Booking API down (HTTP 503)", "steps": [("say", "BK-50300", "isn't responding")]},
    {"id": "support", "title": "Asks for a real person", "steps": [("say", "Can I talk to a real person?", "support team")]},
    {"id": "out_of_scope", "title": "Sales question (out of scope)",
     "steps": [("say", "Can you recommend something new to book?", "only check the status")]},
    {"id": "french", "title": "French-speaking customer", "lang": "fr", "name": "Élodie",
     "steps": [("say", "Bonjour", "Bonjour Élodie"), ("say", "BK-48213", "Confirmée")]},
]


def buttons(message: dict) -> list[list[dict]]:
    markup = message.get("reply_markup") or {}
    return [[{k: b[k] for k in ("text", "url", "callback_data") if k in b} for b in row]
            for row in markup.get("inline_keyboard", [])]


async def api_calls(api: httpx.AsyncClient) -> int:
    return (await api.get("/_stats")).json()["total"]


async def run_scenario(client: httpx.AsyncClient, api: httpx.AsyncClient, index: int, sc: dict, tz: ZoneInfo) -> dict:
    user = {"user_id": 1000 + index, "first_name": sc.get("name", "Maya"), "language_code": sc.get("lang", "en")}
    chat_id, last_bot_message, steps, ok = user["user_id"], None, [], True
    for kind, value, expect in sc["steps"]:
        calls_before = await api_calls(api)
        if kind == "say":
            pushed = (await client.post("/_e2e/say", json={**user, "text": value})).json()
        else:
            button = next(b for row in buttons(last_bot_message) for b in row if b["text"].startswith(value))
            pushed = (await client.post("/_e2e/tap", json={**user, "message_id": last_bot_message["message_id"],
                                                            "data": button["callback_data"]})).json()
        res = await client.get("/_e2e/replies", params={"after": pushed["after"], "chat_id": chat_id}, timeout=15)
        body = res.json()
        reply = body["replies"][0] if body["replies"] else None
        latency = round((reply["at"] - pushed["at"]) * 1000) if reply else None
        text = reply["data"].get("text", "") if reply else ""
        api_used = await api_calls(api) > calls_before
        passed = bool(reply) and expect in text and latency is not None and latency < SLA_MS
        ok &= passed
        if reply:
            last_bot_message = reply["message"]
        steps.append({"customer": {"kind": kind, "text": value},
                      "bot": {"method": reply["method"] if reply else None, "html": text,
                              "buttons": buttons(reply["message"]) if reply else [], "toasts": body.get("toasts", []),
                              "typing": body.get("typing", False)},
                      "latency_ms": latency, "booking_api_called": api_used, "expect": expect, "passed": passed,
                      "time": datetime.now(tz).strftime("%-I:%M %p")})
    return {"id": sc["id"], "title": sc["title"], "language": user["language_code"], "first_name": user["first_name"],
            "passed": ok, "steps": steps}


async def burst(client: httpx.AsyncClient, api: httpx.AsyncClient) -> dict:
    """8 customers send the same reference at the same moment: one booking-API call must serve them all."""
    before = (await api.get("/_stats")).json()["calls"].get("BK-11802", 0)
    pushed = await asyncio.gather(*(client.post("/_e2e/say", json={"user_id": 5000 + i, "text": "BK-11802"}) for i in range(8)))
    replies = await asyncio.gather(*(client.get("/_e2e/replies", params={"after": p.json()["after"], "chat_id": 5000 + i},
                                                timeout=15) for i, p in enumerate(pushed)))
    after = (await api.get("/_stats")).json()["calls"].get("BK-11802", 0)
    answered = sum(1 for r in replies if r.json()["replies"] and "Completed" in r.json()["replies"][0]["data"]["text"])
    return {"customers": 8, "answered": answered, "booking_api_calls": after - before, "passed": answered == 8 and after - before == 1}


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--emulator", default="http://localhost:8081")
    ap.add_argument("--mock-api", default="http://localhost:8080")
    ap.add_argument("--out", default="e2e/out")
    ap.add_argument("--timezone", default="America/Toronto")
    args = ap.parse_args()
    tz = ZoneInfo(args.timezone)
    async with httpx.AsyncClient(base_url=args.emulator, timeout=20) as client, \
            httpx.AsyncClient(base_url=args.mock_api, timeout=5) as api:
        for _ in range(60):  # wait until the bot is polling
            try:
                if (await client.get("/health")).status_code == 200 and (await api.get("/health")).status_code == 200:
                    break
            except httpx.TransportError:
                pass
            await asyncio.sleep(0.5)
        warm = (await client.post("/_e2e/say", json={"user_id": 999, "text": "/start"})).json()  # first update after start-up
        await client.get("/_e2e/replies", params={"after": warm["after"], "chat_id": 999}, timeout=15)
        results = [await run_scenario(client, api, i, sc, tz) for i, sc in enumerate(SCENARIOS)]
        crowd = await burst(client, api)

    latencies = [s["latency_ms"] for r in results for s in r["steps"] if s["latency_ms"] is not None]
    fresh = [s["latency_ms"] for r in results for s in r["steps"]
             if s["booking_api_called"] and "BK-40800" not in s["customer"]["text"] and r["id"] != "outage"]  # answered from the booking API
    q = statistics.quantiles(latencies, n=20)
    stats = {"replies": len(latencies), "p50_ms": round(statistics.median(latencies)), "p95_ms": round(q[18]),
             "api_lookups": len(fresh), "api_p50_ms": round(statistics.median(fresh)), "api_max_ms": max(fresh),
             "max_ms": max(latencies), "sla_ms": SLA_MS, "all_under_sla": max(latencies) < SLA_MS}
    passed = sum(r["passed"] for r in results) + int(crowd["passed"])
    total = len(results) + 1
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    report = {"generated_at": datetime.now(tz).isoformat(timespec="seconds"), "passed": passed, "total": total,
              "stats": stats, "burst": crowd, "scenarios": results}
    (out / "transcript.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print("E2E · real bot process  <->  Telegram Bot API emulator  <->  mock booking API")
    for r in results:
        worst = max(s["latency_ms"] or 0 for s in r["steps"])
        print(f"  {'PASS' if r['passed'] else 'FAIL'}  {r['title']:<35} {worst:>5} ms")
    print(f"  {'PASS' if crowd['passed'] else 'FAIL'}  8 customers, same ref, same moment  "
          f"{crowd['booking_api_calls']} API call")
    print(f"{passed}/{total} scenarios passed · {stats['replies']} replies")
    print(f"slowest reply {stats['max_ms']} ms (limit {SLA_MS} ms)")
    print(f"API lookups: {stats['api_lookups']} · median {stats['api_p50_ms']} ms · slowest {stats['api_max_ms']} ms")
    return 0 if passed == total and stats["all_under_sla"] else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
