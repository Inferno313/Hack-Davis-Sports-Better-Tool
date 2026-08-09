"""Pre-generates the day's briefing a few minutes ahead of the configured
briefing time, so when the browser's client-side alarm fires and fetches
/api/briefing/today, it gets an instant, cached response instead of sitting
through the agent's tool-calling loop in silence before it can start speaking.

The browser alarm (frontend/app.js) remains the source of truth for *when*
the briefing is spoken — this is purely a latency optimization, and
/api/briefing/today still generates on demand if this job hasn't run yet
(e.g. right after a fresh deploy, or if the server restarted overnight).
"""

from __future__ import annotations

import logging
from datetime import date as Date
from datetime import datetime, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from daybreak.agent.orchestrator import DaybreakAgent
from daybreak.config import get_settings

logger = logging.getLogger("daybreak.prewarm")

_PREWARM_LEAD_MINUTES = 5


async def _prewarm_today() -> None:
    try:
        agent = DaybreakAgent()
        await agent.get_or_generate_briefing(Date.today(), force=True)
        logger.info("Pre-warmed briefing for %s", Date.today().isoformat())
    except Exception:
        logger.exception("Failed to pre-warm today's briefing; will fall back to on-demand generation")


def start_prewarm_scheduler() -> AsyncIOScheduler:
    settings = get_settings()
    hour, minute = (int(x) for x in settings.briefing_time.split(":"))
    lead = datetime(2000, 1, 1, hour, minute) - timedelta(minutes=_PREWARM_LEAD_MINUTES)

    scheduler = AsyncIOScheduler(timezone=settings.daybreak_tz)
    scheduler.add_job(
        _prewarm_today,
        trigger=CronTrigger(hour=lead.hour, minute=lead.minute),
        id="prewarm_daily_briefing",
        replace_existing=True,
    )
    scheduler.start()
    logger.info(
        "Briefing pre-warm scheduled daily at %02d:%02d %s (briefing time is %s)",
        lead.hour,
        lead.minute,
        settings.daybreak_tz,
        settings.briefing_time,
    )
    return scheduler
