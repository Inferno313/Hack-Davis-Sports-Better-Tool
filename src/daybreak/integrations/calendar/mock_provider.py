"""Synthetic calendar for DAYBREAK_MOCK=true demos — a plausible morning routine."""

from __future__ import annotations

from datetime import date as Date
from datetime import datetime, time

from daybreak.agent.schemas import CalendarEvent
from daybreak.integrations.calendar.base import CalendarProvider


class MockCalendarProvider(CalendarProvider):
    async def get_events(self, for_date: Date) -> list[CalendarEvent]:
        def at(hour: int, minute: int = 0) -> str:
            return datetime.combine(for_date, time(hour, minute)).isoformat()

        return [
            CalendarEvent(title="Morning Run", start=at(6, 30), end=at(7, 15)),
            CalendarEvent(title="Gym — Upper Body", start=at(17, 30), end=at(18, 30)),
            CalendarEvent(
                title="Project Sync: Sports Better Tool", start=at(11, 0), end=at(11, 30)
            ),
            CalendarEvent(title="Deep Work Block", start=at(13, 0), end=at(15, 0)),
        ]
