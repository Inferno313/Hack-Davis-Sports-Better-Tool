"""MCP server exposing the user's calendar as tools.

Backed by whichever CalendarProvider is configured (Apple CalDAV by default,
Google Calendar as a swap-in). Run standalone with:

    daybreak-calendar-mcp
"""

from __future__ import annotations

from datetime import date as Date
from datetime import datetime, timedelta

from mcp.server.fastmcp import FastMCP

from daybreak.integrations.calendar.base import get_calendar_provider

mcp = FastMCP("daybreak-calendar")


def _parse(d: str | None, default: Date) -> Date:
    return datetime.strptime(d, "%Y-%m-%d").date() if d else default


@mcp.tool()
async def get_events(for_date: str | None = None) -> str:
    """Get all calendar events for a given day (title, start, end, location).

    Args:
        for_date: ISO date (YYYY-MM-DD). Defaults to today.
    """
    provider = get_calendar_provider()
    target = _parse(for_date, Date.today())
    events = await provider.get_events(target)
    return "[" + ", ".join(e.model_dump_json() for e in events) + "]"


@mcp.tool()
async def get_upcoming(days: int = 3) -> str:
    """Get calendar events for the next N days starting today, to spot project
    deadlines or commitments that should shape today's plan.

    Args:
        days: how many days ahead to look, including today. Defaults to 3.
    """
    provider = get_calendar_provider()
    today = Date.today()
    all_events = []
    for i in range(days):
        day = today + timedelta(days=i)
        events = await provider.get_events(day)
        all_events.append({"date": day.isoformat(), "events": [e.model_dump() for e in events]})
    import json

    return json.dumps(all_events, default=str)


def run() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    run()
