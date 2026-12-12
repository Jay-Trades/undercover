"""The queue agent: plans a to-do list and hands each claim to a fresh claim agent."""

import json
import uuid
from typing import Any, Literal, TypedDict

from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.tools import BaseTool, tool
from langgraph.checkpoint.memory import InMemorySaver

from agent import main
from agent.main import backend, call, describe, model, retries

FOLLOW_UPS = 2


class Todo(TypedDict):
    text: str
    status: Literal["pending", "in_progress", "completed", "needs_handler"]


def waiting_claims() -> list[dict[str, Any]]:
    """Return the waiting claims in queue order."""
    with backend() as client:
        claims = client.get("/api/claims").json()
    return [claim for claim in claims if claim["status"] == "waiting"]


def queue_tools(run_id: int, cap: int | None, started: set[str]) -> list[BaseTool]:
    """Build the queue agent's tools for one run; `started` collects its claims."""

    @tool
    def list_waiting_claims() -> str:
        """List the waiting claims: id, summary, type, amount and attempts so far."""
        fields = ["claim_id", "summary", "claim_type", "amount_claimed", "attempts"]
        claims = [{name: claim[name] for name in fields} for claim in waiting_claims()]
        return json.dumps(claims)

    @tool
    def write_todos(todos: list[Todo]) -> str:
        """Replace this run's to-do list with these items and their statuses."""
        call("PUT", f"/api/runs/{run_id}/todos", {"todos": todos})
        return "To-do list saved."

    @tool
    def work_claim(claim_id: str) -> str:
        """Hand one waiting claim to a fresh claim agent and get a one-line report."""
        waiting = {claim["claim_id"] for claim in waiting_claims()}
        if claim_id not in waiting:
            return f"{claim_id} is not waiting."
        if cap is not None and claim_id not in started and len(started) >= cap:
            return f"Refused: this run's cap of {cap} claims is reached."
        started.add(claim_id)
        return main.work_claim(claim_id)

    return [list_waiting_claims, write_todos, work_claim]


def missed_claims(started: set[str], cap: int | None) -> list[str]:
    """Return the waiting claims this run could still work within its cap."""
    waiting = [claim["claim_id"] for claim in waiting_claims()]
    if cap is None:
        return waiting
    retries_due = [claim_id for claim_id in waiting if claim_id in started]
    new = [claim_id for claim_id in waiting if claim_id not in started]
    return retries_due + new[: cap - len(started)]


def stream(agent: Any, message: str, thread_id: str) -> str:
    """Send the agent a message, print each step, and return its last reply."""
    reply = ""
    updates = agent.stream(
        {"messages": [{"role": "user", "content": message}]},
        config={
            "configurable": {"thread_id": thread_id},
            "recursion_limit": main.RECURSION_LIMIT,
        },
        stream_mode="updates",
    )
    for update in updates:
        for node_output in update.values():
            for agent_message in (node_output or {}).get("messages", []):
                for step in describe(agent_message):
                    print(f"queue: {step}")
                if isinstance(agent_message, AIMessage):
                    reply = agent_message.text
    return reply


def first_message(cap: int | None) -> str:
    """Tell the agent to start, with its cap."""
    if cap is None:
        return "Work every waiting claim in the queue."
    return f"Work the queue. This run is capped at {cap} claims."


def run_queue(cap: int | None, llm: BaseChatModel | None = None) -> str:
    """Work the queue up to a cap, check for missed claims, and return the summary."""
    with backend() as client:
        run_id = client.post("/api/runs", json={"cap": cap}).json()["run_id"]
        instructions = client.get("/api/instructions/queue").json()["text"]
    started: set[str] = set()
    agent = create_agent(
        llm or model(),
        tools=queue_tools(run_id, cap, started),
        system_prompt=instructions,
        middleware=retries(),
        checkpointer=InMemorySaver(),
    )
    thread_id = str(uuid.uuid4())
    summary = stream(agent, first_message(cap), thread_id)
    for _ in range(FOLLOW_UPS):
        missed = missed_claims(started, cap)
        if not missed:
            break
        summary = stream(
            agent,
            f"These claims are still waiting within your cap: {', '.join(missed)}. "
            "Work them, then finish with your summary.",
            thread_id,
        )
    missed = missed_claims(started, cap)
    if missed:
        summary += f"\n\nStill waiting within the cap: {', '.join(missed)}."
    with backend() as client:
        client.post(f"/api/runs/{run_id}/finish", json={"summary": summary})
    return summary
