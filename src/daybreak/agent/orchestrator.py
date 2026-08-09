"""The agent loop: Claude + MCP tools -> a structured, spoken morning briefing.

This is the one place that ties data (Oura, calendar, project history) to
judgment (what should today actually look like). Everything upstream
(integrations) is dumb plumbing; everything downstream (API, frontend) just
renders what this module produces.
"""

from __future__ import annotations

from datetime import date as Date

from anthropic import AsyncAnthropic

from daybreak.agent.mcp_bridge import MCPToolBridge
from daybreak.agent.prompts import FOLLOWUP_SYSTEM_PROMPT, SYSTEM_PROMPT
from daybreak.agent.schemas import AgentReply, Briefing, BriefingDraft, ProjectCarryOver
from daybreak.config import get_settings
from daybreak.storage.db import BriefingStore, ProjectCarryOverStore

MAX_TURNS = 8
SUBMIT_TOOL_NAME = "submit_briefing"


class DaybreakAgent:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.client = AsyncAnthropic(api_key=self.settings.anthropic_api_key)
        self.briefings = BriefingStore()
        self.carry_over_store = ProjectCarryOverStore()

    async def get_or_generate_briefing(self, for_date: Date, force: bool = False) -> Briefing:
        if not force:
            cached = self.briefings.get(for_date)
            if cached is not None:
                return cached
        briefing = await self.generate_daily_briefing(for_date)
        self.briefings.save(briefing)
        return briefing

    async def generate_daily_briefing(self, for_date: Date) -> Briefing:
        open_carry_over = self.carry_over_store.get_open()

        async with MCPToolBridge() as bridge:
            tools = await bridge.list_tools()
            tools.append(_submit_briefing_tool())

            messages: list[dict] = [
                {"role": "user", "content": _user_prompt(for_date, open_carry_over)}
            ]

            for _ in range(MAX_TURNS):
                response = await self.client.messages.create(
                    model=self.settings.anthropic_model,
                    max_tokens=4096,
                    system=SYSTEM_PROMPT,
                    tools=tools,
                    messages=messages,
                )
                messages.append({"role": "assistant", "content": response.content})

                if response.stop_reason != "tool_use":
                    raise RuntimeError(
                        "Agent stopped without submitting a briefing "
                        f"(stop_reason={response.stop_reason!r}). Last text: "
                        f"{_extract_text(response.content)!r}"
                    )

                tool_results = []
                for block in response.content:
                    if block.type != "tool_use":
                        continue
                    if block.name == SUBMIT_TOOL_NAME:
                        draft = BriefingDraft.model_validate(block.input)
                        briefing = Briefing(date=for_date, **draft.model_dump())
                        self.carry_over_store.resolve_all()
                        self.carry_over_store.save_all(for_date, briefing.project_carry_over)
                        return briefing
                    result_text = await bridge.call_tool(block.name, block.input)
                    tool_results.append(
                        {"type": "tool_result", "tool_use_id": block.id, "content": result_text}
                    )
                messages.append({"role": "user", "content": tool_results})

        raise RuntimeError(f"Agent did not submit a briefing within {MAX_TURNS} turns")

    async def answer_followup(self, question: str, briefing: Briefing | None) -> AgentReply:
        context = ""
        if briefing is not None:
            context = f"\n\nToday's briefing already given to the user:\n{briefing.model_dump_json()}"

        async with MCPToolBridge() as bridge:
            tools = await bridge.list_tools()
            messages: list[dict] = [{"role": "user", "content": question + context}]

            for _ in range(MAX_TURNS):
                response = await self.client.messages.create(
                    model=self.settings.anthropic_model,
                    max_tokens=1024,
                    system=FOLLOWUP_SYSTEM_PROMPT,
                    tools=tools,
                    messages=messages,
                )
                messages.append({"role": "assistant", "content": response.content})

                if response.stop_reason != "tool_use":
                    return AgentReply(answer=_extract_text(response.content))

                tool_results = []
                for block in response.content:
                    if block.type != "tool_use":
                        continue
                    result_text = await bridge.call_tool(block.name, block.input)
                    tool_results.append(
                        {"type": "tool_result", "tool_use_id": block.id, "content": result_text}
                    )
                messages.append({"role": "user", "content": tool_results})

        return AgentReply(answer="I wasn't able to work that out in time — try asking again.")


def _submit_briefing_tool() -> dict:
    return {
        "name": SUBMIT_TOOL_NAME,
        "description": (
            "Submit the final, complete morning briefing. Call this exactly once, "
            "as your last action, after you've gathered the sleep and calendar data you need."
        ),
        "input_schema": BriefingDraft.model_json_schema(),
    }


def _user_prompt(for_date: Date, carry_over: list[ProjectCarryOver]) -> str:
    lines = [
        f"Generate the morning briefing for {for_date.isoformat()}.",
        (
            "Pull last night's sleep summary, the recent sleep/readiness trend, yesterday's "
            "activity, today's calendar events, and the next couple of days' calendar events."
        ),
    ]
    if carry_over:
        lines.append("\nOpen project carry-over from previous days:")
        for item in carry_over:
            due = f" ({item.due_context})" if item.due_context else ""
            lines.append(f"- {item.project_name}: {item.next_step}{due}")
    else:
        lines.append("\nThere is no open project carry-over right now.")
    return "\n".join(lines)


def _extract_text(content: list) -> str:
    return " ".join(block.text for block in content if getattr(block, "type", None) == "text")
