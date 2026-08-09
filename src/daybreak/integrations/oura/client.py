"""Thin async client for the real Oura Cloud API v2.

Docs: https://cloud.ouraring.com/v2/docs
Auth: a personal access token minted at https://cloud.ouraring.com/personal-access-tokens,
sent as `Authorization: Bearer <token>`.

This module only knows how to talk to Oura and shape the response into our own
SleepSummary schema. It has no idea it's being called from an MCP server or an
agent — that separation is what lets us swap the transport (direct call vs.
MCP tool vs. some future queue) without touching this code.
"""

from __future__ import annotations

from datetime import date as Date
from datetime import timedelta

import httpx

from daybreak.agent.schemas import SleepSummary
from daybreak.config import get_settings
from daybreak.integrations.oura import mock_data


class OuraAuthError(RuntimeError):
    """Raised when OURA_PERSONAL_ACCESS_TOKEN is missing or rejected by the API."""


class OuraClient:
    def __init__(self, token: str | None = None, base_url: str | None = None) -> None:
        settings = get_settings()
        self.mock_mode = settings.mock_mode
        self.token = token or settings.oura_token
        self.base_url = base_url or settings.oura_api_base
        if not self.mock_mode and not self.token:
            raise OuraAuthError(
                "OURA_PERSONAL_ACCESS_TOKEN is not set. Get one at "
                "https://cloud.ouraring.com/personal-access-tokens, or set "
                "DAYBREAK_MOCK=true to run against synthetic data."
            )

    async def _get(self, path: str, params: dict) -> dict:
        headers = {"Authorization": f"Bearer {self.token}"}
        async with httpx.AsyncClient(base_url=self.base_url, timeout=15) as client:
            resp = await client.get(path, params=params, headers=headers)
            if resp.status_code == 401:
                raise OuraAuthError("Oura rejected the personal access token (401).")
            resp.raise_for_status()
            return resp.json()

    async def get_daily_sleep(self, start: Date, end: Date) -> list[dict]:
        if self.mock_mode:
            return mock_data.daily_sleep(start, end)
        data = await self._get(
            "/usercollection/daily_sleep",
            {"start_date": start.isoformat(), "end_date": end.isoformat()},
        )
        return data.get("data", [])

    async def get_sleep_periods(self, start: Date, end: Date) -> list[dict]:
        """Detailed sleep period records — total/deep/REM durations, efficiency, HR, HRV."""
        if self.mock_mode:
            return mock_data.sleep_periods(start, end)
        data = await self._get(
            "/usercollection/sleep",
            {"start_date": start.isoformat(), "end_date": end.isoformat()},
        )
        return data.get("data", [])

    async def get_daily_readiness(self, start: Date, end: Date) -> list[dict]:
        if self.mock_mode:
            return mock_data.daily_readiness(start, end)
        data = await self._get(
            "/usercollection/daily_readiness",
            {"start_date": start.isoformat(), "end_date": end.isoformat()},
        )
        return data.get("data", [])

    async def get_daily_activity(self, start: Date, end: Date) -> list[dict]:
        if self.mock_mode:
            return mock_data.daily_activity(start, end)
        data = await self._get(
            "/usercollection/daily_activity",
            {"start_date": start.isoformat(), "end_date": end.isoformat()},
        )
        return data.get("data", [])

    async def get_sleep_summary(self, for_date: Date) -> SleepSummary:
        """The one call most consumers actually want: last night's sleep, distilled."""
        # Oura tags a night's sleep with the date the sleep *period ended* on, i.e. the
        # morning of `for_date`. Query a small window so we're robust to that.
        start = for_date - timedelta(days=1)
        end = for_date

        sleep_days, periods, readiness = await self._gather(start, end)

        sleep_today = _latest_for_date(sleep_days, for_date)
        period_today = _latest_for_date(periods, for_date)
        readiness_today = _latest_for_date(readiness, for_date)

        total_sleep_s = (period_today or {}).get("total_sleep_duration")
        deep_s = (period_today or {}).get("deep_sleep_duration")
        rem_s = (period_today or {}).get("rem_sleep_duration")
        efficiency = (period_today or {}).get("efficiency")
        hrv = (period_today or {}).get("average_hrv")
        rhr = (period_today or {}).get("average_heart_rate")

        return SleepSummary(
            date=for_date,
            total_sleep_hours=round((total_sleep_s or 0) / 3600, 2),
            sleep_score=(sleep_today or {}).get("score"),
            readiness_score=(readiness_today or {}).get("score"),
            hrv_avg_ms=hrv,
            resting_heart_rate=rhr,
            deep_sleep_hours=round(deep_s / 3600, 2) if deep_s else None,
            rem_sleep_hours=round(rem_s / 3600, 2) if rem_s else None,
            efficiency_pct=efficiency,
        )

    async def _gather(self, start: Date, end: Date) -> tuple[list[dict], list[dict], list[dict]]:
        import asyncio

        return await asyncio.gather(
            self.get_daily_sleep(start, end),
            self.get_sleep_periods(start, end),
            self.get_daily_readiness(start, end),
        )


def _latest_for_date(records: list[dict], for_date: Date) -> dict | None:
    matches = [r for r in records if r.get("day") == for_date.isoformat()]
    return matches[-1] if matches else (records[-1] if records else None)
