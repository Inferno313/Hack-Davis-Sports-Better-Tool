"""Apple/iCloud Calendar via CalDAV.

iCloud speaks standard CalDAV, so no Apple-specific SDK is needed — just an
app-specific password (never your real Apple ID password):
https://support.apple.com/en-us/102654

Set APPLE_ICLOUD_ID / APPLE_ICLOUD_APP_PASSWORD in .env. This provider reads
across every calendar in the account (personal, work, shared) and merges
events for the requested day.
"""

from __future__ import annotations

import asyncio
from datetime import date as Date
from datetime import datetime, time, timedelta

import caldav

from daybreak.agent.schemas import CalendarEvent
from daybreak.config import get_settings
from daybreak.integrations.calendar.base import CalendarProvider


class AppleCalDAVError(RuntimeError):
    pass


class AppleCalDAVProvider(CalendarProvider):
    def __init__(self) -> None:
        settings = get_settings()
        if not settings.apple_icloud_id or not settings.apple_icloud_app_password:
            raise AppleCalDAVError(
                "APPLE_ICLOUD_ID / APPLE_ICLOUD_APP_PASSWORD are not set. Generate an "
                "app-specific password at appleid.apple.com, or set "
                "DAYBREAK_CALENDAR_PROVIDER=google / DAYBREAK_MOCK=true."
            )
        self._url = settings.apple_icloud_caldav_url
        self._username = settings.apple_icloud_id
        self._password = settings.apple_icloud_app_password

    async def get_events(self, for_date: Date) -> list[CalendarEvent]:
        # python-caldav is synchronous; run it off the event loop so it doesn't
        # block FastAPI/the agent's async tool loop.
        return await asyncio.to_thread(self._get_events_sync, for_date)

    def _get_events_sync(self, for_date: Date) -> list[CalendarEvent]:
        client = caldav.DAVClient(url=self._url, username=self._username, password=self._password)
        principal = client.principal()

        start = datetime.combine(for_date, time.min)
        end = datetime.combine(for_date + timedelta(days=1), time.min)

        events: list[CalendarEvent] = []
        for calendar in principal.calendars():
            try:
                results = calendar.date_search(start=start, end=end, expand=True)
            except Exception:
                # Some shared/read-only calendars reject expand=True; retry without it.
                results = calendar.date_search(start=start, end=end)
            for event in results:
                events.extend(_to_calendar_events(event))
        return events


def _to_calendar_events(event: caldav.Event) -> list[CalendarEvent]:
    out: list[CalendarEvent] = []
    for component in event.icalendar_instance.walk("VEVENT"):
        dtstart = component.get("dtstart")
        dtend = component.get("dtend")
        if dtstart is None:
            continue
        start_val = dtstart.dt
        all_day = not isinstance(start_val, datetime)
        end_val = dtend.dt if dtend is not None else start_val

        out.append(
            CalendarEvent(
                title=str(component.get("summary", "Untitled event")),
                start=start_val.isoformat(),
                end=end_val.isoformat(),
                location=str(component.get("location")) if component.get("location") else None,
                all_day=all_day,
            )
        )
    return out
