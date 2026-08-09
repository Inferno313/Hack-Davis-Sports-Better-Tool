"""MCP server exposing Oura sleep/readiness/activity data as tools.

Run standalone (stdio transport) with:

    daybreak-oura-mcp

The agent orchestrator spawns this as a subprocess and talks to it over MCP,
so the LLM decides what data it actually needs rather than us hard-coding a
fixed payload into every prompt. Any future integration follows the same
pattern: a plain client module + a thin MCP wrapper like this one.
"""

from __future__ import annotations

import json
from datetime import date as Date
from datetime import datetime, timedelta

from mcp.server.fastmcp import FastMCP

from daybreak.integrations.oura.client import OuraClient

mcp = FastMCP("daybreak-oura")


def _parse(d: str | None, default: Date) -> Date:
    return datetime.strptime(d, "%Y-%m-%d").date() if d else default


@mcp.tool()
async def get_sleep_summary(for_date: str | None = None) -> str:
    """Get a distilled summary of one night's sleep: total/deep/REM hours,
    sleep score, readiness score, HRV, and resting heart rate.

    Args:
        for_date: ISO date (YYYY-MM-DD) the sleep period ended on. Defaults to today.
    """
    client = OuraClient()
    target = _parse(for_date, Date.today())
    summary = await client.get_sleep_summary(target)
    return summary.model_dump_json()


@mcp.tool()
async def get_sleep_trend(days: int = 7) -> str:
    """Get daily sleep scores and readiness scores for the last N days, to spot trends
    (e.g. accumulating sleep debt) rather than judging a single night in isolation.

    Args:
        days: how many days back to look, including today. Defaults to 7.
    """
    client = OuraClient()
    end = Date.today()
    start = end - timedelta(days=days - 1)
    sleep_days = await client.get_daily_sleep(start, end)
    readiness_days = await client.get_daily_readiness(start, end)
    return json.dumps({"sleep": sleep_days, "readiness": readiness_days})


@mcp.tool()
async def get_activity(for_date: str | None = None) -> str:
    """Get yesterday's/today's activity data: activity score, active calories, steps.
    Useful for judging whether the body is carrying fatigue from prior-day training.

    Args:
        for_date: ISO date (YYYY-MM-DD). Defaults to today.
    """
    client = OuraClient()
    target = _parse(for_date, Date.today())
    activity = await client.get_daily_activity(target, target)
    return json.dumps(activity)


def run() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    run()
