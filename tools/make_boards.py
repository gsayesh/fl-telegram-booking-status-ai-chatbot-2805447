"""Builds the contest boards and the showcase page from the bot's real end-to-end output.

    python build/tools/make_boards.py
Reads  build/booking-status-bot/reports/transcript.json, e2e-docker.log, pytest.txt
Writes build/entries/entry-1.html (hero), build/entries/entry-1-detail.html (board), build/index.html
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

from tg_ui import FONTS, conversation, css, phone

BUILD = Path(__file__).resolve().parents[1]
PROJECT = BUILD / "booking-status-bot"
T = json.loads((PROJECT / "reports" / "transcript.json").read_text(encoding="utf-8"))
LOG = (PROJECT / "reports" / "e2e-docker.log").read_text(encoding="utf-8").splitlines()
N_TESTS = int(re.search(r"(\d+) passed", (PROJECT / "reports" / "pytest.txt").read_text(encoding="utf-8")).group(1))
SC = {s["id"]: s for s in T["scenarios"]}
STATS = T["stats"]
CLOCK = SC["valid"]["steps"][0]["time"].split(" ")[0]
WORST = f"{STATS['max_ms'] / 1000:.2f} s"


def clock(steps: list[dict]) -> str:
    return steps[-1]["time"].split(" ")[0]


def ms(step: dict) -> str:
    v = step["latency_ms"]
    return f"{v / 1000:.2f} s" if v >= 1000 else f"{v} ms"


def esc(s: str) -> str:
    return html.escape(s)


# ------------------------------------------------------------------ terminal: real Docker E2E log lines
def _e2e_body(line: str) -> str | None:
    body = line.split("|", 1)[1].strip()
    if body.startswith("E2E"):
        return None
    body = esc(body)
    body = body.replace("PASS", '<span class="ok b">PASS</span>').replace("FAIL", '<span class="bad b">FAIL</span>')
    body = re.sub(r"(\d+ ms|\d+/\d+|1 API call)", r'<span class="num">\1</span>', body)
    if any(k in body for k in ("scenarios passed", "slowest reply", "API lookups")):
        body = f'<span class="sum">{body}</span>'
    return f'<span class="e1">e2e-1 |</span> {body}'


def terminal_lines(*, containers: bool, lookups: int, command: bool) -> list[str]:
    out = ['<span class="pr">~/booking-status-bot $</span> <span class="cm">make e2e</span>']
    if command:
        out += ['<span class="dim">docker compose -f docker-compose.yml -f e2e/compose.e2e.yml \\</span>',
                '<span class="dim">    up --build --abort-on-container-exit --exit-code-from e2e</span>']
    shown = 0
    for raw in LOG:
        line = re.sub(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} ", "", raw).rstrip()
        m = re.match(r"\s*Container (booking-status-bot-(mock-api|tg-emulator|bot)-1) (Healthy|Started)", line)
        if m:
            if containers and (m.group(3) == "Healthy" or m.group(2) == "bot"):
                out.append(f' <span class="dim">Container</span> {esc(m.group(1)):<33} <span class="ok">{m.group(3)}</span>')
            continue
        if line.startswith("bot-1") and " ready " in line:
            out.append('<span class="b1">bot-1 |</span> Booking Status Bot @booking_status_demo_bot <span class="ok">ready</span>')
        elif line.startswith("bot-1") and "found in" in line and shown < lookups:
            shown += 1
            body = re.sub(r"(\d+ ms)", r'<span class="num">\1</span>', esc(line.split("·", 1)[1].strip()))
            out.append(f'<span class="b1">bot-1 |</span> {body}')
        elif line.startswith("e2e-1") and "|" in line:
            body = _e2e_body(line)
            if body:
                out.append(body)
    return out


TERM_CSS = """
.term{background:#0b121d;border-radius:14px;box-shadow:0 0 0 1px rgba(255,255,255,.08),0 30px 60px rgba(0,0,0,.42);overflow:hidden;position:relative}
.term .bar{height:38px;display:flex;align-items:center;gap:8px;padding:0 16px;background:#151e2c;border-bottom:1px solid rgba(255,255,255,.06)}
.term .bar i{width:12px;height:12px;border-radius:50%;display:block;flex:none}
.term .bar span{position:absolute;left:0;right:0;text-align:center;font:500 13px/38px 'JetBrains Mono',monospace;color:#7d8da3;top:0}
.term pre{margin:0;padding:14px 18px;font:400 14px/1.62 'JetBrains Mono',monospace;color:#c8d3e1;white-space:pre;overflow:hidden}
.term .pr{color:#7ee787}.term .cm{color:#fff;font-weight:700}.term .dim{color:#6f8096}.term .ok{color:#4ade80}.term .bad{color:#f87171}
.term .b{font-weight:700}.term .num{color:#fbbf24}.term .b1{color:#5cc8f0}.term .e1{color:#b69cff}.term .sum{color:#fff;font-weight:700}
"""


def term(title: str, lines: list[str], style: str = "") -> str:
    return (f'<div class="term" style="{style}"><div class="bar"><i style="background:#ff5f57"></i><i style="background:#febc2e"></i>'
            f'<i style="background:#28c840"></i><span>{esc(title)}</span></div><pre>' + "\n".join(lines) + "</pre></div>")


# ------------------------------------------------------------------ hero (thumbnail image)
def hero() -> str:
    lines = terminal_lines(containers=True, lookups=2, command=True)
    chat = conversation(SC["valid"]["steps"], day=False)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Booking-status bot for Telegram</title>{FONTS}<style>
html,body{{margin:0;width:1600px;height:1200px;overflow:hidden}}
body{{background:radial-gradient(1100px 820px at 40% 46%,#1d3858 0%,#11233b 48%,#0a1424 100%);position:relative;font-family:Manrope,sans-serif}}
body::before{{content:"";position:absolute;inset:0;background:radial-gradient(640px 120px at 30% 98%,rgba(0,0,0,.5),transparent 70%)}}
{css()}{TERM_CSS}
.term-wrap{{position:absolute;left:700px;top:248px;width:800px;height:700px;transform:perspective(2400px) rotateY(-12deg);transform-origin:0 50%}}
.term-wrap .term{{height:100%}}
.term-wrap pre{{font-size:15px;line-height:1.66;padding:20px 18px 18px 62px}}
.term-wrap .bar{{padding-left:52px}}
.hero-ph{{position:absolute;left:222px;top:62px;filter:drop-shadow(0 50px 70px rgba(0,0,0,.55)) drop-shadow(0 12px 18px rgba(0,0,0,.35))}}
</style></head><body>
<div class="term-wrap">{term("booking-status-bot — make e2e", lines)}</div>
<div class="hero-ph">{phone(chat, clock=clock(SC["valid"]["steps"]), k=1.225)}</div>
</body></html>"""


# ------------------------------------------------------------------ detail board
PHONES = [
    ("valid", False, "Real-time status",
     "Greets the customer, finds the reference inside a sentence and returns status, date, time, location and changes.",
     lambda st: f"{ms(st[1])} · live booking-API lookup", ""),
    ("invalid", True, "Invalid or unknown",
     "A malformed reference never reaches the API. An unknown one gets Try again + Contact support.",
     lambda st: f"bad format: no API call · unknown: {ms(st[2])}", ""),
    ("duplicate", False, "Same reference twice",
     "The repeat comes from a 30-second cache, marked “no changes since …”. Only one booking-API call.",
     lambda st: f"2nd answer {ms(st[1])} · 1 API call in total", ""),
    ("pick_then_slow_api", True, "Two bookings · slow API",
     "The customer picks the right booking. A hanging API still gets a polite answer, not silence.",
     lambda st: f"API hangs → answered in {ms(st[1])}", "am"),
]

CRITERIA = [
    ("Returns correct data within 3 seconds",
     f"Median <b>{STATS['api_p50_ms']} ms</b> with a booking-API call. A hard 2.5 s budget answers even a hanging API in <b>{WORST}</b>."),
    ("Invalid or duplicate references: no crash",
     "Malformed, unknown, repeated, two bookings per reference, API down and a forced exception are all answered."),
    ("Secrets stored outside the codebase",
     "Token and API key live only in <code>.env</code>, git- and Docker-ignored. A test fails if a key is committed."),
    ("Runs with one command",
     "<code>docker compose up -d</code> starts the bot and the demo API: non-root, auto-restart, rotated logs."),
]

RECEIVE = ["Python 3.12 source (aiogram 3)", "Dockerfile + docker-compose", "Mock booking API", f"{N_TESTS} tests + Docker E2E suite",
           "Admin README", "Hand-off call on Freelancer"]

BOARD_CSS = """
*{box-sizing:border-box}
html,body{margin:0;width:1600px;height:2000px;overflow:hidden}
body{background:#eef2f6;font-family:Manrope,sans-serif;color:#122033;position:relative}
.hdr{position:absolute;left:0;top:0;width:1600px;height:330px;background:radial-gradient(900px 500px at 25% 0%,#1d3858 0%,#0f2036 55%,#0b1828 100%);color:#fff}
.eyebrow{font:500 14px/1 'JetBrains Mono',monospace;letter-spacing:.16em;text-transform:uppercase}
.hl{position:absolute;left:80px;top:60px;width:840px;display:flex;flex-direction:column}
.hl .eyebrow{color:#7fbbe9;margin-bottom:22px}
.hl h1{margin:0 0 18px;font-size:54px;line-height:1.08;font-weight:800;letter-spacing:-1.4px}
.hl p{margin:0;font-size:19px;line-height:1.55;color:#b9c8d8}
.stats{position:absolute;left:972px;top:56px;width:548px;display:grid;grid-template-columns:1fr 1fr;gap:14px}
.stat{height:112px;border-radius:16px;background:rgba(255,255,255,.06);box-shadow:inset 0 0 0 1px rgba(255,255,255,.1);padding:17px 20px}
.stat b{display:block;font-size:36px;line-height:1;font-weight:800;letter-spacing:-.8px}
.stat span{display:block;margin-top:9px;font-size:14px;line-height:1.32;color:#a9bbcf}
.stat.g b{color:#5be39a}
.sec{position:absolute;left:80px;right:80px;display:flex;align-items:baseline;justify-content:space-between}
.sec .eyebrow{color:#2a7fc4}
.sec em{font-style:normal;font-size:15px;color:#5f7186}
.cols{position:absolute;left:50px;top:412px;width:1500px;display:flex;justify-content:space-between}
.col{width:345px;display:flex;flex-direction:column;align-items:center}
.cap{width:345px;height:120px;padding:0 4px}
.cap h3{margin:0;display:flex;align-items:center;gap:12px;font-size:22px;font-weight:800;letter-spacing:-.4px;white-space:nowrap}
.cap h3 i{flex:none;width:30px;height:30px;border-radius:50%;background:#122033;color:#fff;font:700 15px/30px 'JetBrains Mono',monospace;text-align:center;font-style:normal}
.cap p{margin:9px 0 0;font-size:15px;line-height:1.47;color:#4c5e73}
.chip{display:inline-block;margin-top:20px;font:600 13px/1 'JetBrains Mono',monospace;padding:7px 11px;border-radius:8px;background:#dcf3e5;color:#11733f;white-space:nowrap}
.chip.am{background:#fff0d6;color:#8a5300}
.cols .ph{filter:drop-shadow(0 26px 30px rgba(16,32,51,.22)) drop-shadow(0 4px 8px rgba(16,32,51,.18))}
.card{position:absolute;top:1318px;height:552px;background:#fff;border-radius:20px;box-shadow:0 1px 0 rgba(16,32,51,.04),0 10px 30px rgba(16,32,51,.08);padding:26px 26px}
.card h4{margin:0 0 16px;font:700 13px/1 'JetBrains Mono',monospace;letter-spacing:.14em;text-transform:uppercase;color:#2a7fc4}
.node{border-radius:14px;padding:9px 16px;background:#f3f6f9;box-shadow:inset 0 0 0 1px #dfe6ee}
.node b{display:block;font-size:16px;font-weight:800}
.node > span{display:block;font-size:13.5px;line-height:1.4;color:#56687c;margin-top:2px}
.node.bot{background:#0f2036;box-shadow:none;color:#fff;padding:12px 16px 13px}
.node.bot > span{color:#a9bbcf}
.node.bot ul{margin:9px 0 0;padding:0;list-style:none;display:grid;grid-template-columns:1fr 1fr;gap:6px}
.node.bot li{font-size:12.5px;line-height:1.3;padding:6px 9px;border-radius:8px;background:rgba(255,255,255,.08);color:#dce6f1}
.node.bot li.ai{grid-column:1/3;background:none;box-shadow:inset 0 0 0 1px rgba(255,255,255,.22);border-radius:8px;color:#b9c8d8}
.node.api{background:#e6f4eb;box-shadow:inset 0 0 0 1px #bfe3cc}
.arrow{height:29px;display:flex;align-items:center;gap:12px;padding-left:26px;font:500 12px/1.3 'JetBrains Mono',monospace;color:#56687c}
.arrow::before{content:"";flex:none;width:2px;height:100%;background:#9fb4ca}
.files{margin-top:14px;padding-top:12px;border-top:1px solid #e6ecf2;font-size:13.5px;color:#56687c}
.files div{display:flex;flex-wrap:nowrap;gap:5px;margin-top:8px}
.files code{font:500 11.6px/1 'JetBrains Mono',monospace;background:#eef2f6;border-radius:6px;padding:6px 7px;color:#122033}
.crit{display:flex;gap:14px;padding:14px 0;border-top:1px solid #e6ecf2}
.crit:first-of-type{border-top:0;padding-top:2px}
.crit .ck{flex:none;width:28px;height:28px;border-radius:50%;background:#22a35a;display:flex;align-items:center;justify-content:center}
.crit strong{display:block;font-size:16.5px;line-height:1.3;font-weight:800;letter-spacing:-.2px}
.crit p{margin:5px 0 0;font-size:14.2px;line-height:1.5;color:#4c5e73}
.crit p b{color:#122033}
.crit code,.mono{font-family:'JetBrains Mono',monospace;font-size:.9em;background:#eef2f6;border-radius:5px;padding:1px 5px;color:#122033}
.cmdline{display:flex;align-items:center;gap:12px;padding:15px 18px;border-radius:12px;background:#0f2036;color:#fff;font:500 18px/1 'JetBrains Mono',monospace}
.cmdline span{color:#7ee787}
.proofnote{position:absolute;left:26px;right:26px;bottom:24px;padding-top:14px;border-top:1px solid #e6ecf2;font-size:13.5px;line-height:1.45;color:#56687c}
.cmdnote{margin:10px 0 14px;font-size:13.5px;color:#56687c}
.rcv{position:absolute;left:50px;top:1896px;width:1500px;height:64px;border-radius:16px;background:#0f2036;display:flex;align-items:center;gap:22px;padding:0 26px;color:#fff}
.rcv .eyebrow{color:#7fbbe9;font-size:12.5px;white-space:nowrap}
.rcv ul{margin:0;padding:0;list-style:none;display:flex;gap:10px;flex-wrap:nowrap}
.rcv li{font-size:14.5px;font-weight:600;padding:8px 12px;border-radius:10px;background:rgba(255,255,255,.08);white-space:nowrap}
"""


def detail() -> str:
    cols = []
    for idx, (sid, day, title, desc, chip, tone) in enumerate(PHONES, 1):
        steps = SC[sid]["steps"]
        chat = conversation(steps, day=day)
        cols.append(f'<div class="col"><div class="cap"><h3><i>{idx}</i>{esc(title)}</h3><p>{esc(desc)}</p></div>'
                    f'{phone(chat, clock=clock(steps), k=0.8)}<span class="chip {tone}">{esc(chip(steps))}</span></div>')
    tick = ('<div class="ck"><svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="#fff" stroke-width="2.6" '
            'stroke-linecap="round" stroke-linejoin="round"><path d="M3 8.5l3.2 3L13 4.5"/></svg></div>')
    crit = "".join(f'<div class="crit">{tick}<div><strong>{esc(t)}</strong><p>{d}</p></div></div>' for t, d in CRITERIA)
    lines = terminal_lines(containers=False, lookups=0, command=False)
    rcv = "".join(f"<li>{esc(x)}</li>" for x in RECEIVE)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Booking-status bot · presentation board</title>{FONTS}<style>
{css()}{TERM_CSS}{BOARD_CSS}
.card .term pre{{font-size:12px;line-height:1.62;padding:12px 14px}}
</style></head><body>
<div class="hdr">
  <div class="hl">
    <div class="eyebrow">Telegram bot · Python 3.12 · aiogram 3 · Docker Compose</div>
    <h1>Booking status in one message.</h1>
    <p>Greets the customer, finds the booking reference (even inside a sentence), checks your booking API and replies with status, date, time, location and recent changes. Wrong references get a polite retry and a way to reach support.</p>
  </div>
  <div class="stats">
    <div class="stat g"><b>{T['passed']}/{T['total']}</b><span>end-to-end chats passed,<br>real bot running in Docker</span></div>
    <div class="stat"><b>{N_TESTS}</b><span>automated tests<br>passing (pytest)</span></div>
    <div class="stat"><b>{STATS['api_p50_ms']} ms</b><span>median reply that includes<br>a booking-API lookup</span></div>
    <div class="stat"><b>{WORST}</b><span>worst case, booking API<br>hangs (limit 3 s)</span></div>
  </div>
</div>
<div class="sec" style="top:370px"><span class="eyebrow">The bot’s real replies</span><em>Text and buttons are the exact output of the end-to-end run, shown in a Telegram-style frame</em></div>
<div class="cols">{''.join(cols)}</div>

<div class="card" style="left:50px;width:470px">
  <h4>How it fits together</h4>
  <div class="node"><b>Customer in Telegram</b><span>English or French, from the app language</span></div>
  <div class="arrow">Bot API · long polling, no open ports</div>
  <div class="node bot"><b>Bot container</b><span>aiogram 3 · Python 3.12 · non-root user</span>
    <ul><li>Reference found in free text, typo-tolerant intents</li><li>30 s cache · one API call per reference</li>
    <li>Per-user rate limit · masked logs</li><li>Global error handler: never goes silent</li>
    <li class="ai">Optional Claude AI fallback for unclear messages · off by default</li></ul></div>
  <div class="arrow">HTTPS · key from .env · 2.5 s budget · 1 retry</div>
  <div class="node api"><b>Your booking system API</b><span>fields mapped in booking_api.yaml, no code changes</span></div>
  <div class="files">What you edit, without touching code:<div><code>.env</code><code>messages.yaml</code><code>intents.yaml</code><code>booking_api.yaml</code></div></div>
</div>
<div class="card" style="left:548px;width:520px">
  <h4>One command</h4>
  <div class="cmdline"><span>$</span> docker compose up -d</div>
  <div class="cmdnote">Proof run below: real bot container + Bot API emulator + mock API.</div>
  {term("make e2e · real output", lines, "height:384px")}
</div>
<div class="card" style="left:1096px;width:454px">
  <h4>Acceptance criteria</h4>
  {crit}
  <div class="proofnote">Checked by {N_TESTS} pytest tests and the {T['total']}-scenario Docker run; logs in <span class="mono">reports/</span>.</div>
</div>
<div class="rcv"><span class="eyebrow">On award you receive</span><ul>{rcv}</ul></div>
</body></html>"""


# ------------------------------------------------------------------ index.html (showcase page)
def index() -> str:
    demo = [("BK-48213", "✅ Confirmed · Fri, Dec 4, 2026 · 7:00 PM · Harbourfront · time changed 6:30 → 7:00 PM"),
            ("BK-51870", "⏳ Pending confirmation"), ("BK-23094", "❌ Cancelled · refund issued"),
            ("BK-67402", "🔁 Rescheduled · moved to Sun, Dec 6"), ("BK-30177", "Two bookings under one reference: the customer picks one"),
            ("BK-99999", "Not found: Try again / Contact support"), ("12345", "Not a reference: polite retry, no API call"),
            ("BK-40800", "Booking API hangs: friendly reply after 2.5 s"), ("BK-50300", "Booking API returns 503: retried once, then a friendly reply"),
            ("Hi! Is bk-48213 still on for Friday?", "Reference found inside the sentence"), ("Bonjour", "French greeting (Telegram language)")]
    rows = "".join(f"<tr><td><code>{esc(a)}</code></td><td>{esc(b)}</td></tr>" for a, b in demo)
    phones = "".join(
        f'<figure><figcaption>{esc(SC[s]["title"])}</figcaption>{phone(conversation(SC[s]["steps"], day=d), clock=clock(SC[s]["steps"]), k=0.74)}</figure>'
        for s, d in (("valid", False), ("invalid", True), ("duplicate", False), ("pick_then_slow_api", True), ("refresh", True), ("french", True)))
    lines = terminal_lines(containers=True, lookups=3, command=True)
    crit = "".join(f"<li><b>{esc(t)}</b><br>{d}</li>" for t, d in CRITERIA)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Booking Status Bot for Telegram</title>{FONTS}<style>
{css()}{TERM_CSS}
*{{box-sizing:border-box}} body{{margin:0;background:#eef2f6;color:#122033;font-family:Manrope,sans-serif}}
header{{background:radial-gradient(900px 500px at 25% 0%,#1d3858 0%,#0f2036 55%,#0b1828 100%);color:#fff;padding:64px 6vw 56px}}
header small{{font:500 13px/1 'JetBrains Mono',monospace;letter-spacing:.16em;text-transform:uppercase;color:#7fbbe9}}
header h1{{font-size:clamp(34px,5vw,58px);line-height:1.05;letter-spacing:-1.4px;margin:14px 0 16px;max-width:900px}}
header p{{font-size:19px;line-height:1.6;color:#b9c8d8;max-width:860px;margin:0}}
.kpis{{display:flex;flex-wrap:wrap;gap:14px;margin-top:30px}} .kpis div{{padding:14px 18px;border-radius:14px;background:rgba(255,255,255,.07)}}
.kpis b{{display:block;font-size:28px}} .kpis span{{font-size:14px;color:#a9bbcf}}
main{{padding:30px 6vw 80px;max-width:1500px}} h2{{font:700 13px/1 'JetBrains Mono',monospace;letter-spacing:.16em;text-transform:uppercase;color:#2a7fc4;margin:52px 0 18px}}
.phones{{display:flex;flex-wrap:wrap;gap:34px}} figure{{margin:0}} figcaption{{font-weight:700;font-size:16px;margin:0 0 12px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(440px,1fr));gap:24px;align-items:start}}
.box{{background:#fff;border-radius:18px;padding:24px 26px;box-shadow:0 10px 30px rgba(16,32,51,.08)}}
table{{width:100%;border-collapse:collapse;font-size:15px}} td{{padding:9px 12px 9px 0;border-top:1px solid #e6ecf2;vertical-align:top}}
code{{font-family:'JetBrains Mono',monospace;font-size:.9em;background:#eef2f6;border-radius:5px;padding:1px 5px}}
pre.cmd{{margin:0;background:#0f2036;color:#e6edf5;border-radius:14px;padding:18px 20px;font:14px/1.7 'JetBrains Mono',monospace;overflow:auto}}
.term pre{{font-size:12.5px}}
ul{{padding-left:20px;line-height:1.6;margin:0}} li{{margin-bottom:10px}}
</style></head><body>
<header><small>Telegram bot · Python 3.12 · aiogram 3 · Docker Compose</small>
<h1>Booking status in one message.</h1>
<p>A Telegram bot for your customers: it greets them, reads the booking reference (even inside a sentence), asks your booking system's API and answers with confirmation status, date, time, location and recent changes, well within 3 seconds. Invalid, unknown and repeated references get a polite answer with Try again and Contact support.</p>
<div class="kpis"><div><b>{T['passed']}/{T['total']}</b><span>end-to-end conversations passed</span></div><div><b>{N_TESTS}</b><span>automated tests</span></div>
<div><b>{STATS['api_p50_ms']} ms</b><span>median reply with a booking-API lookup</span></div><div><b>{WORST}</b><span>worst case (API hangs)</span></div></div></header>
<main>
<h2>Real conversations</h2>
<p>Every message below is the bot's exact output, recorded by the end-to-end run on {esc(T['generated_at'][:10])}: the real bot container, a Telegram Bot API emulator and the mock booking API.</p>
<div class="phones">{phones}</div>
<h2>Sample input → output</h2>
<div class="box"><table>{rows}</table></div>
<h2>Usage</h2>
<div class="grid"><pre class="cmd">cp .env.example .env        # paste BOT_TOKEN from @BotFather
docker compose up -d        # one command: bot + demo booking API
docker compose logs -f bot  # live log

# connect your real API: edit .env + config/booking_api.yaml, then
docker compose run --rm bot python -m bot selftest A-REAL-REFERENCE

python -m pytest -q         # {N_TESTS} tests
make e2e                    # offline end-to-end run in Docker</pre>
{term("make e2e · real output", lines)}</div>
<h2>Acceptance criteria</h2>
<div class="box"><ul>{crit}</ul></div>
</main></body></html>"""


if __name__ == "__main__":
    (BUILD / "entries").mkdir(exist_ok=True)
    (BUILD / "entries" / "entry-1.html").write_text(hero(), encoding="utf-8")
    (BUILD / "entries" / "entry-1-detail.html").write_text(detail(), encoding="utf-8")
    (BUILD / "index.html").write_text(index(), encoding="utf-8")
    print("wrote entry-1.html, entry-1-detail.html, index.html", CLOCK, STATS)
