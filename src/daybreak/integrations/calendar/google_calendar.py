"""Google Calendar provider — the drop-in alternative to Apple CalDAV.

Requires a Google Cloud OAuth client (Desktop app type) with the Calendar API
enabled, and a one-time interactive auth to produce a stored token:
https://developers.google.com/calendar/api/quickstart/python

Switch to this provider by setting DAYBREAK_CALENDAR_PROVIDER=google.
"""

from __future__ import annotations

import asyncio
from datetime import date as Date
from datetime import datetime, time, timedelta
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from daybreak.agent.schemas import CalendarEvent
from daybreak.config import get_settings
from daybreak.integrations.calendar.base import CalendarProvider

SCOPES = ["https://www.googleapis.com/auth/calendar.readonly"]


class GoogleCalendarProvider(CalendarProvider):
    def __init__(self) -> None:
        settings = get_settings()
        self._secrets_file = settings.google_oauth_client_secrets_file
        self._token_file = settings.google_oauth_token_file

    async def get_events(self, for_date: Date) -> list[CalendarEvent]:
        return await asyncio.to_thread(self._get_events_sync, for_date)

    def _get_events_sync(self, for_date: Date) -> list[CalendarEvent]:
        creds = self._load_credentials()
        service = build("calendar", "v3", credentials=creds)

        start = datetime.combine(for_date, time.min).isoformat() + "Z"
        end = datetime.combine(for_date + timedelta(days=1), time.min).isoformat() + "Z"

        result = (
            service.events()
            .list(
                calendarId="primary",
                timeMin=start,
                timeMax=end,
                singleEvents=True,
                orderBy="startTime",
            )
            .execute()
        )

        events: list[CalendarEvent] = []
        for item in result.get("items", []):
            start_info = item.get("start", {})
            end_info = item.get("end", {})
            all_day = "date" in start_info and "dateTime" not in start_info
            events.append(
                CalendarEvent(
                    title=item.get("summary", "Untitled event"),
                    start=start_info.get("dateTime") or start_info.get("date"),
                    end=end_info.get("dateTime") or end_info.get("date"),
                    location=item.get("location"),
                    all_day=all_day,
                )
            )
        return events

    def _load_credentials(self) -> Credentials:
        token_path = Path(self._token_file)
        creds: Credentials | None = None
        if token_path.exists():
            creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                flow = InstalledAppFlow.from_client_secrets_file(self._secrets_file, SCOPES)
                creds = flow.run_local_server(port=0)
            token_path.parent.mkdir(parents=True, exist_ok=True)
            token_path.write_text(creds.to_json())
        return creds
