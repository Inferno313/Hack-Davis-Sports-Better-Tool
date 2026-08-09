"""Synthetic Oura API responses, shaped exactly like the real v2 endpoints.

Used when DAYBREAK_MOCK=true so the full pipeline (MCP server -> agent ->
API -> frontend voice) can be built, demoed, and tested without a live
personal access token.
"""

from __future__ import annotations

from datetime import date as Date
from datetime import timedelta


def _dates(start: Date, end: Date) -> list[Date]:
    days = (end - start).days
    return [start + timedelta(days=i) for i in range(days + 1)]


def daily_sleep(start: Date, end: Date) -> list[dict]:
    return [{"id": f"mock-sleep-{d.isoformat()}", "day": d.isoformat(), "score": 78} for d in _dates(start, end)]


def sleep_periods(start: Date, end: Date) -> list[dict]:
    return [
        {
            "id": f"mock-period-{d.isoformat()}",
            "day": d.isoformat(),
            "total_sleep_duration": 26100,  # 7h15m
            "deep_sleep_duration": 5400,  # 1h30m
            "rem_sleep_duration": 6300,  # 1h45m
            "efficiency": 91,
            "average_hrv": 52.0,
            "average_heart_rate": 54.0,
        }
        for d in _dates(start, end)
    ]


def daily_readiness(start: Date, end: Date) -> list[dict]:
    return [{"id": f"mock-readiness-{d.isoformat()}", "day": d.isoformat(), "score": 82} for d in _dates(start, end)]


def daily_activity(start: Date, end: Date) -> list[dict]:
    return [
        {
            "id": f"mock-activity-{d.isoformat()}",
            "day": d.isoformat(),
            "score": 85,
            "active_calories": 480,
            "steps": 8200,
        }
        for d in _dates(start, end)
    ]
