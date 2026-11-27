# Booking Status Bot for Telegram — admin guide

Customers open the bot, send their booking reference (on its own or inside a sentence such as
*"is BK-48213 still on for Friday?"*) and get the live status, date, time, location and recent changes
from your booking system, usually in a fraction of a second and never later than 3 seconds.

* Wrong, unknown or repeated references get a polite answer with **Try again** and **Contact support** buttons.
* If your booking API is slow or down, the customer still gets a friendly reply within 2.5 seconds.
* It only checks bookings: no sales messages, no recommendations.
* English and French replies, chosen automatically from the customer's Telegram language.
* Secrets live only in `.env`. Wording, intents and the API field mapping live in three YAML files you can edit.

---

## 1. Run it (10 minutes)

You need a server or computer with **Docker** (Docker Desktop, or Docker Engine + Compose plugin on Linux).

1. **Create the bot in Telegram.** Open **@BotFather**, send `/newbot`, choose a name and a username.
   BotFather replies with a token like `123456789:AA...`. Keep it secret.
2. **Configure.** In this folder:
   ```bash
   cp .env.example .env
   nano .env          # paste the token into BOT_TOKEN=
   ```
3. **Start it — one command:**
   ```bash
   docker compose up -d
   ```
4. **Try it.** Open your bot in Telegram, press **Start** and send one of the demo references:

   | Reference | What you'll see |
   |---|---|
   | `BK-48213` | Confirmed, with a recent time change |
   | `BK-51870` | Pending confirmation |
   | `BK-23094` | Cancelled |
   | `BK-67402` | Rescheduled |
   | `BK-30177` | Two bookings under one reference: the bot asks which one |
   | `BK-99999` | Not found: retry / support |
   | `BK-40800` | Booking API too slow: friendly answer after 2.5 s |
   | `BK-50300` | Booking API down (HTTP 503): retried once, then a friendly answer |

Out of the box the bot talks to the bundled **mock booking API**, so you can test before connecting your real system.

Useful commands:

```bash
docker compose logs -f bot      # live log
docker compose restart bot      # apply edits to config/*.yaml or .env
docker compose down             # stop
docker compose up -d --build    # after updating the code
```

## 2. Connect your real booking API

1. In `.env` set:
   ```ini
   BOOKING_API_BASE_URL=https://api.your-booking-system.com
   BOOKING_API_KEY=your-api-key
   BOOKING_API_AUTH_HEADER=Authorization      # or X-Api-Key, ...
   BOOKING_API_AUTH_SCHEME=Bearer             # leave empty if the key is sent as-is
   ```
   and delete the line `COMPOSE_PROFILES=demo` (this stops the mock API from starting).
2. In `config/booking_api.yaml`, set the lookup path and tell the bot which fields in your API's JSON hold the
   status, start time, location and change history. Dotted paths reach nested values (`location.name`).
   Your status values are translated to the bot's badges in `status_map`.
3. Check the connection **without Telegram**:
   ```bash
   docker compose run --rm bot python -m bot selftest A-REAL-REFERENCE
   ```
   Output against the demo API:
   ```text
   Booking Status Bot · self-test
     booking API http://mock-api:8080 (key set) · timeout 2.5s · retries 1 · cache 30s · AI fallback off
     lookup BK-48213 -> 1 booking(s) in 87 ms
       status   confirmed (API value 'CONFIRMED')
       when     Fri, Dec 4, 2026 · 7:00 PM
       where    Harbourfront · Room 2, 2nd floor
       changes  2
     ✓ API connection and field mapping look good
   ```
4. `docker compose up -d` — done.

If your system is not a JSON REST API (SOAP, a database, a booking platform SDK), only one small class has to be
written: anything with an `async find(reference, timeout)` method that returns bookings (`bot/provider.py`).

## 3. Environment variables (`.env`)

| Variable | Default | What it does |
|---|---|---|
| `BOT_TOKEN` | — (required) | Token from @BotFather |
| `BOOKING_API_BASE_URL` | `http://mock-api:8080` | Base URL of your booking API |
| `BOOKING_API_KEY` | empty | API key / token for your booking API |
| `BOOKING_API_AUTH_HEADER` | `Authorization` | Header that carries the key |
| `BOOKING_API_AUTH_SCHEME` | `Bearer` | Prefix before the key (empty = key only) |
| `BOOKING_API_TIMEOUT` | `2.5` | Hard time budget per lookup in seconds, retry included |
| `BOOKING_API_RETRIES` | `1` | Retries on connection errors and 5xx answers |
| `REFERENCE_PATTERN` | `[A-Z]{2,4}-?\d{4,8}` | What a booking reference looks like (regular expression) |
| `REFERENCE_EXAMPLE` | `BK-12345` | Example shown to customers |
| `CACHE_TTL_SECONDS` | `30` | A repeated reference within this time is answered from cache |
| `RATE_LIMIT_PER_MINUTE` | `20` | Messages per customer per minute (stops floods and reference guessing) |
| `SUPPORT_URL` | empty | Where **Contact support** leads: `https://t.me/YourSupport`, a help page or `mailto:` |
| `DEFAULT_LANGUAGE` | `en` | Language for customers whose Telegram language has no translation |
| `TIMEZONE` | `America/Toronto` | Time zone used to show dates and times |
| `LOG_LEVEL` | `INFO` | `DEBUG` for more detail |
| `LLM_FALLBACK` | `false` | Optional AI help for unclear messages (see section 5) |
| `ANTHROPIC_API_KEY` | empty | Only needed when `LLM_FALLBACK=true` |
| `LLM_MODEL` / `LLM_TIMEOUT` | `claude-opus-5-5` / `2.0` | AI model and its time limit |
| `TELEGRAM_API_BASE_URL` | empty | Only for a self-hosted Telegram Bot API server |
| `CONFIG_DIR` | `config` | Folder with the YAML files |
| `COMPOSE_PROFILES` | `demo` | `demo` also starts the mock API; remove when your API is connected |

