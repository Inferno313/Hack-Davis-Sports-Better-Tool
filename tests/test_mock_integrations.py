from datetime import date

import pytest

from daybreak.agent.schemas import Briefing, BriefingDraft, Intensity, SleepSummary
from daybreak.integrations.calendar.mock_provider import MockCalendarProvider
from daybreak.integrations.oura.client import OuraClient


@pytest.mark.asyncio
async def test_oura_mock_sleep_summary():
    client = OuraClient()
    summary = await client.get_sleep_summary(date(2026, 8, 9))
    assert summary.total_sleep_hours > 0
    assert summary.sleep_score == 78
    assert summary.readiness_score == 82


@pytest.mark.asyncio
async def test_mock_calendar_provider_returns_events():
    provider = MockCalendarProvider()
    events = await provider.get_events(date(2026, 8, 9))
    titles = [e.title for e in events]
    assert "Morning Run" in titles
    assert "Gym — Upper Body" in titles


def test_briefing_round_trips_through_json():
    draft = BriefingDraft(
        sleep=SleepSummary(date=date(2026, 8, 9), total_sleep_hours=7.25, sleep_score=78),
        recommended_training_intensity=Intensity.MODERATE,
        training_rationale="Solid recovery, readiness is good.",
        headline="You slept well — moderate training is on for today.",
        spoken_script="Good morning. You slept seven hours and fifteen minutes...",
    )
    briefing = Briefing(date=date(2026, 8, 9), **draft.model_dump())
    restored = Briefing.model_validate_json(briefing.model_dump_json())
    assert restored == briefing
