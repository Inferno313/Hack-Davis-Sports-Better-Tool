from __future__ import annotations

from datetime import date as Date

from fastapi import APIRouter, HTTPException, Query

from daybreak.agent.orchestrator import DaybreakAgent
from daybreak.agent.schemas import AgentQuery, AgentReply, Briefing
from daybreak.config import get_settings
from daybreak.storage.db import BriefingStore

router = APIRouter()


@router.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@router.get("/config/client")
async def client_config() -> dict:
    """Everything the frontend needs to schedule its local alarm — the server is the
    single source of truth for briefing time / timezone, so the schedule can change
    (e.g. via env var) without redeploying the frontend."""
    settings = get_settings()
    return {"briefing_time": settings.briefing_time, "timezone": settings.daybreak_tz}


@router.get("/briefing/today", response_model=Briefing)
async def briefing_today(force: bool = Query(default=False)) -> Briefing:
    agent = DaybreakAgent()
    try:
        return await agent.get_or_generate_briefing(Date.today(), force=force)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/briefing/{for_date}", response_model=Briefing)
async def briefing_for_date(for_date: Date) -> Briefing:
    briefing = BriefingStore().get(for_date)
    if briefing is None:
        raise HTTPException(status_code=404, detail=f"No briefing generated for {for_date}")
    return briefing


@router.post("/agent/query", response_model=AgentReply)
async def agent_query(query: AgentQuery) -> AgentReply:
    agent = DaybreakAgent()
    briefing = BriefingStore().get(query.briefing_date or Date.today())
    try:
        return await agent.answer_followup(query.question, briefing)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
