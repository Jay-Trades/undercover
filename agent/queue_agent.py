"""The queue agent: plans a to-do list and hands each claim to a fresh claim agent."""

import uuid
from typing import Any

from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langgraph.checkpoint.memory import InMemorySaver

from agent import backend_client, llm, steps
from agent.queue_tools import queue_tools

FOLLOW_UPS = 2


def missed_claims(started: set[str], cap: int | None) -> list[str]:
    """Return the waiting claims this run could still work within its cap."""
    waiting = [claim["claim_id"] for claim in backend_client.waiting_claims()]
    if cap is None:
        return waiting
    retries_due = [claim_id for claim_id in waiting if claim_id in started]
    new = [claim_id for claim_id in waiting if claim_id not in started]
    return retries_due + new[: cap - len(started)]


def first_message(cap: int | None) -> str:
    """Tell the agent to start, with its cap."""
    if cap is None:
        return "Work every waiting claim in the queue."
    return f"Work the queue. This run is capped at {cap} claims."


def print_step(step: str) -> None:
    print(f"queue: {step}")


def build_queue_agent(
    run_id: int, cap: int | None, started: set[str], llm_override: BaseChatModel | None
) -> Any:
    """Build the queue agent for one run; `started` collects its claims."""
    return create_agent(
        llm_override or llm.model(),
        tools=queue_tools(run_id, cap, started),
        system_prompt=backend_client.instructions("queue"),
        middleware=llm.retries(),
        checkpointer=InMemorySaver(),
    )


def run_queue(cap: int | None, llm_override: BaseChatModel | None = None) -> str:
    """Work the queue up to a cap, check for missed claims, and return the summary."""
    with backend_client.client() as client:
        run_id = client.post("/api/runs", json={"cap": cap}).json()["run_id"]
    started: set[str] = set()
    agent = build_queue_agent(run_id, cap, started, llm_override)
    thread_id = str(uuid.uuid4())
    summary = steps.stream(agent, first_message(cap), thread_id, print_step)
    for _ in range(FOLLOW_UPS):
        missed = missed_claims(started, cap)
        if not missed:
            break
        follow_up = (
            f"These claims are still waiting within your cap: {', '.join(missed)}. "
            "Work them, then finish with your summary."
        )
        summary = steps.stream(agent, follow_up, thread_id, print_step)
    missed = missed_claims(started, cap)
    if missed:
        summary += f"\n\nStill waiting within the cap: {', '.join(missed)}."
    with backend_client.client() as client:
        client.post(f"/api/runs/{run_id}/finish", json={"summary": summary})
    return summary
