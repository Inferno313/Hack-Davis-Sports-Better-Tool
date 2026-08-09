"""Provider-agnostic calendar interface.

The agent and MCP server only ever talk to `CalendarProvider`. Apple CalDAV is
the default (per user's own calendar), Google Calendar is a drop-in
alternative — swapping is a one-line config change (`DAYBREAK_CALENDAR_PROVIDER`),
not a code change. Add a new provider by implementing this interface and
registering it in `get_calendar_provider()`.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date as Date

from daybreak.agent.schemas import CalendarEvent


class CalendarProvider(ABC):
    @abstractmethod
    async def get_events(self, for_date: Date) -> list[CalendarEvent]:
        """Return all events on the user's calendar(s) for the given day."""


def get_calendar_provider() -> CalendarProvider:
    from daybreak.config import get_settings

    settings = get_settings()
    if settings.mock_mode:
        from daybreak.integrations.calendar.mock_provider import MockCalendarProvider

        return MockCalendarProvider()
    if settings.calendar_provider == "apple":
        from daybreak.integrations.calendar.apple_caldav import AppleCalDAVProvider

        return AppleCalDAVProvider()
    if settings.calendar_provider == "google":
        from daybreak.integrations.calendar.google_calendar import GoogleCalendarProvider

        return GoogleCalendarProvider()
    raise ValueError(f"Unknown calendar provider: {settings.calendar_provider}")
