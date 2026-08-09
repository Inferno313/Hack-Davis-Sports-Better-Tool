# Daybreak

An AI voice assistant that reads your real Oura sleep/readiness data and your
calendar every morning, reasons about what today should actually look like,
and speaks the plan to you at 5:45 AM — training intensity, the shape of your
schedule (run, gym, project time), and concrete tasks for the day.

This is architected as a standalone, long-lived agent — not a one-off script —
so new data sources and capabilities can be added without touching the core
loop.

## How it works

```
┌─────────────────┐        ┌──────────────────────┐
│  Oura Cloud API   │◄──── │  Oura MCP server       │
└─────────────────┘        │  (stdio, subprocess)   │
                            └───────────┬───────────┘
┌─────────────────┐        ┌───────────▼───────────┐        ┌────────────────┐
│ Apple iCloud       │◄─── │  Calendar MCP server   │◄─────►│  Agent           │
│ (CalDAV) / Google  │      │  (stdio, subprocess)   │       │  Orchestrator    │──► Claude
└─────────────────┘        └───────────────────────┘        │  (tool-use loop) │
                                                              └────────┬─────────┘
                                                                       │ structured Briefing
                                                              ┌────────▼─────────┐
                                                              │  SQLite storage   │
                                                              │  (briefings,      │
                                                              │  project carry-   │
                                                              │  over)            │
                                                              └────────┬─────────┘
                                                                       │
                                                              ┌────────▼─────────┐
                                                              │  FastAPI          │
                                                              │  /api/briefing    │
                                                              │  /api/agent/query │
                                                              └────────┬─────────┘
                                                                       │
                                                              ┌────────▼─────────┐
                                                              │  Browser frontend │
                                                              │  local 5:45am     │
                                                              │  alarm, Web       │
                                                              │  Speech API TTS/  │
                                                              │  STT              │
                                                              └───────────────────┘
```

