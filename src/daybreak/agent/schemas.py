"""Shared data contracts between the agent, storage layer, and API.

These are the shapes the LLM is asked to fill in (via structured tool output)
and the shapes the frontend renders/speaks. Keeping them in one module means
the orchestrator, the DB layer, and the API routes can't drift apart.
"""

from __future__ import annotations

from datetime import date as Date
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class Intensity(str, Enum):
    REST = "rest"
    LIGHT = "light"
    MODERATE = "moderate"
    HARD = "hard"


class SleepSummary(BaseModel):
    date: Date
    total_sleep_hours: float
    sleep_score: int | None = None
    readiness_score: int | None = None
    hrv_avg_ms: float | None = None
    resting_heart_rate: float | None = None
    deep_sleep_hours: float | None = None
    rem_sleep_hours: float | None = None
    efficiency_pct: float | None = None
    notes: str = ""


class CalendarEvent(BaseModel):
    title: str
    start: str  # ISO8601, kept as string so it round-trips through the MCP tool boundary cleanly
    end: str
    location: str | None = None
    all_day: bool = False


class TaskItem(BaseModel):
    title: str
    category: Literal["fitness", "work", "project", "recovery", "personal"] = "personal"
    priority: Literal["low", "medium", "high"] = "medium"
    suggested_time: str | None = None  # e.g. "7:00 AM" — advisory, not a calendar write
    rationale: str = ""


class ProjectCarryOver(BaseModel):
    project_name: str
    next_step: str
    due_context: str | None = None


class BriefingDraft(BaseModel):
    """Everything the LLM produces for a Briefing except the date, which the
    orchestrator supplies itself. Its JSON schema is handed to Claude directly
    as the `submit_briefing` tool's input schema — one definition, no drift
    between "what we ask for" and "what we parse back"."""

    sleep: SleepSummary
    recommended_training_intensity: Intensity
    training_rationale: str
    calendar_events: list[CalendarEvent] = Field(default_factory=list)
    tasks: list[TaskItem] = Field(default_factory=list)
    project_carry_over: list[ProjectCarryOver] = Field(default_factory=list)
    headline: str  # one-sentence summary, spoken first
    spoken_script: str  # the full text the browser TTS reads aloud


class Briefing(BriefingDraft):
    """The full output of one morning's analysis — persisted and served as-is."""

    date: Date


class AgentQuery(BaseModel):
    """An ad-hoc voice/text follow-up question after the morning briefing."""

    question: str
    briefing_date: Date | None = None  # defaults to today if omitted


class AgentReply(BaseModel):
    answer: str