## 4. Change what the bot says, or teach it new phrases

* **Wording:** `config/messages.yaml` (English and French). Telegram HTML is allowed: `<b>`, `<i>`, `<code>`.
  Add a language by copying the `en:` block under a new code such as `es:`.
* **Intents:** `config/intents.yaml`. A message that contains a booking reference is always looked up first;
  otherwise keywords decide the reply. To add an intent:
  ```yaml
  opening_hours:
    keywords: [opening hours, open today, when are you open]
    reply: opening_hours          # a key you add in messages.yaml
    buttons: [support]            # optional
  ```
  Keywords ignore capitals and accents, and single words tolerate small typos ("suport").

Apply changes with `docker compose restart bot` (the config folder is mounted, no rebuild needed).

## 5. Optional AI fallback

With `LLM_FALLBACK=true` and an `ANTHROPIC_API_KEY`, messages the keyword rules don't understand are classified by
Claude (default model `claude-opus-5-5`, low effort, 2-second limit, server-side refusal fallback enabled).
The model may only return an intent name or a reference it found. It never writes the answer, so booking facts
always come from your API. If the AI is slow or unavailable, the bot uses its normal reply.

## 6. Deploying to a server

Any small Linux VM works (1 vCPU / 1 GB RAM is plenty: DigitalOcean, Hetzner, AWS Lightsail, OVH, your own server).
The bot uses long polling, so **no domain, SSL certificate or open port is needed**.

```bash
# on a fresh Ubuntu server
curl -fsSL https://get.docker.com | sh
git clone <your repository> booking-status-bot && cd booking-status-bot   # or copy the folder with scp
cp .env.example .env && nano .env
docker compose up -d
```

`restart: unless-stopped` brings the bot back after crashes and reboots. Logs are rotated (3 × 10 MB).

## 7. Tests

```bash
pip install -r requirements-dev.txt && python -m pytest -q      # 41 tests, about 7 seconds
make e2e                                                         # full offline run in Docker, see below
```

`make e2e` starts the real bot container against a Telegram Bot API emulator and the mock booking API, plays
12 scenarios (reference in a sentence, plain reference, invalid then unknown reference, the same reference twice,
two bookings under one reference, a hanging API, refresh, API down, support, out-of-scope, French, and 8 customers
sending the same reference at once) and fails if any reply is wrong or slower than 3 seconds. Latest results: `reports/`.

## 8. Troubleshooting

| Symptom | Fix |
|---|---|
| `Configuration error - check your .env file: BOT_TOKEN ...` | Paste the full token from @BotFather into `.env` |
| `TelegramUnauthorizedError` in the log | The token was revoked or mistyped: get a new one with `/token` in @BotFather |
| `TelegramConflictError` | The same token runs somewhere else: stop the other copy |
| Customers get "booking system isn't responding" | `docker compose logs bot` shows the reason; run the self-test; check `BOOKING_API_BASE_URL` and the firewall |
| `booking API rejected our credentials (HTTP 401)` | Check `BOOKING_API_KEY`, `BOOKING_API_AUTH_HEADER`, `BOOKING_API_AUTH_SCHEME` |
| Valid references are reported as "doesn't look like a reference" | Adjust `REFERENCE_PATTERN` |
| Wrong date or time shown | Check `TIMEZONE` and the `starts_at` / `date` + `time` mapping |

## 9. Security notes

* Secrets only in `.env` (git-ignored and excluded from the Docker image); a test fails if a token or key is committed.
* The container runs as an unprivileged user; the bot opens no network ports.
* Booking references are masked in logs (`BK-48***`); no conversation data is stored.
* Per-customer rate limit against floods and reference guessing.
* All text from customers is HTML-escaped before it is echoed back.

## 10. Project layout

```text
bot/            the bot: handlers, booking service (cache, de-duplication, time budget), API adapter, intents
config/         messages.yaml · intents.yaml · booking_api.yaml   <- the files you edit
mock_api/       demo booking API with sample bookings
tests/          41 automated tests (pytest)
e2e/            offline end-to-end run: Bot API emulator + scenario runner
reports/        latest test and end-to-end results
Dockerfile · docker-compose.yml · .env.example · Makefile
```