**Data sources are MCP servers, not hard-coded API calls.** `daybreak-oura-mcp`
and `daybreak-calendar-mcp` are standalone [MCP](https://modelcontextprotocol.io)
servers exposing tools like `get_sleep_summary`, `get_sleep_trend`, and
`get_events`. The agent orchestrator spawns them as subprocesses and lets
Claude decide what data it actually needs each morning, rather than us
guessing and stuffing everything into every prompt. Adding a new data source
(nutrition, weather, a to-do app) means writing one new MCP server and
registering it in `agent/mcp_bridge.py` — the orchestrator, storage, and API
don't change.

**Calendar is provider-agnostic.** `integrations/calendar/base.py` defines a
`CalendarProvider` interface. Apple Calendar via iCloud CalDAV is the default;
Google Calendar is a complete alternative implementation. Switching is one
env var (`DAYBREAK_CALENDAR_PROVIDER`), not a code change.

**The agent produces one structured `Briefing`**, not free text — sleep
summary, recommended training intensity + rationale, today's calendar,
tasks, and any carried-over project next-steps, plus a `spoken_script` field
that's the actual text-to-speech script. That structured output is what gets
cached, persisted, and rendered — the spoken words are just one field on it.

**Delivery is entirely client-side.** There's no push infrastructure. The
browser front end (`frontend/`) asks the server what time the briefing is
due (`/api/config/client`), computes a local countdown in that timezone, and
fires an alarm via `setTimeout` that speaks the briefing with the Web Speech
API. A pinned/kiosk tab left open overnight (e.g. a bedside tablet) is the
whole "alarm clock." The same page also supports voice follow-up questions
(`SpeechRecognition` → `/api/agent/query` → spoken answer) — it's a two-way
assistant, not just a one-shot announcement.

**Project continuity persists across days.** The agent's `project_carry_over`
output is stored in SQLite; the next morning's prompt is given that list so
it can say "yesterday you were partway through X — here's today's next step"
instead of starting cold. This is what makes "continuing projects the next
day" actually work rather than being a one-off mention.

**A pre-warm scheduler avoids dead air.** APScheduler runs the agent loop a
few minutes before the configured briefing time so `/api/briefing/today` is
already cached by 5:45 — the browser doesn't sit through several seconds of
silent tool-calling before it can start speaking. This is a latency
optimization only; the frontend's own alarm is what actually decides when to
speak.

## Project layout

```
src/daybreak/
  config.py                  # all settings, env-driven
  agent/
    schemas.py                # Briefing / TaskItem / ProjectCarryOver / etc.
    prompts.py                 # system prompts
    mcp_bridge.py               # spawns MCP servers, bridges tools into Claude
    orchestrator.py              # the agent loop: gather data -> reason -> Briefing
  integrations/
    oura/
      client.py                 # real Oura Cloud API v2 client
      mock_data.py                # synthetic responses for DAYBREAK_MOCK=true
      mcp_server.py                # MCP tools: get_sleep_summary, get_sleep_trend, get_activity
    calendar/
      base.py                    # CalendarProvider interface + provider selection
      apple_caldav.py              # default: iCloud via CalDAV
      google_calendar.py            # alternative: Google Calendar API
      mock_provider.py               # synthetic events for DAYBREAK_MOCK=true
      mcp_server.py                   # MCP tools: get_events, get_upcoming
  storage/db.py               # SQLite: briefings cache + project carry-over
  scheduling/prewarm.py       # daily pre-generation ahead of briefing time
  api/routes.py                # /health, /config/client, /briefing/*, /agent/query
  main.py                       # FastAPI app
frontend/
  index.html, app.js, styles.css   # alarm scheduling + Web Speech API voice UI
tests/                          # mock-mode unit tests, no network/API key required
```

## Setup

Requires Python 3.11+.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
```

Fill in `.env`:

- `ANTHROPIC_API_KEY` — required for real briefings (get one at
  [console.anthropic.com](https://console.anthropic.com)).
- `OURA_PERSONAL_ACCESS_TOKEN` — from
  [cloud.ouraring.com/personal-access-tokens](https://cloud.ouraring.com/personal-access-tokens).
- `APPLE_ICLOUD_ID` / `APPLE_ICLOUD_APP_PASSWORD` — an
  [app-specific password](https://support.apple.com/en-us/102654) for your
  Apple ID (never your real password). To use Google Calendar instead, set
  `DAYBREAK_CALENDAR_PROVIDER=google` and follow the OAuth setup referenced
  in `google_calendar.py`.
- `DAYBREAK_BRIEFING_TIME` (default `05:45`) and `DAYBREAK_TZ`.

To try the whole pipeline without any of the above, set `DAYBREAK_MOCK=true`
(still requires `ANTHROPIC_API_KEY` for the agent's reasoning) — Oura and
calendar calls return realistic synthetic data instead of hitting real APIs.

### Run

```bash
daybreak-api
# or: uvicorn daybreak.main:app --reload
```

Then open `http://localhost:8000` — the frontend is served from the same app.
On first load it fetches the configured briefing time, arms a local alarm,
and will speak the briefing when it fires (or immediately, if today's alarm
time has already passed and nothing's played yet today).

You can also trigger it manually with the "Play Briefing" button, or hit the
API directly:

```bash
curl http://localhost:8000/api/briefing/today
```

### Tests

```bash
pytest
```

Tests run fully offline against the mock Oura/calendar data — no API keys
needed.

## Extending

- **New data source**: write a client module + a `FastMCP`-based
  `mcp_server.py` next to `integrations/oura` or `integrations/calendar`,
  then add it to `_SERVERS` in `agent/mcp_bridge.py`. The system prompt in
  `agent/prompts.py` may want a sentence on how to weigh the new signal.
- **New calendar provider**: implement `CalendarProvider` in
  `integrations/calendar/`, then add a branch in
  `integrations/calendar/base.py::get_calendar_provider`.
- **Change what a "briefing" contains**: edit `agent/schemas.py`
  (`BriefingDraft`/`Briefing`) — its JSON schema is handed to Claude directly
  as the `submit_briefing` tool, so the model's output shape and the API's
  response shape can never drift apart.
